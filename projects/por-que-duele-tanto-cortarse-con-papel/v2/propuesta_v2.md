# KE SALUD HABLE 2.0 — Propuesta (sin gastar créditos)

Proyecto base: `por-que-duele-tanto-cortarse-con-papel` v01 (35,5 s, 7 clips C1–C7). Los archivos de v01 no se tocan; todo lo nuevo va en `v2/`.

## 1. Diagnóstico del proyecto original

Hojas de contacto: `v2/diagnostico_v01_a.png` y `v2/diagnostico_v01_b.png`.

| Clip | Qué se ve | Problema | Decisión |
|---|---|---|---|
| C1 | 0–1,8 s: el papel se dobla bajo la yema (correcto). Desde 2,6 s el papel se convierte en un borde deshilachado tipo sierra. | No hay corte visible en la yema y el borde es una "sierra" exagerada | **Regenerar** |
| C2 | Borde de papel deshilachado. La piel se abre en láminas irregulares | Anatomía falsa: la piel parece "pelarse" en capas. Demasiado gráfico | **Descartar** |
| C3 | Aparece un bloque de corte transversal con papilas dérmicas y grasa (buena idea). El corte es una V profunda | El corte atraviesa todas las capas, cuando uno de papel es superficial. El brillo es excesivo al final | **Descartar** (el concepto se reutiliza en el nuevo diseño) |
| C4 | Corte transversal con árbol de nervios brillante → morph a herida abierta con "bombillas" rojas | Brillo de ciencia ficción, la luz parece "el dolor", la herida es gigante. Hay un morph brusco | **Descartar** |
| C5 | Herida abierta → salto de ángulo a dedo completo (aprox. 3 s) | Corte de continuidad entre C4 y C5 | Solo se usan los 3,5–5 s como **plano de apoyo** (opcional) |
| C6 | Dedo con corte pequeño luminoso → mano con dedos deformes (2,5 s) | Anatomía deformada | **Descartar** (como mucho 0–1 s) |
| C7 | Mano/antebrazo tipo rayos X con brillo | Brazo extra abajo a la izquierda, demasiado brillo | **Descartar** |

Conclusión: en v01 casi nada sirve tal cual para el nivel "documental premium". Las causas raíz fueron tres:

1. Se pidió la animación sin cerrar antes cada fotograma clave anatómico.
2. Los prompts pedían "glow".
3. Se encadenaron saltos de escala muy grandes (de dedo a nervio y de ahí al cerebro) dentro de un solo clip de Kling.

En v2:
- Cada escena tendrá fotogramas inicial y final aprobados por ti antes de animar.
- La luz de la señal se dibuja en postproducción, de forma controlada y discreta.
- Ningún clip cambia de escala más de un nivel.

Reutilizable de v01: la música (music_588), la mezcla y el sistema de etiquetas y subtítulos (`render_zoom.py`), la investigación y la publicación.

Correcciones a tu brief:
- La cuenta de ElevenLabs actual es **Creator (131.000 créditos/mes)**, no Starter. Quedan aprox. **118.900** créditos, que se renuevan el 13-01-2027.
- El original tiene **7 clips**, no 6.
- **Tensión científica.** Tu brief pide un borde "como navaja, sin sierra", pero las fuentes (Ohio State, Live Science) dicen que el borde del papel es microscópicamente irregular, de fibras prensadas. Propuesta: a escala macro, filo finísimo y limpio; a escala microscópica, fibras sutiles y finas, sin dientes de sierra. El guion no dirá "sierra".

## 2. Las seis escenas (≈45 s)

| # | Tiempo | Escena | Cámara | Etiquetas (en post) |
|---|---|---|---|---|
| 1 | 0,0–7,5 | **El corte.** El borde del papel roza solo la yema del índice. Queda una línea fina y superficial, con una gota mínima | Macro lateral, cámara lenta, poca profundidad de campo | Yema del dedo · Huella dactilar · Zona del corte |
| 2 | 7,5–15 | **Borde microscópico y lesión.** El filo del papel visto de cerca (fibras finas). Luego la superficie de la piel con una ranura poco profunda que solo abre la epidermis | Empuje lento hacia dentro. Fundido "match cut" de la línea del corte | Borde del papel · Fibras de celulosa · Epidermis abierta |
| 3 | 15–22,5 | **Tres capas.** Bloque de corte transversal de la yema: epidermis con crestas, dermis con papilas, vasos y nervios, e hipodermis con lóbulos de grasa. La muesca del corte solo arriba | Órbita lenta de 20°. Transición: la cámara "entra" por la ranura | Epidermis · Dermis · Hipodermis · Vaso sanguíneo · Tejido adiposo |
| 4 | 22,5–30 | **Terminaciones y nociceptores.** Primer plano microscópico de una papila dérmica: corpúsculo de Meissner en la papila, discos de Merkel en la base de la epidermis y terminaciones libres finas que suben hasta la epidermis. Cada receptor tiene una forma distinta | Empuje lento. Fondo oscuro | Nociceptor (terminación libre) · Corpúsculo de Meissner · Célula de Merkel · Fibra nerviosa |
| 5 | 30–38 | **Activación y transmisión.** Figura anatómica semitransparente, sola: un brazo, la médula espinal y el cerebro. En post, un pulso de luz tenue viaja del dedo por el nervio a la médula y al cerebro. Se ilumina un área cortical | Grúa lenta que sube de la mano al cerebro | Nervio · Médula espinal · Cerebro: "aquí se interpreta como dolor" |
| 6 | 38–45 | **Por qué duele tanto.** Vuelta al dedo real con el corte pequeño. El dedo se flexiona y toca una superficie. Las tarjetas aparecen en secuencia | Macro, luz cálida, cierre | Alta sensibilidad · Muchos receptores · Herida abierta y poco profunda · Cada movimiento la estimula |

