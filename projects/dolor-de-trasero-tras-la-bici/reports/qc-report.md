# Informe de QC — máster v03

**Estado: APROBADO PARA REVISIÓN. Falta la aprobación final del usuario antes de publicar.**

## Cambios respecto a v02 (más detalle y realismo, sin gastar créditos)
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
| `renders/v03/master_v03_subtitulado.mp4` | TikTok, Reels y Shorts: subtítulos quemados con la palabra activa resaltada |
| `renders/v03/master_v03_limpio.mp4` | Máster sin subtítulos (para CapCut) |
| `subtitles/narracion.srt` | Subtítulos con los tiempos reales de cada palabra |

## Técnico (las dos versiones)
- 39,70 s, 1080x1920, 30 fps, H.264, AAC a 48 kHz ✅ (`validate_video.py`)
- Fotogramas negros: ninguno. Imagen congelada más de 1,5 s: ninguna ✅
- Silencios: solo 1,45 s al final, después de "saludables"; es el cierre previsto ✅
- Sonoridad: −15,4 LUFS y pico de −4,1 dBFS, sin saturación ✅
- Tamaño: 13 MB (limpio) y 14 MB (subtitulado).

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
Gráficos creados con código ✅. Tipografía Inter (licencia SIL OFL) ✅. Voz generada con tu cuenta de ElevenLabs; revisa la licencia comercial de tu plan ⚠️. Sin música.
