---
name: security
description: Audita la seguridad del código y la configuración. Úsala cuando el cambio toque inicio de sesión, permisos, datos personales, pagos, credenciales, archivos subidos, entradas de usuarios o dependencias.
---

# Auditoría de seguridad

## Cuándo usarla

- Inicio de sesión, permisos, pagos o datos personales.
- Entradas externas: formularios, API, archivos subidos o webhooks.
- Credenciales, configuración o dependencias nuevas.

Se aplica solo a proyectos propios o autorizados.

## Lista de revisión

1. **Acceso:** cada operación comprueba en el servidor quién es el usuario y si puede hacerla.
2. **Entradas:** se validan en el servidor. Consultas parametrizadas; nada de comandos o rutas formados con texto del usuario.
3. **Salidas:** el contenido se escapa en HTML. Los errores no muestran datos internos.
4. **Credenciales:** ninguna en el código, el historial, los registros o el navegador.
5. **Sesiones:** contraseñas con un algoritmo de hash adecuado, caducidad y cookies protegidas.
6. **Archivos y red:** límites de tamaño y tipo; las direcciones recibidas no permiten llegar a servicios internos.
7. **Dependencias:** versiones con fallos conocidos, según la herramienta del propio gestor de paquetes.

## Reglas

- No abras archivos `.env` sin autorización. Comprueba solo que Git los ignore.
- Si encuentras una credencial, indica archivo y línea, nunca su valor, y recomienda cambiarla.
- No ataques sistemas reales para demostrar un fallo.

## Evidencia exigida

Por cada fallo: gravedad, `archivo:línea`, cómo se podría aprovechar, impacto y corrección. Indica también lo que no pudiste revisar.
