// PreToolUse: pide autorización para operaciones sensibles y deniega las catastróficas.
// Nunca devuelve "allow": si no hay nada que objetar, siguen los permisos normales.
import * as path from 'node:path';
import { anotar, autorizado, decidir, ejecutar, esEnv, leerEncargo, ocultarSecretos, relativa } from './comun.mjs';

const ESCRITURA = new Set(['Edit', 'Write', 'NotebookEdit']);
const TERMINAL = new Set(['Bash', 'PowerShell', 'Monitor']);
const SOLO_LECTURA = new Set(['auditor', 'vigilador']);
const PROTEGIDO = /^\.claude\/(hooks\/|agents\/|settings(\.local)?\.json$|equipo\.json$)/;

// Posición de comando: inicio, tras un separador, o tras un comando que ejecuta otro.
const INICIO = String.raw`(?:^|[;&|(){}\n` + '`' + String.raw`]|\b(?:sudo|xargs|env|exec|time|nohup|command|then|do|else)\b(?:\s+-\S+)*|-exec(?:dir)?)\s*(?:\w+=\S*\s+)*\\?(?:[\w./~-]*/)?`;
const orden = (cuerpo) => new RegExp(INICIO + `(?:${cuerpo})`, 'i');
const GIT = String.raw`git(?:\s+(?:-[Cc]\s+\S+|--?[\w-]+(?:=\S+)?))*\s+`;

const PEDIR = [
  [orden(String.raw`(?:rm|rmdir|unlink|shred|del|erase|rd|ri|Remove-Item)(?=\s|$)`), 'borra archivos'],
  [orden(String.raw`find\b[^;|&\n]*\s-delete\b`), 'borra archivos'],
  [orden(String.raw`truncate\s`), 'vacía archivos'],
  [orden(GIT + String.raw`push\b`), 'publica cambios en el repositorio remoto'],
  [orden(GIT + String.raw`(?:reset\b[^;|&\n]*--hard|clean\b|restore\b|checkout\b[^;|&\n]*\s(?:--(?=\s)|\.(?=\s|$)|-f\b)|rm\b|branch\b[^;|&\n]*\s(?:-D|--delete|-d)\b|stash\s+(?:drop|clear)|filter-branch|filter-repo)`), 'descarta o borra trabajo de Git'],
  [orden(String.raw`(?:npm|pnpm|yarn|bun|cargo|poetry|uv|gem|dotnet|twine)\s+(?:[\w-]+\s+)?(?:publish|upload|push)\b`), 'publica un paquete'],
  [orden(String.raw`docker\s+(?:push|compose\s+push|system\s+prune|volume\s+(?:rm|prune))\b`), 'publica o borra recursos de Docker'],
  [orden(String.raw`gh\s+(?:release\s+(?:create|delete|edit)|pr\s+merge|repo\s+(?:delete|edit)|workflow\s+run|secret)\b`), 'publica o cambia algo en GitHub'],
  [orden(String.raw`(?:npx\s+|pnpm\s+dlx\s+|bunx\s+)?(?:vercel|netlify|firebase|wrangler|fly|flyctl|railway|heroku|serverless|sls|eas|surge)(?=\s|$)`), 'usa una herramienta de despliegue'],
  [orden(String.raw`(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?[\w:-]*(?:deploy|release)[\w:-]*`), 'despliega el proyecto'],
  [orden(String.raw`(?:kubectl\s+(?:apply|delete|replace|scale|rollout)|helm\s+(?:install|upgrade|uninstall)|(?:terraform|tofu|pulumi)\s+(?:apply|destroy|up)|(?:gcloud|aws|az)\s)`), 'cambia infraestructura'],
];
const SQL = /\b(DROP\s+(TABLE|DATABASE|SCHEMA|INDEX|COLLECTION)|TRUNCATE\s+(TABLE\s+)?\w|DELETE\s+FROM|dropDatabase|migrate\s+reset|db:(drop|reset))\b/i;
const ESCRIBE = /(>|\btee\b|\bsed\b[^|;]*\s-i|\b(mv|cp|rm|ln|truncate|dd|install|node|python3?|perl|ruby)\b)/;

// Quita el texto entre comillas, salvo si la terminal lo ejecuta.
function visible(comando) {
  if (/\b(?:(?:ba|z|da)?sh\s+(?:-\w+\s+)*-\w*c|eval|pwsh|powershell(?:\.exe)?)\b/i.test(comando)) return comando.replace(/["']/g, ' ; ');
  return comando
    .replace(/'[^']*'/g, "''")
    .replace(/"((?:\\.|[^"\\])*)"/g, (todo, dentro) => (/\$\(|`/.test(dentro) ? ` ${dentro} ` : '""'));
}

