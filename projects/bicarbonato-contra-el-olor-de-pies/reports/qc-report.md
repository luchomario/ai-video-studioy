# Informe de QC — review_v02_sin_voz.mp4

**Estado: APROBADO PARA REVISIÓN (borrador sin voz). Todavía no es el máster final.**

## Técnico (`validate_video.py`)
- Duración y resolución: 41,00 s, 1080x1920 ✅
- FPS, códec y audio: 30 fps, H.264, AAC ✅. La pista de audio está en silencio porque la voz aún no está generada.
- Fotogramas negros (`blackdetect`): ninguno ✅
- Imagen congelada más de 1,5 s (`freezedetect`): ninguna ✅. En v02 se añadió movimiento sutil en S07, S08 y S12, que en la primera versión se quedaban quietas.
- Tamaño: unos 2,4 MB.

## Revisión visual
- Gancho: la pregunta y el ingrediente aparecen en los primeros 2,5 s ✅
- Cambio visual significativo cada 2,5–5 s ✅. S11 dura 5 s, pero aparece una tarjeta nueva cada 1,6 s.
- Los colores del código se mantienen en todo el vídeo: ácido = coral, bicarbonato = celeste, sal = verde ✅
- Márgenes seguros: títulos entre y = 340 y 460 px; gráficos principales entre 520 y 1400 px ✅
- La guía de narración (franja inferior, y ≈ 1390–1530) y la etiqueta "BORRADOR · SIN VOZ" **solo están en la copia de revisión**. El máster se renderiza sin ellas.

## Revisión factual
- Mecanismo bacteriano y ácido isovalérico: respaldados por literatura revisada por pares (`research.md`, afirmaciones 1 y 4) ✅
- Neutralización ácido-base y sal poco volátil: química establecida (afirmaciones 5 y 6) ✅
- Dosis del remojo: fuente institucional (UPMC). "Por litro" es un redondeo de 0,95 L ⚠️ Conviene abrir la página y confirmarla antes de publicar.
- Precaución para heridas y diabetes: incluida ✅
- Matiz no dicho en el guion: el bicarbonato reduce el olor pero no elimina las bacterias. Va en la descripción sugerida.

## Pendiente
- [ ] Generar la voz (ElevenLabs; necesita aprobación porque consume créditos).
- [ ] Reajustar los tiempos de las escenas a la duración real de la voz.
- [ ] Revisar los subtítulos con la voz real; ahora están en `subtitles/narracion_provisional.srt`.
- [ ] Opcional: música o efectos con licencia.
- [ ] Opcional: sustituir S01, S02 y S11 por planos realistas (prompts en `storyboard.md`).
- [ ] Renderizar el máster limpio y repetir el QC.

## Derechos de uso
- Gráficos: creados con código en este proyecto ✅
- Tipografía: Inter, licencia SIL Open Font License ✅
- Música y efectos: ninguno.
