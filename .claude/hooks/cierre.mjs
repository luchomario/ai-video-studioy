// Stop y TaskCompleted: impide dar por terminada una tarea sin evidencias.
import * as fs from 'node:fs';
import { anotar, comparar, ejecutar, escribirJson, huella, inventario, leerEncargo, leerEstado, leerJson, rutaRegistro } from './comun.mjs';

const MAX_BLOQUEOS = 3;
const VIGENCIA = 2 * 60 * 60 * 1000;

function hayAgentesTrabajando(sesion) {
  try {
    return fs.readdirSync(rutaRegistro('activos')).some((nombre) => {
      const a = leerJson(rutaRegistro('activos', nombre));
      return a && a.sesion === sesion && Date.now() - a.desde < VIGENCIA;
    });
  } catch (error) {
    if (error.code === 'ENOENT') return false;
    throw error;
  }
}

function problemas(tarea, actual, conVeredictos) {
  const lista = [];
  const evidencia = leerJson(rutaRegistro('evidencias', 'ultima.json'));
  if (!evidencia || evidencia.tarea !== tarea) return ['no hay evidencias de pruebas'];
  if (evidencia.huella !== actual) lista.push('hay cambios posteriores a las últimas pruebas');
  if (evidencia.resultado !== 'PASAN') lista.push(`resultado de las pruebas: ${evidencia.resultado}`);
  if (evidencia.fuera_de_alcance.length) lista.push(`archivos no autorizados: ${evidencia.fuera_de_alcance.join(', ')}`);
  if (conVeredictos) {
    for (const agente of ['auditor', 'vigilador']) {
      const v = leerJson(rutaRegistro('veredictos', `${agente}.json`));
      if (!v || v.tarea !== tarea) lista.push(`falta el veredicto del ${agente}`);
      else if (v.huella !== actual) lista.push(`el veredicto del ${agente} es anterior a los últimos cambios`);
      else if (v.veredicto !== 'APROBADO') lista.push(`veredicto del ${agente}: ${v.veredicto}`);
    }
  }
  return lista;
}

ejecutar((entrada) => {
  const encargo = leerEncargo();
  const estado = leerEstado();
  if (!encargo || estado.id !== encargo.id || estado.cerrada) return;

  const mapa = inventario();
  if (!comparar(estado.inicio, mapa).length) return;
  const esCierre = entrada.hook_event_name === 'Stop';
  if (esCierre) {
    if (hayAgentesTrabajando(entrada.session_id)) return;
    if (/ESTADO:\W*(INCOMPLETO|ESPERANDO AUTORIZACI[OÓ]N)/i.test(entrada.last_assistant_message ?? '')) return;
  }

  const lista = problemas(encargo.id, huella(mapa), esCierre);
  if (!lista.length) {
    if (esCierre) {
      escribirJson(rutaRegistro('estado.json'), { ...estado, cerrada: true, bloqueos: 0 });
      anotar({ evento: 'tarea_cerrada', tarea: encargo.id });
    }
    return;
  }

  const motivo = `Tarea ${encargo.id} sin evidencias suficientes: ${lista.join('; ')}.`;
  if (esCierre) {
    const bloqueos = entrada.stop_hook_active ? (estado.bloqueos ?? 0) + 1 : 1;
    escribirJson(rutaRegistro('estado.json'), { ...estado, bloqueos });
    if (bloqueos > MAX_BLOQUEOS) {
      anotar({ evento: 'cierre_sin_evidencias', tarea: encargo.id, problemas: lista });
      process.stdout.write(JSON.stringify({ systemMessage: `AVISO: ${motivo} No la des por terminada.` }));
      return;
    }
  }
  anotar({ evento: 'cierre_bloqueado', tarea: encargo.id, problemas: lista });
  process.stdout.write(JSON.stringify({
    decision: 'block',
    reason: `${motivo} Completa lo que falta, o termina con "ESTADO: INCOMPLETO" o "ESTADO: ESPERANDO AUTORIZACIÓN" y explica el motivo.`,
  }));
});
