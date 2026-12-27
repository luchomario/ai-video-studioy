# QC — harry-potter-serie-vs-pelicula v02

Archivo: `renders/v02/master_v02.mp4` (v01 descartada: el fotograma 0 salía vacío).

| Prueba | Resultado |
|---|---|
| validate_video.py | h264 1080x1920, 30 fps, AAC, 61,00 s. Solo avisa que pasa el tope genérico de 60 s del script (formato ke DATAZO ~60 s, aceptado) |
| Voz desde el fotograma 0 | Sí: primera palabra a 0,07 s; póster y título ya visibles en el fotograma 0 |
| Final tras la última palabra | El audio termina a 61,00 s junto con «¡Ke datazo!»; el video termina a 61,00 s (≤ 0,4 s) |
| Escenas | 28 escenas, 1,5–3,0 s cada una (cierre con logo 1,2 s) |
| blackdetect / freezedetect / silencedetect | sin tramos negros, sin congelados, sin silencios |
| Sonoridad (EBU R128) | −14,1 LUFS integrados, pico verdadero −1,3 dBTP |
| Subtítulos | 73 bloques desde la transcripción palabra por palabra (eleven_scribe_v1, 0 créditos) |
| Revisión visual | hoja de contacto de las 28 escenas; corregidos el sello sobre el crédito (S01) y las etiquetas LIBRO/SERIE encimadas (S13) |
| Imágenes | pósters oficiales enviados por el usuario (crédito en pantalla), sin desenfoque; logo propio; ningún logo dibujado con código |
| Música y efectos | sintetizados en código (make_sound.py), sin licencias de terceros |

Créditos ElevenLabs: 522 (voz). Transcripción: 0. Imágenes/video IA: 0.
Datos hasta el 27-12-2026 (ver research.md): solo 2 de 8 episodios emitidos.
