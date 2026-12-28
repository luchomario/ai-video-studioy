---
name: database
description: Diseña y cambia bases de datos: esquemas, migraciones, índices y consultas. Úsala al crear o modificar tablas o colecciones, escribir migraciones o arreglar consultas lentas.
---

# Bases de datos

## Cuándo usarla

- Crear o cambiar tablas, colecciones, relaciones o índices.
- Escribir migraciones o mover datos.
- Corregir consultas lentas o incorrectas.

## Pasos

1. Identifica el motor, su versión y la herramienta de migraciones del proyecto.
2. Lee el esquema y las consultas que usan lo que va a cambiar.
3. Diseña con claves, tipos, valores obligatorios y restricciones en la propia base de datos.
4. Crea una migración nueva. No edites una que ya se haya aplicado.
5. Escribe cómo revertirla. Si pierde datos, dilo de forma clara.
6. Pruébala en una base local o de prueba, nunca en producción.

## Criterios

- Para cambios incompatibles: añade lo nuevo, copia los datos, cambia el código y retira lo antiguo en otro paso.
- Usa consultas parametrizadas y transacciones cuando varios cambios dependan entre sí.
- Justifica cada índice con la consulta que lo necesita y revisa el plan de ejecución.

## Requiere autorización

Borrar o vaciar tablas, borrar datos, conectarse a producción y aplicar migraciones fuera de un entorno local.

## Evidencia exigida

Migración, forma de revertirla, resultado de aplicarla en pruebas y consultas afectadas.
