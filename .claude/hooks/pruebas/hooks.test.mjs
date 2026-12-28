// Pruebas de los Hooks con entradas simuladas: node --test .claude/hooks/pruebas/hooks.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';
import { fileURLToPath } from 'node:url';

const HOOKS = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');

function proyecto({ conGit = true, comandos = ['node prueba.js'] } = {}) {
  const raiz = fs.mkdtempSync(path.join(os.tmpdir(), 'equipo-'));
  const escribir = (archivo, texto) => {
    fs.mkdirSync(path.dirname(path.join(raiz, archivo)), { recursive: true });
    fs.writeFileSync(path.join(raiz, archivo), typeof texto === 'string' ? texto : JSON.stringify(texto));
  };
  const leer = (archivo) => JSON.parse(fs.readFileSync(path.join(raiz, '.claude/registro', archivo), 'utf8'));
  escribir('src/suma.js', 'module.exports = (a, b) => a - b;\n');
  escribir('prueba.js', "if (require('./src/suma.js')(2, 3) !== 5) { console.error('falla: 2 + 3'); process.exit(1); }\n");
  escribir('.env', 'API_KEY=valor-secreto-123\n');
  escribir('.gitignore', '.env\n.claude/registro/\n');
  escribir('.claude/equipo.json', { comandos_validacion: comandos });
  if (conGit) {
    const g = (...a) => execFileSync('git', ['-C', raiz, '-c', 'user.name=p', '-c', 'user.email=p@example.com', ...a], { stdio: 'ignore' });
    g('init'); g('add', '.'); g('commit', '-m', 'inicio');
  }
  const hook = (nombre, entrada) => {
    const r = spawnSync('node', [path.join(HOOKS, `${nombre}.mjs`)], {
      input: JSON.stringify({ session_id: 's1', cwd: raiz, permission_mode: 'default', ...entrada }),
      encoding: 'utf8', env: { ...process.env, CLAUDE_PROJECT_DIR: raiz },
    });
    assert.equal(r.status, 0, r.stderr);
    return r.stdout ? JSON.parse(r.stdout) : null;
  };
  const decision = (nombre, entrada) => hook(nombre, { hook_event_name: 'PreToolUse', ...entrada })?.hookSpecificOutput.permissionDecision ?? null;
  const bash = (command, extra = {}) => decision('guardia', { tool_name: 'Bash', tool_input: { command }, ...extra });
  const archivo = (tool_name, file_path, extra = {}) => decision('guardia', { tool_name, tool_input: { file_path: path.join(raiz, file_path) }, ...extra });
  const delegar = (subagent_type) => decision('ciclos', { tool_name: 'Agent', tool_input: { subagent_type } });
  const encargo = (datos = {}) => escribir('.claude/registro/encargo.json', { id: 't1', requisitos: ['suma bien'], archivos_autorizados: ['src/**'], ...datos });
  const fin = (agent_type, texto = '') => {
    const e = { hook_event_name: 'SubagentStop', agent_type, agent_id: agent_type, last_assistant_message: texto };
    hook('registro', e);
    if (agent_type === 'programador') hook('validar', e);
  };
  const parar = (texto = 'Listo', extra = {}) => hook('cierre', { hook_event_name: 'Stop', last_assistant_message: texto, ...extra });
  return { raiz, escribir, leer, hook, bash, archivo, delegar, encargo, fin, parar };
}

