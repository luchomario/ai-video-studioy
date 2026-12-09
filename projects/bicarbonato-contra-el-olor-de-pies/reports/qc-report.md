# Informe de QC — review_v03_sin_voz.mp4

## Cambios respecto a v02
- Presentación del canal "Ke salud hablé" al inicio (S00, 1,8 s).
- Nuevo cierre: "Síguenos para más datos saludables" (S13, 3 s).
- Paleta de colores vivos: fondo índigo → violeta, cian, rojo frambuesa, verde neón y amarillo.

**Estado: APROBADO PARA REVISIÓN (borrador sin voz). Todavía no es el máster final.**

## Técnico (`validate_video.py`)
- Duración y resolución: 43,30 s, 1080x1920 ✅
- FPS, códec y audio: 30 fps, H.264, AAC ✅. La pista de audio está en silencio porque la voz aún no está generada.
- Fotogramas negros (`blackdetect`): ninguno ✅
- Imagen congelada más de 1,5 s (`freezedetect`): ninguna ✅. Hay movimiento sutil en S07, S08, S11, S12 y S13 para evitar planos quietos.

## Revisión visual
- Gancho: el rótulo del canal ocupa 1,8 s y después aparecen la pregunta y el ingrediente (hasta 4,3 s) ✅
- Cambio visual significativo cada 2,5–5 s ✅. S11 dura 5 s, pero aparece una tarjeta nueva cada 1,6 s.
- Los colores del código se mantienen en todo el vídeo: ácido = rojo frambuesa, bicarbonato = cian, sal = verde neón ✅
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
