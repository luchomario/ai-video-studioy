// Funciones compartidas por los Hooks. Solo usa módulos incluidos en Node.js.
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import * as fs from 'node:fs';
import * as path from 'node:path';

export const RAIZ = path.resolve(process.env.CLAUDE_PROJECT_DIR || process.cwd());
export const REGISTRO = path.join(RAIZ, '.claude', 'registro');

const IGNORAR = new Set(['.git', 'node_modules', '.venv', 'venv', '__pycache__', 'dist', 'build', '.next', 'target']);
const TAMANO_MAXIMO = 5 * 1024 * 1024;

export function leerEntrada() {
  return JSON.parse(fs.readFileSync(0, 'utf8'));
}

export function leerJson(ruta, porDefecto = null) {
  try {
    return JSON.parse(fs.readFileSync(ruta, 'utf8'));
  } catch (error) {
    if (error.code === 'ENOENT') return porDefecto;
    throw error;
  }
}

export function escribirJson(ruta, datos) {
  fs.mkdirSync(path.dirname(ruta), { recursive: true });
  const temporal = `${ruta}.${process.pid}.tmp`;
  fs.writeFileSync(temporal, JSON.stringify(datos, null, 2) + '\n');
  fs.renameSync(temporal, ruta);
}

export const rutaRegistro = (...partes) => path.join(REGISTRO, ...partes);
export const leerEncargo = () => leerJson(rutaRegistro('encargo.json'));
export const leerEstado = () => leerJson(rutaRegistro('estado.json'), {});
export const leerConfig = () => leerJson(path.join(RAIZ, '.claude', 'equipo.json'), {});

export function anotar(evento) {
  fs.mkdirSync(REGISTRO, { recursive: true });
  const linea = JSON.stringify({ fecha: new Date().toISOString(), ...evento });
  fs.appendFileSync(rutaRegistro('eventos.jsonl'), linea + '\n');
}

export function ocultarSecretos(texto) {
  return String(texto ?? '')
    .replace(/-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(-----END [A-Z ]*PRIVATE KEY-----|$)/g, '[OCULTO]')
    .replace(/\b(sk-[\w-]{12,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}|xox[abprs]-[\w-]{10,}|AIza[\w-]{30,}|eyJ[\w-]{10,}\.[\w-]+\.[\w-]+)/g, '[OCULTO]')
    .replace(/\b(Bearer|Basic)\s+[\w.+/=-]{8,}/gi, '$1 [OCULTO]')
    .replace(/(:\/\/[^\s:/@]+:)[^\s@/]+@/g, '$1[OCULTO]@')
    .replace(/((?:[\w-]*(?:password|passwd|contrase[nñ]a|secret|token|api[_-]?key|access[_-]?key)[\w-]*)["']?\s*[=:]\s*)("[^"]*"|'[^']*'|[^\s,;&]+)/gi, '$1[OCULTO]');
}

export const esEnv = (ruta) =>
  /(^|[\\/])\.env(\.[\w.-]+)?$/i.test(ruta) && !/\.env\.(example|sample|template|ejemplo)$/i.test(ruta);

// Ruta relativa al proyecto, con "/" en todos los sistemas.
export function relativa(ruta, base = RAIZ) {
  const absoluta = path.resolve(base, ruta);
  let real = absoluta;
  try {
    real = fs.realpathSync(absoluta);
  } catch {
    try {
      real = path.join(fs.realpathSync(path.dirname(absoluta)), path.basename(absoluta));
    } catch { /* la carpeta todavía no existe */ }
  }
  let raiz = RAIZ;
  try { raiz = fs.realpathSync(RAIZ); } catch { /* se usa la ruta tal cual */ }
  return path.relative(raiz, real).split(path.sep).join('/');
}

export function git(...args) {
  try {
    return execFileSync('git', ['-C', RAIZ, ...args], {
      encoding: 'utf8', maxBuffer: 64 * 1024 * 1024, stdio: ['ignore', 'pipe', 'ignore'],
    });
  } catch {
    return null;
  }
}

function recorrer(carpeta, encontrados, soloEnv) {
  for (const entrada of fs.readdirSync(carpeta, { withFileTypes: true })) {
    if (IGNORAR.has(entrada.name)) continue;
    const completa = path.join(carpeta, entrada.name);
    if (entrada.isDirectory()) recorrer(completa, encontrados, soloEnv);
    else if (!soloEnv || esEnv(entrada.name)) {
      encontrados.add(path.relative(RAIZ, completa).split(path.sep).join('/'));
    }
  }
}

// Mapa archivo -> huella de su contenido. Incluye los .env aunque Git los ignore.
export function inventario() {
  const archivos = new Set();
  const lista = git('ls-files', '-co', '--exclude-standard', '-z');
  if (lista === null) recorrer(RAIZ, archivos, false);
  else {
    lista.split('\0').filter(Boolean).forEach((a) => archivos.add(a));
    recorrer(RAIZ, archivos, true);
  }
  const resultado = {};
  for (const archivo of [...archivos].sort()) {
    if (archivo.startsWith('.claude/registro/')) continue;
    try {
      const completa = path.join(RAIZ, archivo);
      const datos = fs.lstatSync(completa);
      if (datos.isSymbolicLink()) resultado[archivo] = `enlace:${fs.readlinkSync(completa)}`;
      else if (!datos.isFile()) continue;
      else if (datos.size > TAMANO_MAXIMO) resultado[archivo] = `grande:${datos.size}:${datos.mtimeMs}`;
      else resultado[archivo] = createHash('sha256').update(fs.readFileSync(completa)).digest('hex');
    } catch (error) {
      if (error.code !== 'ENOENT') throw error; // borrado en el árbol de trabajo
    }
  }
  return resultado;
}

export const huella = (mapa) => createHash('sha256').update(JSON.stringify(mapa)).digest('hex').slice(0, 16);

export function comparar(antes, ahora) {
  const cambios = [];
  for (const a of Object.keys(ahora)) {
    if (!(a in antes)) cambios.push({ archivo: a, tipo: 'nuevo' });
    else if (antes[a] !== ahora[a]) cambios.push({ archivo: a, tipo: 'modificado' });
  }
  for (const a of Object.keys(antes)) if (!(a in ahora)) cambios.push({ archivo: a, tipo: 'borrado' });
  return cambios;
}

// Patrones admitidos: ruta exacta, "carpeta/", "*" (un nivel) y "**" (varios niveles).
export function autorizado(archivo, patrones = []) {
  return patrones.some((patron) => {
    const p = patron.replace(/^\.\//, '');
    if (p.endsWith('/')) return archivo.startsWith(p);
    const exp = p.replace(/[.+^${}()|[\]\\]/g, '\\$&')
      .replace(/\*\*\/|\*\*|\*|\?/g, (c) => ({ '**/': '(?:.*/)?', '**': '.*', '*': '[^/]*', '?': '[^/]' })[c]);
    return new RegExp(`^${exp}$`).test(archivo);
  });
}

export function decidir(decision, motivo) {
  process.stdout.write(JSON.stringify({
    hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: decision, permissionDecisionReason: motivo },
  }));
}

// codigoError 2 bloquea en los eventos que lo permiten; 1 solo avisa.
export function ejecutar(principal, codigoError = 2) {
  try {
    principal(leerEntrada());
  } catch (error) {
    process.stderr.write(`Error en el Hook: ${ocultarSecretos(error.message)}\n`);
    process.exitCode = codigoError;
  }
}
