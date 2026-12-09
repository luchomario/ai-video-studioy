# Informe de QC — máster v04

**Estado: APROBADO PARA REVISIÓN. Falta la aprobación final del usuario antes de publicar.**

## Archivos
| Archivo | Uso |
|---|---|
| `renders/v04/master_v04_limpio.mp4` | Máster limpio sin subtítulos (para CapCut o retoques) |
| `renders/v04/master_v04_subtitulado.mp4` | Versión para TikTok, Reels y Shorts, con subtítulos quemados y la palabra activa resaltada |
| `subtitles/narracion.srt` | Subtítulos con los tiempos reales de cada palabra (para subirlos aparte o editarlos en CapCut) |

## Técnico (las dos versiones)
- Duración y resolución: 33,60 s, 1080x1920 ✅
- FPS, códec y audio: 30 fps, H.264, AAC a 48 kHz en estéreo ✅ (`validate_video.py`)
- Fotogramas negros: ninguno ✅. Imagen congelada más de 1,5 s: ninguna ✅
- Silencios: solo 1,45 s al final, después de "saludables"; es el cierre previsto ✅
- Sonoridad: −15,8 LUFS integrados y pico de −4,3 dBFS, sin saturación ✅. Está dentro del rango habitual en redes (−14 a −16 LUFS).
- Tamaño: 3,4 MB (limpio) y 3,9 MB (subtitulado).

## Voz
- Voz "Diego León – Calm & Educational" (`JArSt77V5Tbp93A7a5fO`), elegida por el usuario, con el modelo eleven_v4.
- El texto generado coincide palabra por palabra con `voiceover/narracion.txt`; el script lo comprueba automáticamente.
- Ritmo de unas 184 palabras por minuto: ágil, adecuado para vídeos cortos.
- ⚠️ Pendiente de escucha humana: la pronunciación de "Ke salud hablé" e "isovalérico" y la naturalidad general. Los tiempos por palabra (`voiceover/narracion_palabras.json`) indican una dicción completa y sin cortes.

## Sincronía
- Cada escena empieza 0,12 s antes de su primera palabra, según los tiempos de ElevenLabs.
- Cada subtítulo corresponde a un bloque de palabras con sus tiempos reales. No hay líneas que terminen en palabra corta, salvo "tibia," que queda sola en una línea.

## Visual
- Cambio visual cada 1,1–4,3 s ✅. S11 dura 4,3 s, pero aparece una tarjeta nueva cada 1,6 s.
- Márgenes seguros: títulos en y ≈ 340–460 px, subtítulos en y ≈ 1400–1480 px; por debajo de 1536 px no hay nada esencial ✅
- Paleta viva constante: ácido = rojo frambuesa, bicarbonato = cian, sal = verde neón ✅

## Revisión factual
- Igual que en v03 (consulta `research.md`). ⚠️ Antes de publicar, abre la página de UPMC y confirma la dosis: 1 cucharada por cuarto de galón, aproximadamente 1 L.

## Derechos de uso
- Gráficos creados con código ✅. Tipografía Inter (licencia SIL OFL) ✅. Voz generada con la cuenta de ElevenLabs del usuario; revisa la licencia comercial de tu plan ✅/⚠️. Sin música ni efectos.

## Pendiente (opcional)
- [ ] Música o efectos con licencia (en CapCut, por debajo de la voz).
- [ ] Planos realistas para S01, S02 y S11 (prompts en `storyboard.md`).