test('guardia: comandos', () => {
  const p = proyecto();
  const casos = {
    deny: ['rm -rf /', 'rm -rf ~', 'sudo rm -rf "/"', 'rm -rf "$HOME"', 'rm -rf /*', 'git push --force', 'git push origin main -f',
      'git push origin +main', 'git -C x push --force-with-lease', 'cd a && git push -uf origin x', 'dd if=/dev/zero of=/dev/sda', "bash -c 'rm -rf /'"],
    ask: ['rm a.txt', '/bin/rm a', '\\rm a', 'ls && rm -r build', 'find . -name x -delete', 'find . -exec rm {} +', 'ls | xargs rm', 'echo $(rm a)', 'echo "$(rm a)"',
      "bash -c 'rm a'", 'git push', 'git push origin main', 'git -C sub push', 'git reset --hard HEAD~1', 'git reset HEAD~1 --hard', 'git clean -fd', 'git checkout -- .', 'git branch -D x',
      'npm publish', 'npm run deploy', 'npx vercel --prod', 'terraform apply', 'kubectl delete pod x', 'gh pr merge 3', 'cat .env', 'echo A=1 >> .env.local', 'cat ./.env',
      'psql -c "DROP TABLE usuarios"', 'echo x > .claude/registro/veredictos/auditor.json', "sed -i 's/a/b/' .claude/hooks/guardia.mjs", 'FOO=1 rm a'],
    null: ['ls -la', 'npm test', 'git status', 'git diff', 'git commit -m "quitar rm y git push"', 'git commit -m "x"', 'git checkout -b nueva', 'git stash', 'cat .env.example',
      'npm run format', 'cat .claude/registro/encargo.json', 'node --test', 'echo perform'],
  };
  for (const [esperado, lista] of Object.entries(casos)) {
    for (const c of lista) assert.equal(String(p.bash(c)), esperado, c);
  }
});

test('guardia: archivos, solo lectura y modo sin permisos', () => {
  const p = proyecto();
  p.encargo();
  for (const h of ['Read', 'Edit', 'Write']) assert.equal(p.archivo(h, '.env'), 'ask');
  assert.equal(p.archivo('Edit', '.env.production'), 'ask');
  assert.equal(p.archivo('Edit', '.env.example'), null);
  assert.equal(p.archivo('Edit', '.claude/settings.json'), 'ask');
  assert.equal(p.archivo('Edit', '.claude/hooks/guardia.mjs'), 'ask');
  assert.equal(p.archivo('Write', '.claude/registro/evidencias/ultima.json'), 'deny');
  assert.equal(p.archivo('Write', '.claude/registro/encargo.json'), null);
  const programador = { agent_type: 'programador' };
  assert.equal(p.archivo('Write', '.claude/registro/encargo.json', programador), 'deny');
  assert.equal(p.archivo('Edit', 'src/suma.js', programador), null);
  assert.equal(p.archivo('Edit', 'otro.js', programador), 'deny');
  assert.equal(p.archivo('Edit', 'src/../otro.js', programador), 'deny');
  for (const agent_type of ['auditor', 'vigilador']) {
    assert.equal(p.archivo('Edit', 'src/suma.js', { agent_type }), 'deny');
    assert.equal(p.bash('ls', { agent_type }), 'deny');
    assert.equal(p.archivo('Read', 'src/suma.js', { agent_type }), null);
  }
  assert.equal(p.bash('rm a', { permission_mode: 'bypassPermissions' }), 'deny');
});

test('guardia: una entrada ilegible bloquea', () => {
  const r = spawnSync('node', [path.join(HOOKS, 'guardia.mjs')], { input: 'no es json', encoding: 'utf8' });
  assert.equal(r.status, 2);
});

test('ciclos: exige encargo y bloquea la cuarta auditoría', () => {
  const p = proyecto();
  assert.equal(p.delegar('programador'), 'deny');
  p.encargo({ archivos_autorizados: [] });
  assert.equal(p.delegar('programador'), 'deny');
  p.encargo();
  assert.equal(p.delegar('programador'), null);
  for (let i = 0; i < 3; i++) assert.equal(p.delegar('auditor'), null);
  assert.equal(p.delegar('auditor'), 'deny');
  p.encargo({ id: 't2' });
  assert.equal(p.delegar('auditor'), null);
});

