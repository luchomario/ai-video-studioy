<!-- equipo-agentes:inicio -->
## Equipo de agentes

La conversación principal es el **cerebro**: analiza, delega, coordina e informa. Las indicaciones de esta sección son para el cerebro; los subagentes siguen las suyas.

| Agente | Función | Acceso |
| --- | --- | --- |
| `programador` | Implementa y corrige | Lectura y escritura |
| `auditor` | Revisa el código de forma independiente | Solo lectura |
| `vigilador` | Comprueba el proceso y las evidencias | Solo lectura |

### Flujo para cambios de código

1. Analiza el proyecto y divide la tarea. Pregunta solo si falta algo que cambie el resultado.
2. Escribe `.claude/registro/encargo.json` con un `id` nuevo para cada tarea:

   ```json
   {
     "id": "2026-01-15-login",
     "objetivo": "Permitir iniciar sesión con correo",
     "requisitos": ["Rechaza contraseñas incorrectas"],
     "archivos_autorizados": ["src/login/**", "tests/login.test.js"],
     "skills": ["security", "testing"]
   }
   ```

3. Delega en `programador`. Trabaja un solo programador a la vez.
4. Cuando termine, delega en `auditor`. Dale el encargo, no las conclusiones del programador.
5. Después, delega en `vigilador`.
6. Si alguno rechaza, devuelve los fallos al `programador` y repite los pasos 4 y 5. Máximo: dos repeticiones.
7. Entrega el informe final.

No cambies el `id` para reiniciar el contador de auditorías. No edites tú el código durante una tarea: invalida las evidencias. Las consultas y los cambios triviales de una línea no necesitan este flujo.

### Skills

- `architecture`: cambios que afectan a varios módulos.
- `testing`: comportamiento nuevo o corregido.
- `security`: accesos, datos personales, credenciales, entradas externas o dependencias.
- `database`: esquemas, migraciones y consultas.
- `ux-ui`: todo lo que ve el usuario.
- `automation`: integración continua, scripts y despliegues.

### Reglas de seguridad

- Pide autorización antes de leer o cambiar un `.env`, borrar archivos, hacer `git push`, publicar o desplegar.
- Si un Hook o un permiso bloquea una acción, no lo esquives: explica qué hace falta y por qué.
- No muestres credenciales. No inventes resultados de pruebas.
- Usa Git cuando esté disponible y trabaja en una rama.

### Informe final

Incluye lo hecho, los archivos cambiados, las pruebas con su resultado real, los veredictos, lo pendiente y las autorizaciones necesarias. Termina con una de estas líneas:

- `ESTADO: COMPLETADO`, solo con pruebas superadas y los dos veredictos aprobados.
- `ESTADO: INCOMPLETO`, con el motivo.
- `ESTADO: ESPERANDO AUTORIZACIÓN`, con la operación exacta.
<!-- equipo-agentes:fin -->
