// PreToolUse sobre Agent: exige un encargo, guarda el punto de partida y limita las auditorías.
import { anotar, comparar, decidir, ejecutar, escribirJson, git, inventario, leerEncargo, leerEstado, rutaRegistro } from './comun.mjs';

const MAX_AUDITORIAS = 3; // la inicial y dos repeticiones

function denegar(motivo) {
  anotar({ evento: 'ciclos', decision: 'deny', motivo });
  decidir('deny', motivo);
}

ejecutar(({ tool_input: datos = {} }) => {
  const agente = datos.subagent_type;
  if (!['programador', 'auditor', 'vigilador'].includes(agente)) return;

  const encargo = leerEncargo();
  if (!encargo) {
    if (agente === 'programador') denegar('Falta .claude/registro/encargo.json. Escribe el encargo antes de delegar.');
    return; // una auditoría suelta, sin tarea de por medio, no necesita encargo
  }
  const valido = typeof encargo.id === 'string' && encargo.id
    && Array.isArray(encargo.requisitos) && encargo.requisitos.length
    && Array.isArray(encargo.archivos_autorizados) && encargo.archivos_autorizados.length;
  if (!valido) return denegar('El encargo necesita id, requisitos y archivos_autorizados con contenido.');

  let estado = leerEstado();
  if (estado.id !== encargo.id) {
    // Cambiar el id con trabajo sin cerrar reiniciaría el contador: el punto de partida se conserva en el registro.
    if (estado.id && !estado.cerrada && comparar(estado.inicio, inventario()).length) {
      anotar({ evento: 'tarea_abandonada', tarea: estado.id, auditorias: estado.auditorias });
    }
    estado = { id: encargo.id, auditorias: 0, cerrada: false, commit: git('rev-parse', '-q', '--verify', 'HEAD')?.trim() || null, inicio: inventario() };
    anotar({ evento: 'tarea_iniciada', tarea: encargo.id });
  }
  if (agente === 'auditor') {
    if (estado.auditorias >= MAX_AUDITORIAS) {
      return denegar('Límite alcanzado: auditoría inicial y dos repeticiones. Informa a la persona con ESTADO: INCOMPLETO.');
    }
    estado.auditorias += 1;
  }
  estado.cerrada = false;
  escribirJson(rutaRegistro('estado.json'), estado);
});
