// SubagentStop del programador: ejecuta las pruebas configuradas y guarda las evidencias.
import { spawnSync } from 'node:child_process';
import * as fs from 'node:fs';
import { RAIZ, anotar, autorizado, comparar, ejecutar, escribirJson, git, huella, inventario, leerConfig, leerEncargo, leerEstado, ocultarSecretos, rutaRegistro } from './comun.mjs';

ejecutar(() => {
  const encargo = leerEncargo();
  const estado = leerEstado();
  if (!encargo || estado.id !== encargo.id) return;

  const { comandos_validacion: comandos = [], segundos_maximos: limite = 300 } = leerConfig();
  const pruebas = comandos.map((comando) => {
    const inicio = Date.now();
    const r = spawnSync(comando, { cwd: RAIZ, shell: true, encoding: 'utf8', timeout: limite * 1000, maxBuffer: 32 * 1024 * 1024 });
    return {
      comando, codigo: r.status, paso: r.status === 0, segundos: (Date.now() - inicio) / 1000,
      error: r.error?.message, salida: ocultarSecretos(`${r.stdout ?? ''}${r.stderr ?? ''}`).slice(-8000),
    };
  });

  const ahora = inventario(); // después de las pruebas, por si estas generan archivos
  const cambios = comparar(estado.inicio, ahora);
  const resultado = !pruebas.length ? 'SIN PRUEBAS CONFIGURADAS' : pruebas.every((p) => p.paso) ? 'PASAN' : 'FALLAN';
  const diff = git('diff', '--no-ext-diff', estado.commit || 'HEAD', '--', '.', ':(exclude,glob)**/.env', ':(exclude,glob)**/.env.*');
  fs.mkdirSync(rutaRegistro('evidencias'), { recursive: true });
  fs.writeFileSync(rutaRegistro('evidencias', 'cambios.diff'), diff === null ? 'Sin diff: no hay Git o todavía no hay commits. Lee los archivos cambiados.\n' : ocultarSecretos(diff));

  const evidencia = {
    tarea: encargo.id, auditorias_previas: estado.auditorias, fecha: new Date().toISOString(), huella: huella(ahora),
    resultado, pruebas, cambios,
    fuera_de_alcance: cambios.filter((c) => !autorizado(c.archivo, encargo.archivos_autorizados)).map((c) => c.archivo),
  };
  escribirJson(rutaRegistro('evidencias', 'ultima.json'), evidencia);
  escribirJson(rutaRegistro('evidencias', `${evidencia.fecha.replace(/[:.]/g, '-')}.json`), evidencia);
  anotar({ evento: 'validacion', tarea: encargo.id, resultado, cambios: cambios.length, fuera_de_alcance: evidencia.fuera_de_alcance });
}, 1);
