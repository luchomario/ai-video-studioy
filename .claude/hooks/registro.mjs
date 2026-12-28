// Registro de eventos y veredictos. No bloquea nada.
import * as fs from 'node:fs';
import { anotar, ejecutar, escribirJson, huella, inventario, leerEncargo, ocultarSecretos, rutaRegistro } from './comun.mjs';

const seguro = (id) => String(id ?? 'sin-id').replace(/[^\w-]/g, '_');

ejecutar((entrada) => {
  const { hook_event_name: evento, tool_input: datos = {}, agent_type: agente } = entrada;
  const linea = { evento, sesion: entrada.session_id, agente: agente ?? 'cerebro', modelo: entrada.model };

  if (evento === 'SubagentStart' || evento === 'SubagentStop') {
    const activo = rutaRegistro('activos', `${seguro(entrada.agent_id)}.json`);
    if (evento === 'SubagentStart') escribirJson(activo, { agente, sesion: entrada.session_id, desde: Date.now() });
    else fs.rmSync(activo, { force: true });
  } else {
    linea.herramienta = entrada.tool_name;
    linea.detalle = ocultarSecretos(datos.command ?? datos.file_path ?? datos.notebook_path ?? datos.subagent_type ?? '').slice(0, 300);
    if (evento === 'PostToolUseFailure') linea.error = ocultarSecretos(entrada.error).slice(0, 300);
  }

  if (evento === 'SubagentStop' && ['auditor', 'vigilador'].includes(agente)) {
    const texto = String(entrada.last_assistant_message ?? '');
    const veredicto = [...texto.matchAll(/VEREDICTO:\W*(APROBADO|RECHAZADO)/gi)].at(-1)?.[1].toUpperCase() ?? 'SIN VEREDICTO';
    linea.veredicto = veredicto;
    const fecha = new Date().toISOString();
    const datosVeredicto = {
      tarea: leerEncargo()?.id ?? null, veredicto, huella: huella(inventario()), fecha, informe: ocultarSecretos(texto),
    };
    // El último sirve para el cierre; la copia con fecha conserva las auditorías anteriores.
    escribirJson(rutaRegistro('veredictos', `${agente}.json`), datosVeredicto);
    escribirJson(rutaRegistro('veredictos', `${fecha.replace(/[:.]/g, '-')}-${agente}.json`), datosVeredicto);
  }
  anotar(linea);
}, 1);