La secuencia de la escena 5 (contacto → lesión → tejido alterado → nociceptor activado → señal → cerebro) se marca con 6 microtextos breves. La luz es un **pulso fino y blanco cálido** sobre el trazado del nervio, nunca una explosión roja ni un "rayo de dolor".

## 3. Guion reescrito (130 palabras ≈ 46 s)

| Escena | Narración |
|---|---|
| 1 | Un papel. Un roce de medio segundo. Y aun así, duele muchísimo. ¿Por qué? |
| 2 | Su borde parece liso, pero de cerca es un filo de fibras prensadas. Y apenas abre la capa más superficial de la piel. |
| 3 | La piel tiene tres capas: la epidermis por fuera; la dermis, con vasos y nervios; y la hipodermis, con grasa. |
| 4 | Ahí viven receptores distintos. Unos detectan el tacto. Otros, los nociceptores, son terminaciones libres que llegan casi hasta la superficie. |
| 5 | El corte los activa. La señal viaja por el nervio hasta la médula espinal y sube al cerebro. Y es el cerebro quien la interpreta como dolor. |
| 6 | La yema es una de las zonas con más receptores del cuerpo. La herida es poco profunda, queda abierta, y cada vez que mueves el dedo, la vuelves a estimular. Pequeño corte, gran alarma. |

Verificación de datos (sin cifras inventadas):

| Afirmación | Fuente |
|---|---|
| Borde de fibras prensadas | Ohio State Wexner; Live Science |
| Nociceptores = terminaciones libres en dermis y epidermis | StatPearls, *Physiology, Nociceptive Pathways* (NBK470255); *Physiology, Nociception* (PMID 31855389) |
| Nervio → médula → cerebro (vía espinotalámica) | StatPearls |
| "Una de las zonas con más receptores" | Johansson & Vallbo 1979 (receptores del tacto). No se dice "de dolor", y Texas A&M advierte que la explicación de la densidad no está cerrada |
| Herida superficial, abierta, que se reestimula al moverse | Ohio State Health; Big Think |

## 4. Diseño visual

