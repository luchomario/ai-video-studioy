---
name: testing
description: Diseña, escribe y ejecuta pruebas, y valida resultados. Úsala al añadir o cambiar comportamiento, al corregir un error o al revisar si las pruebas son suficientes.
---

# Pruebas y validación

## Cuándo usarla

- Se añade o cambia comportamiento.
- Se corrige un error: primero, una prueba que lo reproduzca.
- Hay que juzgar si las pruebas existentes bastan.

No la uses para cambios que solo afecten a documentación.

## Pasos

1. Busca el sistema de pruebas del proyecto y úsalo. No instales otro sin autorización.
2. Lista los comportamientos que probar: caso normal, límites, entradas inválidas y errores.
3. En una corrección, comprueba que la prueba nueva falla antes del arreglo.
4. Escribe pruebas independientes entre sí y sin depender de la hora, la red o el orden.
5. Ejecuta primero las pruebas afectadas y después el conjunto que corresponda.
6. Si algo falla, busca la causa. No borres, desactives ni debilites una prueba para que pase.

## Criterios

- Comprueba resultados visibles, no detalles internos.
- Simula solo lo externo: red, reloj, pagos o correo.

## Evidencia exigida

Comando ejecutado, código de salida, número de pruebas superadas y fallidas, y el mensaje de los fallos. Si no se ejecutó, escribe "no ejecutada" y el motivo. Nunca inventes un resultado.
