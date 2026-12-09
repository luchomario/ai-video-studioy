# Project schema and templates

## scenes.json schema (example)
```json
{
  "project": "como-vuelan-los-aviones",
  "format": {"width": 1080, "height": 1920, "fps": 30},
  "scenes": [
    {
      "scene_id": "S01",
      "duration_seconds": 3.5,
      "voiceover": "¿Cómo puede volar algo tan pesado?",
      "visual_purpose": "Presentar la pregunta con una imagen potente",
      "subject": "Avión comercial en vuelo",
      "shot": "plano general, contrapicado suave",
      "camera_motion": "acercamiento lento",
      "look": "realismo cinematográfico",
      "action": "entra desde la izquierda y cruza el encuadre",
      "on_screen_text": "¿CÓMO SE MANTIENE EN EL AIRE?",
      "sound": ["whoosh sutil", "ambiente de aire"],
      "asset_status": "needs_asset",
      "asset_path": "assets/video/S01.mp4",
      "generation_prompt": "Vertical 9:16...",
      "negative_prompt": "unreadable text, watermark, warped wings..."
    }
  ]
}
```

## Script template
```markdown
# [Título]
- Audiencia:
- Objetivo de aprendizaje:
- Duración objetivo:
- Plataforma:

## Narración
[Texto completo]

## Texto en pantalla
- [frase breve]

## CTA
[CTA]

## Fuentes
[URLs y fecha de consulta]
```

## Storyboard template
| Tiempo | Voz | Imagen/acción | Cámara | Texto | Audio | Estado del recurso |
|---|---|---|---|---|---|---|
| 0–3 s | Gancho | Imagen inicial | Movimiento | Título | Impacto suave | needs_asset |

## QC report template
- Duración y resolución:
- FPS / códec / audio:
- Revisión visual:
- Revisión de voz y mezcla:
- Subtítulos:
- Verificación factual:
- Derechos de uso:
- Errores pendientes:
- Estado: APROBADO PARA REVISIÓN / NECESITA CORRECCIONES
```