- **Estilo:** documental científico premium, 3D hiperrealista, fondo gris carbón (#1b1d21) con viñeta suave, luz de estudio lateral y un contraluz frío tenue, profundidad de campo macro y grano fino.
- **Paleta por tejido:**

  | Tejido | Color y textura |
  |---|---|
  | Epidermis | Beige rosado, estratificada, crestas |
  | Dermis | Rosa más denso, fibrosa (colágeno) |
  | Vasos | Rojo oscuro, finos |
  | Nervios | Blanco marfil mate, **sin brillo** |
  | Hipodermis | Lóbulos amarillo pálido con tabiques |

- **Receptores con morfología diferenciada:**
  - Meissner: ovoide en espiral, dentro de la papila.
  - Merkel: discos pequeños en la base de la epidermis.
  - Terminaciones libres: filamentos muy finos y ramificados que entran en la epidermis.
  - Pacini (opcional): capas de cebolla en la profundidad.
  - Distribución escasa y lógica, no repetida por todas partes.
- **La luz de la señal** se hace en post con `render_zoom.py` (nuevo módulo de trazado): un punto de 6–8 px con una estela de 120 px, opacidad máxima del 70 %, ease-in-out de 1,2 s por tramo, color #FFE9C7. Así no depende de Kling y no parece ciencia ficción.
- **Etiquetas:** las mismas cajas blancas de v01 con línea guía y punto, en español, Montserrat/DejaVu 42 px. Aparecen con un fundido de 6 fotogramas y nunca hay más de 3 a la vez.
- **Transiciones:**
  - Los clips se encadenan con fotograma inicial y final (el final de una escena es el inicio de la siguiente).
  - Entre escenas hay *match cuts* y empujes con fundido de 8 fotogramas.
  - Así se corrige el salto C4→C5.
- **Control de anatomía:**
  - Todos los prompts de vídeo incluyen un negativo de "extra limbs, extra fingers, duplicate hands, deformed anatomy, glow, neon, sci-fi, text".
  - Antes de animar reviso cada fotograma clave a pantalla completa. Si un fotograma sale mal, solo se repite esa imagen (409 créditos), no el clip.

## 5. Prompts individuales (en inglés para los modelos)

Fotogramas clave: seedream-5-pro, 9:16, 2K. Clips: kling-2.5-turbo, 5 s, 9:16, cfg 0.5.

Negativo común de vídeo: `extra limbs, extra fingers, second hand, duplicated anatomy, deformed fingers, glowing, neon, sci-fi, hologram, x-ray, blood splatter, torn skin, jagged saw edge, text, letters, watermark`

**K1 — escena 1, inicio.** Extreme macro photograph of a human index fingertip pad with visible fingerprint ridges, the very thin straight edge of a sheet of white printer paper touching only the center of the pad at a shallow angle, the paper edge razor-thin and clean at this scale, soft studio side light, dark charcoal background, shallow depth of field, photoreal, documentary science style, single hand only.

**K2 — escena 1, final.** Same fingertip and framing as K1, the paper has slid past and moved out of frame, a very fine short straight superficial line on the fingertip pad, one tiny clear droplet beginning at the line, skin otherwise intact, photoreal macro, dark charcoal background.

**V1 — K1→K2.** Slow-motion macro: the thin paper edge glides across the fingertip pad and leaves behind a fine, shallow straight line on the skin surface, gentle pressure deforms the pad slightly, camera almost static with a subtle push in, realistic skin, educational scientific film.

**K3 — escena 2, inicio.** Scientific microscope-style 3D render of the cut edge of a sheet of paper seen in profile: very thin edge made of compressed fine cellulose fibers, a few delicate microfibers, no jagged teeth, soft lighting, dark background, premium documentary look.

**K4 — escena 2, final.** Hyperrealistic 3D close-up of fingertip skin surface with fingerprint ridges, a narrow shallow slit that opens only the outermost layer of skin (epidermis), the edges slightly separated, a tiny amount of clear fluid, no deep wound, dark background, scientific documentary style.

**V2 — K3→K4.** The camera drifts along the paper fiber edge and transitions into the fingertip surface where a narrow, shallow slit in the outer skin layer is revealed, slow continuous push in, educational scientific 3D animation.

**K5 — escena 3.** Premium medical 3D cross-section block of fingertip skin:
- Thin stratified epidermis on top with surface ridges.
- Wavy dermal papillae below it, the dermis dense pink fibrous tissue with a few small blood vessels and fine ivory nerve fibers.
- A deeper hypodermis made of pale yellow fat lobules with thin septa.
- A small shallow notch only in the epidermis at the top.
- Distinct textures for each layer, matte materials, no glow, dark charcoal background, soft studio light, single block only.

**V3 — K4→K5.** The camera dives into the shallow slit in the skin surface and the view transforms into a cross-section of the skin layers below the cut, smooth continuous move, slow orbit at the end, matte realistic tissue, no glow.

**K6 — escena 4.** Microscopic 3D render inside fingertip skin, one dermal papilla:
- An oval spiral Meissner corpuscle inside the papilla.
- A few small Merkel discs at the base of the epidermis.
- Several very fine branching free nerve endings rising from a nerve fiber into the epidermis, ending just below the surface.
- Each receptor type with a different shape, sparse and anatomically placed, ivory nerve tissue, matte, no glow, dark background, scientific documentary style.

**V4 — K5→K6.** Slow push into the dermal papilla below the notch in the skin, revealing fine nerve endings reaching into the epidermis, calm continuous camera move, matte realistic tissue.

**K7a — escena 5, inicio.** Hyperrealistic semi-transparent anatomical 3D model of ONE human right hand and forearm, front view, the digital nerve running from the index fingertip along the forearm shown as a fine ivory line, single arm only, matte, no glow, dark charcoal background, premium medical documentary look.

**K7b — escena 5, final.** Hyperrealistic semi-transparent anatomical 3D model of ONE human upper body seen from behind at three-quarter angle: one arm with its nerve, the spinal cord, and the brain, fine ivory nerve pathways, matte, no glow, dark charcoal background, single figure, anatomically correct.

**V5 — K7a→K7b.** Slow crane move from the hand up along the arm to the spinal cord and the brain of the same single semi-transparent anatomical figure, smooth continuous camera, no extra limbs.

**K8 — escena 6.** Photoreal macro of a real index fingertip with a very small fine superficial cut on the pad, the finger gently pressing on a wooden table surface, warm soft light, dark background, shallow depth of field, single hand only.

**V6 — K8 (solo inicio).** The finger slowly bends and presses lightly on the table, then lifts, the small cut on the pad remains visible, calm realistic motion, macro, cinematic.

## 6. Voz

Requisitos: hombre adulto, español latino neutro, tono medio-grave, natural, documental. Candidatas de la biblioteca de ElevenLabs (escuchar el preview es gratis):

| Voz | ID | Perfil | Preview |
|---|---|---|---|
| **ALCAR — Voz profunda documental** | hyNQoer8UTzqD00Z2eMq | Grave, con fuerza, adulto, latino | https://api.us.elevenlabs.io/v1/voices/hyNQoer8UTzqD00Z2eMq/previews/audio?payload=eyJ2b2ljZV9zb3VyY2UiOiJjdXN0b20iLCJ3b3Jrc3BhY2VfaWQiOiJlNDhlNjVmYjMxY2U0MWZjYTFiOTBhMWJiMTQ5ZDdmNyIsImZpbGVuYW1lIjoialhjZVRDcXU5NFZzSmZLY2tDQmYubXAzIiwidGltZXN0YW1wIjoxNzk3MzMyNDAwMDAwMDAwfQ%3D%3D |
| **José — Deep Narrator** | IRMgeffQK9Z1l3GUvUHC | Profunda, serena, pausada, documental | https://storage.googleapis.com/eleven-public-prod/database/workspace/c6e8d20a62d741d79f0787d7eb6ad4d1/voices/IRMgeffQK9Z1l3GUvUHC/23M6c7datf8DfAnrmzIB.mp3 |
| **Lázaro — Deep Narrator** | 3amlBWhQrrewyPfd6zPh | Ligeramente grave, envolvente, curiosidad | https://storage.googleapis.com/eleven-public-prod/database/workspace/64fcd490dd604ec7bf2d4c64deb9d421/voices/3amlBWhQrrewyPfd6zPh/RFpWYExOnuT8vNmgZYe2.mp3 |
| Diego — Voz narrativa profunda (reserva) | PYVTo00Q8WsiZWb97ZHV | Barítono cálido, documental | https://storage.googleapis.com/eleven-public-prod/database/workspace/524b648ee9264f2a84c157b89fa801ad/voices/PYVTo00Q8WsiZWb97ZHV/58631de3-9cb6-4db4-9c12-68fcda556b5a.mp3 |

Prueba de voz propuesta: las escenas 1 y 2 del guion nuevo (aprox. 200 caracteres) con cada una de las 3 primeras voces, con el modelo eleven_v4. El coste estimado es de **aprox. 100 créditos por voz, unos 300 en total** (medido en v01: unos 0,49 créditos por carácter). Te paso los 3 MP3 y tú eliges.

## 7. Presupuesto real

Costes medidos en este proyecto:

| Recurso | Créditos |
|---|---|
| Fotograma seedream-5-pro 2K | 409 |
| Clip kling-2.5-turbo de 5 s | 1.060 |
| Voz eleven_v4 | aprox. 0,49 créditos por carácter |

Kling 3 Pro **no está medido**: ElevenLabs estima 5.090 créditos por clip (en Kling 2.5 la estimación fue el doble de lo cobrado, pero no lo doy por hecho).

| Partida | Económico | **Recomendado** | Premium |
|---|---|---|---|
| Fotogramas clave | 4 (K1, K2, K5, K6) = 1.636 | 9 = 3.681 | 9 = 3.681 |
| Clips animados | 1 (V1) = 1.060 | 6 (V1–V6) × 1.060 = 6.360 | 6 × kling-3-pro ≈ 30.540 (estimado) |
| Prueba de voz (3 voces) | 300 | 300 | 300 |
| Narración final (aprox. 780 caracteres) | 380 | 380 | 380 |
| **Total previsto** | **≈ 3.380** | **≈ 10.720** | **≈ 34.900 (estimado)** |
| Reserva para repeticiones | +1.500 | +3.000 | +10.000 |
| Resultado | Solo el corte se anima de nuevo. Las capas y los receptores son fotogramas fijos con movimiento de cámara, y la señal al cerebro es un gráfico 2D en post | Las 6 escenas animadas, con continuidad encadenada | Igual que el Recomendado, con más detalle de movimiento y textura |

Saldo actual: aprox. 118.900 créditos. Todas las opciones caben, y el Recomendado deja más de 100.000 libres.

Hay tres puntos de aprobación. No gasto nada sin tu OK en cada uno:

1. **Prueba de voz** (aprox. 300 créditos). Eliges la voz.
2. **Fotogramas clave** (3.681 en el Recomendado). Te enseño la hoja de contactos antes de animar.
3. **Animación, narración y montaje** (6.360 + 380). Luego viene el render final: MP4 9:16 1080×1920 a 30 fps en H.264, con música, efectos, etiquetas, subtítulos y QC.
