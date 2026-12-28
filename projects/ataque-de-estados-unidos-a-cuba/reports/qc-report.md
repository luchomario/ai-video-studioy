# QC — ataque-de-estados-unidos-a-cuba v01

Archivo: `renders/v01/master_v01.mp4`

| Prueba | Resultado |
|---|---|
| validate_video.py | h264 1080x1920, 30 fps, AAC, 68,37 s. Avisa que pasa el tope genérico de 60 s (la voz seria es más pausada) |
| Voz desde el fotograma 0 | Sí (primera palabra a 0,16 s; mapa visible en el fotograma 0) |
| Final tras la última palabra | última palabra termina a 68,40 s según la transcripción; el audio y el video terminan a 68,36 s |
| Escenas | 33 escenas, 1,45–3,0 s |
| blackdetect / freezedetect / silencedetect | sin tramos negros, sin congelados, sin silencios |
| Sonoridad (EBU R128) | −14,1 LUFS, pico verdadero −1,3 dBTP |
| Subtítulos | bloques desde la transcripción palabra por palabra (eleven_scribe_v1, 0 créditos) |
| Imágenes | todo por código; mapa Natural Earth (dominio público); sin fotos ni logos |
| Cierre | sin «¡Ke datazo!» ni logo (pedido del usuario); placa de fuentes con fecha |

Créditos ElevenLabs: 554 (voz). Transcripción: 0.
Noticia en desarrollo: datos al 28-12-2026.