for (const conGit of [true, false]) {
  test(`flujo completo ${conGit ? 'con' : 'sin'} Git`, () => {
    const p = proyecto({ conGit });
    p.encargo();
    p.delegar('programador');
    assert.equal(p.parar(), null, 'sin cambios no bloquea');

    p.escribir('src/suma.js', 'module.exports = (a, b) => a * b;\n');
    assert.equal(p.parar().decision, 'block', 'sin pruebas');
    p.fin('programador');
    let e = p.leer('evidencias/ultima.json');
    assert.equal(e.resultado, 'FALLAN');
    assert.match(e.pruebas[0].salida, /falla: 2 \+ 3/);
    assert.equal(p.hook('cierre', { hook_event_name: 'TaskCompleted' }).decision, 'block');

    p.escribir('src/suma.js', 'module.exports = (a, b) => a + b;\n');
    p.escribir('intruso.js', '');
    p.fin('programador');
    e = p.leer('evidencias/ultima.json');
    assert.equal(e.resultado, 'PASAN');
    assert.deepEqual(e.fuera_de_alcance, ['intruso.js']);
    fs.rmSync(path.join(p.raiz, 'intruso.js'));
    p.fin('programador');
    if (conGit) assert.match(fs.readFileSync(path.join(p.raiz, '.claude/registro/evidencias/cambios.diff'), 'utf8'), /\+module.exports = \(a, b\) => a \+ b/);
    assert.equal(p.hook('cierre', { hook_event_name: 'TaskCompleted' }), null);

    assert.match(p.parar().reason, /falta el veredicto del auditor/);
    p.fin('auditor', 'Todo bien.\n\n**VEREDICTO: APROBADO**');
    p.fin('vigilador', 'VEREDICTO: RECHAZADO');
    assert.match(p.parar().reason, /vigilador: RECHAZADO/);
    assert.equal(p.parar('ESTADO: INCOMPLETO. Falta...'), null);
    assert.equal(p.parar('**ESTADO:** ESPERANDO AUTORIZACIÓN'), null);
    p.fin('vigilador', 'VEREDICTO: APROBADO');

    p.escribir('src/suma.js', 'module.exports = (a, b) => b + a;\n');
    assert.match(p.parar().reason, /posteriores a las últimas pruebas/);
    p.fin('programador');
    assert.match(p.parar().reason, /auditor es anterior/);
    p.fin('auditor', 'VEREDICTO: APROBADO');
    p.fin('vigilador', 'VEREDICTO: APROBADO');
    assert.equal(p.parar('ESTADO: COMPLETADO'), null);
    assert.equal(p.leer('estado.json').cerrada, true);
    const copias = fs.readdirSync(path.join(p.raiz, '.claude/registro/veredictos')).filter((n) => /^\d{4}-.*-vigilador\.json$/.test(n));
    assert.equal(copias.length, 3, 'conserva los veredictos anteriores');
  });
}

test('cierre: espera a los agentes, y tras tres bloqueos avisa a la persona', () => {
  const p = proyecto({ comandos: [] });
  p.encargo();
  p.delegar('programador');
  p.escribir('src/suma.js', 'cambio');
  p.hook('registro', { hook_event_name: 'SubagentStart', agent_type: 'programador', agent_id: 'programador' });
  assert.equal(p.parar(), null);
  p.fin('programador');
  assert.match(p.parar().reason, /SIN PRUEBAS CONFIGURADAS/);
  for (let i = 0; i < 2; i++) assert.equal(p.parar('Listo', { stop_hook_active: true }).decision, 'block');
  assert.match(p.parar('Listo', { stop_hook_active: true }).systemMessage, /AVISO/);
});

test('los cambios en .env se detectan aunque Git los ignore, sin copiar su contenido', () => {
  const p = proyecto();
  p.encargo();
  p.delegar('programador');
  p.escribir('.env', 'API_KEY=otro-valor-456\n');
  p.fin('programador');
  assert.deepEqual(p.leer('evidencias/ultima.json').fuera_de_alcance, ['.env']);
  const registro = path.join(p.raiz, '.claude/registro');
  for (const nombre of fs.readdirSync(registro, { recursive: true })) {
    const completa = path.join(registro, nombre);
    if (fs.statSync(completa).isFile()) assert.ok(!fs.readFileSync(completa, 'utf8').includes('otro-valor-456'), nombre);
  }
});

test('registro: oculta credenciales', () => {
  const p = proyecto();
  const command = 'curl -H "Authorization: Bearer abcdefghijklmnop" https://u:clave123@x.com?api_key=zzz999 -d PASSWORD=hola123';
  p.hook('registro', { hook_event_name: 'PostToolUse', tool_name: 'Bash', tool_input: { command } });
  const texto = fs.readFileSync(path.join(p.raiz, '.claude/registro/eventos.jsonl'), 'utf8');
  for (const s of ['abcdefghijklmnop', 'clave123', 'zzz999', 'hola123']) assert.ok(!texto.includes(s), s);
});
