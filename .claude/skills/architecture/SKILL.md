---
name: architecture
description: Analiza y diseña la arquitectura de software. Úsala antes de cambios que afecten a varios módulos, creen un servicio o una integración, o cambien la estructura del proyecto.
---

# Arquitectura

## Cuándo usarla

- El cambio afecta a varios módulos o a sus límites.
- Hay que elegir entre varias tecnologías o estructuras.
- Se añade un servicio, una integración o una dependencia importante.

No la uses para correcciones localizadas ni para cambios de texto o estilo.

## Pasos

1. Lee la estructura, las dependencias y los puntos de entrada. Describe lo que existe antes de proponer.
2. Escribe los requisitos y las restricciones: datos, volumen, seguridad, coste y plazo. Marca lo que sea una suposición.
3. Compara dos o tres opciones solo si la decisión lo merece. Recomienda una e indica a qué se renuncia.
4. Define módulos, responsabilidades, contratos entre ellos y flujo de datos.
5. Divide el trabajo en pasos que dejen el proyecto funcionando, con los archivos de cada paso.
6. Indica cómo volver atrás.

## Criterios

- Prefiere lo que el proyecto ya usa y la solución más simple que cumpla los requisitos.
- No añadas capas para necesidades futuras que nadie pidió.
- Pide autorización para una dependencia nueva de pago o un cambio difícil de revertir.

## Evidencia exigida

Decisión y motivo, módulos afectados con sus rutas, lista de pasos y riesgos.
