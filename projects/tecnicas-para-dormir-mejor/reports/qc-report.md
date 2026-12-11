# Informe de QC — máster v01

**Estado: APROBADO PARA REVISIÓN. Falta la aprobación final del usuario antes de publicar.**

## Archivos
| Archivo | Uso |
|---|---|
| `renders/v01/master_v01_subtitulado.mp4` | TikTok, Reels y Shorts: subtítulos quemados con la palabra activa resaltada |
| `renders/v01/master_v01_limpio.mp4` | Máster sin subtítulos (para CapCut) |
| `subtitles/narracion.srt` | Subtítulos con los tiempos reales de cada palabra |
| `publicacion.md` | Descripciones para TikTok e Instagram |

## Técnico (las dos versiones)
- 49,22 s, 1080x1920, 30 fps, H.264, AAC a 48 kHz ✅ (`validate_video.py`)
- Fotogramas negros: ninguno. Imagen congelada más de 1,5 s: ninguna. Silencios de más de 1 s: ninguno ✅
- Sonoridad: −15,2 LUFS y pico de −1,2 dBFS, sin saturación ✅
- Tamaño: 37 MB cada uno.
- La duración supera el rango habitual de 30–45 s porque cada técnica responde qué, cómo y por qué.

## Voz y sonido
- Diego León (`JArSt77V5Tbp93A7a5fO`), eleven_v4 con tags de tono, una toma de 464 créditos. Los tiempos por palabra salen de eleven_scribe_v1 (0 créditos).
- Las 148 palabras coinciden con `voiceover/narracion.txt` ✅
- Música: "Relax Beat" (Mixkit 588), desde el segundo 42, comprimida y con fundido. Baja sola cuando habla la voz y se desvanece al final. Hay un "whoosh" suave en cada cambio de escena (`make_sound.py`).
- ⚠️ Pendiente de escucha humana: que la música no distraiga y que el tono suene natural.

## Visual
- Clips reales de Mixkit en 7 escenas: dormitorio, mujer sin poder dormir, ducha, escritura, mujer inquieta, mujer que se levanta y mujer que se duerme. Los gráficos animados explican el "por qué": temperatura, preocupaciones que pasan al papel, respiración y corazón, y el vínculo cama = dormir.
- Cámara con acercamiento o alejamiento lento en cada escena. Cambio visual cada 1,2–7,8 s, con momentos internos en las escenas largas (S03, S06, S09) ✅
- Subtítulos en y ≈ 1400–1480 px; no tapan los títulos ni las etiquetas ✅
- Se corrigió que PIL dibujaba opaco el texto semitransparente: ahora los textos se desvanecen bien.

## Revisión factual
Consulta `research.md`. Cifras usadas: 1–2 h, 5 min, 9 min (un estudio con 57 jóvenes sanos), 4 y 6 s, 20 min. El control de estímulos es parte de la TCC-I, el tratamiento inicial recomendado por ACP y AASM. El vídeo no exagera el papel de la luz azul y recomienda consultar si el insomnio dura semanas.

## Derechos de uso
- Clips: Mixkit Stock Video Free License (3111, 42655, 42914, 51383, 51385, 51399, 51403). Descarté los clips con licencia restringida.
- Música: Mixkit Stock Music Free License (588).
- Los archivos originales no se suben a GitHub (`assets/footage/` está en `.gitignore`); se descargan con `./get_footage.sh`.
- Tipografía Inter (SIL OFL) ✅. Voz de tu cuenta de ElevenLabs; revisa la licencia comercial de tu plan ⚠️.
