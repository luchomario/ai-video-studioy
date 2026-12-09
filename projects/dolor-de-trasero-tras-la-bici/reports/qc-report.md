# Informe de QC — máster v04

**Estado: APROBADO PARA REVISIÓN. Falta la aprobación final del usuario antes de publicar.**

## Cambios respecto a v03 (sin gastar créditos)
- Movimiento de cámara tipo documental: acercamiento o alejamiento lento en cada escena, con un pequeño impulso en el corte (`render_motion.py --camera`). Los subtítulos no se mueven.
- Banda sonora propia generada con código (`make_sound.py`): música ambiental suave (Am–F–C–G, 104 BPM) que baja sola cuando habla la voz, más un "whoosh" en cada cambio de escena. Al ser sintetizada, no hay licencias de terceros.
- Mezcla final en `voiceover/mezcla_v04.m4a`, normalizada para redes. La música queda unos 15 dB por debajo de la voz.

## Cambios de v03 respecto a v02 (más detalle y realismo)
- Huesos con sombreado en gradiente, contorno, textura porosa y sombra de contacto. La pelvis tiene alas ilíacas, sacro con forámenes y agujeros obturadores con profundidad.
- Bicicleta detallada: neumáticos con dibujo, llantas, 18 radios, buje, transmisión con cadena, sombra y carretera en movimiento.
- Capas del tejido con textura: fibras musculares, lóbulos de grasa, vaso sanguíneo y glóbulos rojos.
- Isquiotibiales y glúteos con fibras y tendón; nervio pudendo con brillo suave.
- Fondo con foco de luz, viñeta, grano y partículas desenfocadas. Tarjetas y rótulos con sombra y degradado.
- La voz, el texto y los tiempos no cambian respecto a v02.

## Cambios de v02 respecto a v01
- Nombre del canal sin tilde: "Ke salud hable" (voz, rótulo y documentos).
- Voz más animada mediante tags de eleven_v4 ([excited], [curious], [surprised], [warmly]). Las indicaciones están en `voiceover/narracion_con_tags.txt`.
- Exclamaciones en "¡es la presión!", "¡por eso el hormigueo!" y "¡Síguenos…!".
- Etiqueta "isquiotibiales" movida para no tapar los subtítulos.

## Archivos
| Archivo | Uso |
|---|---|
| `renders/v04/master_v04_subtitulado.mp4` | TikTok, Reels y Shorts: subtítulos quemados con la palabra activa resaltada |
| `renders/v04/master_v04_limpio.mp4` | Máster sin subtítulos (para CapCut) |
| `subtitles/narracion.srt` | Subtítulos con los tiempos reales de cada palabra |

## Técnico (las dos versiones)
- 39,70 s, 1080x1920, 30 fps, H.264, AAC a 48 kHz ✅ (`validate_video.py`)
- Fotogramas negros: ninguno. Imagen congelada más de 1,5 s: ninguna ✅
- Silencios: ninguno; la música cubre las pausas y se desvanece al final ✅
- Sonoridad: −13,8 LUFS y pico de −2,4 dBFS, sin saturación ✅
- Tamaño: 38 MB (limpio) y 39 MB (subtitulado). Pesan más por el movimiento de cámara y el grano; están dentro de los límites de TikTok e Instagram.
- ⚠️ Pendiente de escucha: comprobar que la música no distraiga de la voz.

## Voz
- Diego León (`JArSt77V5Tbp93A7a5fO`), eleven_v4, una toma de 754 créditos.
- El texto coincide palabra por palabra con `voiceover/narracion.txt`; los tags no se pronuncian ✅
- ⚠️ Pendiente de escucha humana: la pronunciación de "isquiáticas", "isquiotibiales" y "pudendo", y si el tono animado suena natural.

## Sincronía y visual
- Escenas alineadas con los tiempos de cada palabra; cambio visual cada 1,4–6 s, con momentos internos en S03–S07 ✅
- Subtítulos en y ≈ 1400–1480 px; los títulos y las etiquetas no se solapan con ellos ✅
- Solo un subtítulo termina en palabra corta ("…en los pedales cada / diez a quince minutos"); es aceptable.

## Revisión factual
Consulta `research.md`. ⚠️ Antes de publicar, abre la página de British Cycling (recomendación de 10–15 min).

## Derechos de uso
Gráficos creados con código ✅. Tipografía Inter (licencia SIL OFL) ✅. Voz generada con tu cuenta de ElevenLabs; revisa la licencia comercial de tu plan ⚠️. Música y efectos sintetizados con código (sin licencias de terceros).
