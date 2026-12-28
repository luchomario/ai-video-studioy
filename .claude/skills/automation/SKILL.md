---
name: automation
description: Automatiza tareas y prepara despliegues: integración continua, scripts, contenedores y publicación. Úsala al crear o cambiar flujos de CI, scripts de compilación o procesos de despliegue.
---

# Automatización y despliegues

## Cuándo usarla

- Crear o cambiar integración continua, scripts o contenedores.
- Preparar una publicación o un despliegue.

## Regla principal

Esta Skill prepara despliegues; no los ejecuta. Publicar, desplegar, hacer `git push` o cambiar infraestructura exige la aprobación de la persona en cada ocasión.

## Pasos

1. Revisa los flujos y scripts existentes antes de crear otros.
2. Haz que cada script se detenga ante un error y se pueda repetir sin daños.
3. Ordena el flujo: instalar, revisar estilo, probar, compilar y, tras la aprobación, desplegar.
4. Fija las versiones de herramientas y acciones externas.
5. Guarda las credenciales en el gestor de secretos de la plataforma. Usa los permisos mínimos.
6. Prueba en local o en modo de simulación.

## Antes de pedir autorización

Presenta qué se publicará, dónde, el comando exacto, el resultado de las pruebas, el efecto para los usuarios y cómo volver atrás.

## Evidencia exigida

Archivos cambiados, resultado de la simulación o de las pruebas y plan de reversión. Marca como "no ejecutado" todo lo pendiente de aprobación.