function catastrofico(comando, vista) {
  if (orden(GIT + 'push\\b').test(vista)) {
    const args = vista.slice(vista.search(/push\b/i)).split(/[;&|\n]/)[0];
    if (/\s(--force(-with-lease|-if-includes)?|--mirror|-\w*f\w*)(?=[\s=]|$)|\s\+\S/.test(args)) return 'fuerza un git push';
  }
  if (orden('(?:rm|Remove-Item|rd|ri|del)(?=\\s)').test(vista)) {
    const sinComillas = comando.replace(/["']/g, ' ');
    const destino = String.raw`(?:/|/\*|~/?|~/\*|\$\{?HOME\}?/?\*?|\$env:USERPROFILE|[A-Za-z]:[\\/]\*?)`;
    if (new RegExp(String.raw`\b(?:rm|Remove-Item|rd|ri|del)\b[^;&|\n]*\s${destino}(?=\s|[;&|)]|$)`, 'i').test(sinComillas)) return 'borra la raíz o la carpeta personal';
    if (/--no-preserve-root/.test(comando)) return 'borra la raíz';
  }
  if (orden(String.raw`mkfs|dd\b[^;|&\n]*\bof=/dev/(?!null)|format\s+[a-z]:|diskpart`).test(vista)) return 'puede borrar un disco';
  return null;
}

function revisarTerminal(comando) {
  const vista = visible(comando);
  const grave = catastrofico(comando, vista);
  if (grave) return ['deny', `Denegado: este comando ${grave}.`];
  for (const [patron, motivo] of PEDIR) if (patron.test(vista)) return ['ask', `Requiere tu autorización: ${motivo}.`];
  if (SQL.test(comando)) return ['ask', 'Requiere tu autorización: puede borrar datos.'];
  if (/(^|[\s"'=<>/\\(:])\.env(?!\.(example|sample|template|ejemplo)\b)(\.[\w.-]+)?(?=$|[\s"';|&)<>*])/i.test(comando)) return ['ask', 'Requiere tu autorización: usa un archivo .env.'];
  if (/\.claude[\\/](hooks|agents|settings|equipo\.json|registro)/.test(comando) && ESCRIBE.test(comando)) {
    return ['ask', 'Requiere tu autorización: puede cambiar las protecciones o las evidencias.'];
  }
  return null;
}

function revisarArchivo(herramienta, ruta, entrada) {
  const archivo = relativa(ruta, entrada.cwd);
  const agente = entrada.agent_type;
  if (esEnv(archivo) || esEnv(ruta)) return ['ask', `Requiere tu autorización: ${herramienta} sobre ${path.basename(ruta)}.`];
  if (!ESCRITURA.has(herramienta)) return null;
  if (archivo.startsWith('.claude/registro/')) {
    if (archivo === '.claude/registro/encargo.json' && agente !== 'programador') return null;
    return ['deny', 'Denegado: solo los Hooks escriben evidencias. El cerebro solo puede escribir encargo.json.'];
  }
  if (PROTEGIDO.test(archivo)) return ['ask', `Requiere tu autorización: cambia las protecciones del equipo (${archivo}).`];
  if (agente === 'programador') {
    const encargo = leerEncargo();
    if (encargo && !autorizado(archivo, encargo.archivos_autorizados)) {
      return ['deny', `Denegado: ${archivo} no está en archivos_autorizados. Pide al cerebro que revise el encargo.`];
    }
  }
  return null;
}

ejecutar((entrada) => {
  const { tool_name: herramienta, tool_input: datos = {}, agent_type: agente } = entrada;
  let resultado = null;
  if (SOLO_LECTURA.has(agente) && (ESCRITURA.has(herramienta) || TERMINAL.has(herramienta))) {
    resultado = ['deny', `Denegado: ${agente} es de solo lectura.`];
  } else if (TERMINAL.has(herramienta)) resultado = revisarTerminal(String(datos.command ?? ''));
  else {
    const ruta = datos.file_path ?? datos.notebook_path ?? datos.path;
    if (ruta) resultado = revisarArchivo(herramienta, ruta, entrada);
    if (!resultado && herramienta === 'Grep' && datos.glob && /\.env/.test(datos.glob)) {
      resultado = ['ask', 'Requiere tu autorización: busca dentro de archivos .env.'];
    }
  }
  if (!resultado) return;
  // En modo sin permisos no hay garantía de que se muestre la pregunta: se deniega.
  if (resultado[0] === 'ask' && entrada.permission_mode === 'bypassPermissions') {
    resultado = ['deny', `${resultado[1]} El modo sin permisos no puede preguntarte.`];
  }
  anotar({
    evento: 'guardia', decision: resultado[0], motivo: resultado[1], agente: agente ?? 'cerebro', herramienta,
    detalle: ocultarSecretos(datos.command ?? datos.file_path ?? datos.path).slice(0, 300),
  });
  decidir(...resultado);
});
