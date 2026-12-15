# Storyboard v1 — Qué le hace una bebida energética a tu cuerpo

Formato anterior, con paleta cambiada a **negro + verde fosforescente (#39FF14)**: gráficos animados hechos por código (`render_motion.py`) sobre clips reales con grade verde y oscuro. Los tiempos son estimados (unos 45 s) y se ajustan a la voz real cuando exista.

Fuentes de imagen:
- **Código:** gratis, lo hago yo.
- **Mixkit:** clips reales gratis, con licencia libre.
- **Gemini:** imágenes que generas tú en la app de Gemini, gratis.

| Escena | Tiempo | Narración | Visual | Fuente |
|---|---|---|---|---|
| S01 | 0,0–2,5 | ¿Qué le hace una bebida energética a tu cuerpo? | Lata fría con gotas y empuje lento de cámara. Título grande "¿Qué le hace a tu cuerpo?" | **Gemini IMG1** + código |
| S02 | 2,5–9,0 | Una lata típica trae unos 80 mg de cafeína y 27 g de azúcar: más que el límite ideal de la OMS… | IMG1 oscurecida. Contadores que suben a "80 mg cafeína" y "27 g azúcar". Barra "Ideal OMS al día: 25 g" que el azúcar de la lata rebasa en rojo | IMG1 + código |
| S03 | 9,0–15,0 | Al beberla, la cafeína pasa rápido a la sangre… entre los 15 minutos y las 2 horas | Persona bebiendo de noche (1,5 s). Después, la curva de cafeína en sangre se dibuja y se ilumina la franja de 15 min a 2 h con el chip "PICO" | **Gemini IMG2** + código |
| S04 | 15,0–20,0 | Ahí bloquea la adenosina, la señal de cansancio de tu cerebro… | Cerebro neón verde. Las moléculas de adenosina (azules) intentan encajar en los receptores, la cafeína (amarilla) los ocupa antes y aparece el chip "ALERTA ↑" | código |
| S05 | 20,0–25,5 | ¿Y el azúcar? En estudios, durante la primera hora, la gente se sintió más cansada, no menos | Clip real de una persona cansada en la oficina. Chip "1.ª hora: + cansancio" y la nota pequeña "Metaanálisis · 31 estudios" | Mixkit 23288 (mujer cansada en la oficina) |
| S06 | 25,5–33,0 | Cinco horas después, aún tienes cerca de la mitad… puede quitarte el sueño | Reloj de 0 h a 5 h con la barra de cafeína bajando del 100 % al 50 %. Corte a la lata en la mesita de noche. Después, clip de insomnio con la luna | código + **Gemini IMG3** + Mixkit 51399 |
| S07 | 33,0–39,0 | Y en exceso: casi un litro subió la presión arterial y alteró la actividad eléctrica del corazón… | Corazón neón verde latiendo, trazo de ECG, medidor de presión que sube. Chips "≈ 1 litro" y "voluntarios sanos" | código |
| S08 | 39,0–42,0 | Si la tomas, con moderación y lejos de la noche | Lista con check: "Con moderación" y "Lejos de la noche" sobre la lata de día | **Gemini IMG4** + código |
| S09 | 42,0–45,0 | Esto fue Ke salud hable. ¡Síguenos…! | Logo "Ke salud hable" y "Síguenos" | Mixkit 51383 (cierre de vídeos anteriores) + código |

Música: Mixkit 588 "Relax Beat" (la de siempre). Efectos: whoosh en cada cambio de escena, un "pop" en los contadores y un latido suave en S07.

## Prompts para Gemini (copiar y pegar)

Al generarlas:
- Si una imagen sale horizontal, pídele: "hazla en formato vertical 9:16".
- Si sale con letras o un logo, pídele: "repítela sin ningún texto ni logotipo".
- Descárgalas a la máxima calidad y súbelas aquí con su nombre: IMG1, IMG2, IMG3 e IMG4.

**IMG1 — Lata protagonista**
Fotografía de producto hiperrealista de una lata alta de bebida energética de 500 ml, genérica, sin marca, sin texto y sin logotipos, de aluminio negro mate con un enorme rayo eléctrico verde neón, grueso, sólido y relleno, que ocupa casi todo el frente de la lata de arriba abajo, con chispas y pequeños arcos de electricidad verde que salen de sus bordes y brillan sobre el metal, como único símbolo, cubierta de gotas de condensación muy frías, de pie sobre una superficie negra brillante que la refleja. Fondo negro con luces de neón verde fosforescente desenfocadas (bokeh). Iluminación de estudio con contraluz verde neón que marca el borde de la lata. Formato vertical 9:16, la lata centrada en el tercio inferior y espacio vacío arriba.

**IMG2 — Persona bebiendo de noche**
Fotografía realista de un joven adulto latino sentado en su escritorio de noche, bebiendo de una lata alta negra mate con un enorme rayo eléctrico verde neón, grueso y relleno, que ocupa casi todo el frente, con chispas de electricidad verde, genérica, sin marca ni texto. Su cara está iluminada por la luz de la pantalla del ordenador y la habitación está a oscuras con reflejos verde neón. Ambiente cinematográfico, poca profundidad de campo, sin ningún texto ni logotipo. Formato vertical 9:16.

**IMG3 — Lata en la mesita de noche**
Fotografía realista y cinematográfica de una lata alta negra mate con un enorme rayo eléctrico verde neón, grueso y relleno, que ocupa casi todo el frente, con chispas de electricidad verde, abierta, genérica, sin marca ni texto, sobre una mesita de noche junto a una cama deshecha. Al lado, un reloj despertador analógico de agujas que marca las 2 en punto. Habitación oscura con luz de luna fría y un brillo verde neón tenue que sale de la lata. Sin personas, sin texto ni logotipos. Formato vertical 9:16, con espacio vacío arriba.

**IMG4 — Lata de día (consejo final)**
Fotografía realista de una lata alta negra mate con un enorme rayo eléctrico verde neón, grueso y relleno, que ocupa casi todo el frente, con chispas de electricidad verde, genérica, sin marca ni texto, sobre una mesa de madera junto a una ventana con luz natural de mañana, cálida y luminosa. Al lado, un vaso de agua. Ambiente limpio y tranquilo. Sin personas, sin texto ni logotipos. Formato vertical 9:16, con espacio vacío arriba.

Nota: la lata lleva un rayo verde neón como símbolo propio. Evoca la estética "negro y verde neón" sin el nombre ni el logotipo de ninguna marca real (ni garras ni letras parecidas).

## Coste estimado
- Imágenes: 0 (Gemini, desde tu cuenta)
- Clips y música: 0 (Mixkit)
- Gráficos y montaje: 0 (código)
- Voz Diego León, eleven_v4, unos 830 caracteres: **≈ 400 créditos** de ElevenLabs (medido: unos 0,49 por carácter). Solo se gasta cuando lo apruebes.

## v01 (sin imágenes de Gemini) — lo que se renderizó
La lata se dibuja por código (negra con rayo eléctrico verde neón) en lugar de IMG1–IMG4. Escenas y tiempos reales en `scenes.json` (52,4 s): S01 gancho · S02 lata 80 mg / 27 g vs OMS · S03 curva en sangre · S04 cerebro y adenosina · S05 azúcar (Mixkit 23288) · S06 5 horas · S07 insomnio (Mixkit 51399) · S08 corazón · S09 consejos · S10 Ke salud hable + síguenos.
La v02 sustituirá la lata dibujada y añadirá planos con IMG1–IMG4 cuando el usuario las suba.

## v02 — Imágenes extra pedidas (azúcar, torrente sanguíneo y cada tiempo)

Rótulo de tiempo fijo arriba a la izquierda en cada fase: MINUTO 0 → 15 MIN–2 H → 1.ª HORA → 5 HORAS → NOCHE.
Para que la lata sea siempre la misma, adjunta IMG1 en Gemini y escribe: "usa exactamente esta misma lata".

| Escena | Tiempo | Narración | Imágenes | Rótulo |
|---|---|---|---|---|
| 1 | 0,0–2,8 | ¿Qué le hace una bebida energética a tu cuerpo? | IMG1 | — |
| 2 | 2,8–12,0 | 80 mg de cafeína y 27 g de azúcar… límite de la OMS | IMG1 (cafeína) → **IMG5 azúcar** (desde "27 gramos") + contadores y barra OMS | — |
| 3 | 12,0–18,2 | Al beberla, la cafeína pasa rápido a la sangre… 15 minutos y 2 horas | IMG2 ("Al beberla") → **IMG6 torrente sanguíneo** ("a la sangre") → curva de cafeína | MINUTO 0 → 15 MIN–2 H |
| 4 | 18,2–24,0 | Ahí bloquea la adenosina… te sientes alerta | **IMG7 cerebro** + receptores (gráfico) → **IMG8 persona alerta** | 15 MIN–2 H |
| 5 | 24,0–30,1 | ¿Y el azúcar? … más cansada, no menos | **IMG9 bajón de la primera hora** | 1.ª HORA |
| 6 | 30,1–34,3 | Cinco horas después… la mitad de la cafeína | **IMG10 atardecer, 5 horas después** + barra 100 % → 50 % | 5 HORAS |
| 7 | 34,3–37,6 | Por la tarde, puede quitarte el sueño | IMG3 → clip de insomnio (Mixkit) | NOCHE |
| 8 | 37,6–44,4 | En exceso: presión arterial y actividad eléctrica del corazón | **IMG11 corazón** + ECG y presión | EN EXCESO |
| 9 | 44,4–47,8 | Con moderación y lejos de la noche | IMG4 + lista con check | — |
| 10 | 47,8–52,4 | Esto fue Ke salud hable… | IMG1 + logo | — |

**IMG5 — Azúcar**
Fotografía de producto hiperrealista: la misma lata alta negra mate con el enorme rayo eléctrico verde neón, tumbada sobre una superficie negra brillante, de la que se derrama una montaña de azúcar blanco granulado, con varios terrones de azúcar apilados al lado. Los cristales de azúcar brillan con reflejos verde neón. Fondo negro con bokeh verde fosforescente. Sin texto ni logotipos. Formato vertical 9:16, con espacio vacío arriba.

**IMG6 — Torrente sanguíneo**
Render 3D científico e hiperrealista del interior de un vaso sanguíneo: glóbulos rojos en forma de disco fluyendo por un túnel rojo oscuro, y entre ellos pequeñas partículas brillantes verde neón (la cafeína) que viajan con la corriente. Iluminación cinematográfica, profundidad de campo, ambiente oscuro. Sin texto ni etiquetas. Formato vertical 9:16.

**IMG7 — Cerebro**
Render 3D hiperrealista de un cerebro humano visto de lado, flotando sobre fondo negro, con redes de neuronas iluminadas en verde neón que se activan como pequeños destellos eléctricos. Estilo documental científico, elegante, sin exceso de brillo. Sin texto ni etiquetas. Formato vertical 9:16, cerebro centrado en la mitad superior.

**IMG8 — Alerta (pico de cafeína)**
Fotografía cinematográfica de un joven adulto latino con los ojos muy abiertos y despierto, sentado de noche frente al ordenador, con la lata negra con rayo verde neón en la mano. Luz de pantalla en la cara y reflejos verde neón en la habitación oscura. Sin texto ni logotipos. Formato vertical 9:16.

**IMG9 — Bajón de la primera hora**
Fotografía cinematográfica de la misma persona, ahora cansada y desplomada sobre el escritorio con la cabeza apoyada en el brazo, la lata negra con rayo verde neón vacía y caída a su lado. Habitación oscura, luz tenue de la pantalla, tono verde apagado. Sin texto ni logotipos. Formato vertical 9:16.

**IMG10 — 5 horas después**
Fotografía realista de un escritorio al atardecer: luz naranja por la ventana, un reloj de pared analógico de agujas que marca las 7, y la lata negra con rayo verde neón vacía sobre la mesa. Ambiente cálido que empieza a oscurecer, con un leve brillo verde de la lata. Sin personas, sin texto ni logotipos. Formato vertical 9:16, con espacio vacío arriba.

**IMG11 — Corazón**
Render 3D hiperrealista de un corazón humano anatómico sobre fondo negro, latiendo, con una línea de electrocardiograma verde neón que pasa por delante y un ligero resplandor rojo. Estilo documental médico, elegante. Sin texto ni etiquetas. Formato vertical 9:16, corazón centrado.
