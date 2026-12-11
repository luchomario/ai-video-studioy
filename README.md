# AI Video Studio

Estudio de producción asistida para crear **vídeos cortos educativos** (TikTok, Instagram Reels y YouTube Shorts) con **Claude Code**, **Python**, **FFmpeg**, **ElevenLabs** y, opcionalmente, **CapCut**.

El núcleo del proyecto es la Skill `ai-video-studio`. Le da a Claude un flujo de trabajo completo: investigación con fuentes, guion, storyboard, prompts visuales, narración, montaje y control de calidad.

## Estructura

```text
.
├── .claude/
│   └── skills/
│       └── ai-video-studio/
│           ├── SKILL.md                  # Instrucciones de la Skill (las carga Claude Code)
│           ├── INSTALL.txt               # Notas de instalación originales (Windows)
│           ├── references/
│           │   ├── ai-generation.md      # Imágenes y vídeos con IA: modelos, costos y flujo
│           │   ├── elevenlabs.md         # Reglas para usar la API de ElevenLabs
│           │   ├── project-schema.md     # Esquema de scenes.json y plantillas
│           │   └── visual-direction.md   # Guía de dirección visual
│           ├── scripts/
│           │   ├── ai_assets.py          # Guarda, pasa a vertical y registra tomas de IA o stock
│           │   ├── create_project.py     # Crea el esqueleto de un vídeo nuevo
│           │   ├── generate_voice_elevenlabs.py  # Genera la narración con ElevenLabs
│           │   └── validate_video.py     # Control técnico del MP4 con ffprobe
│           └── templates/
│               ├── publicacion-template.md   # Descripciones TikTok/Instagram para copiar y pegar
│               └── scene-prompt-template.md
├── projects/                             # Se crea al generar el primer vídeo
│   └── <slug>/ brief.md, research.md, script.md, storyboard.md, scenes.json,
│               assets/, voiceover/, subtitles/, renders/, reports/,
│               publicacion.md
└── README.md
```

## Requisitos

| Herramienta | Uso | Obligatorio |
|---|---|---|
| [Claude Code](https://code.claude.com) | Ejecuta la Skill | Sí |
| Python 3.8+ | Scripts de proyecto, voz y validación (solo biblioteca estándar) | Sí |
| FFmpeg + ffprobe en el `PATH` | Montaje, codificación y validación | Sí, para montar y validar |
| Cuenta y API key de ElevenLabs | Narración por voz | Solo para generar voz |
| CapCut | Retoques manuales finales | No |

## Instalación

1. Clona el repositorio:
   ```bash
   git clone https://github.com/luchomario/ai-video-studioy.git
   cd ai-video-studioy
   ```
2. Abre Claude Code **desde la raíz del repositorio**. Si ya estaba abierto, reinicia la sesión. Claude Code detecta automáticamente las Skills que hay en `.claude/skills/`.
3. (Opcional) Configura ElevenLabs con variables de entorno. **Nunca guardes la clave en el repositorio.**

   macOS / Linux:
   ```bash
   export ELEVENLABS_API_KEY="tu_clave"
   export ELEVENLABS_VOICE_ID="id_de_la_voz"
   # opcional: export ELEVENLABS_MODEL_ID="eleven_multilingual_v2"
   ```
   Windows (PowerShell):
   ```powershell
   $env:ELEVENLABS_API_KEY = "tu_clave"
   $env:ELEVENLABS_VOICE_ID = "id_de_la_voz"
   ```

## Uso con Claude Code

Invoca la Skill escribiendo `/ai-video-studio`, o pídeselo en lenguaje natural; Claude la carga sola cuando la petición encaja con su descripción.

| Petición | Qué hace |
|---|---|
| `Crea un vídeo sobre [tema]` | Producción completa |
| `Investiga [tema]` | Investigación y registro de afirmaciones con fuentes |
| `Haz el guion de [tema]` | Solo el guion |
| `Crea el storyboard de [tema]` | Plan de escenas y prompts visuales |
| `Genera la voz` | Narración con ElevenLabs del guion aprobado |
| `Monta el vídeo` | Montaje con los recursos y el audio disponibles |
| `Revisa este vídeo` | Revisión técnica y editorial |
| `Adapta este vídeo a Shorts/Reels/TikTok` | Versiones por plataforma |

Ajustes por defecto de la Skill: español latinoamericano, narrador masculino, de 30 a 45 segundos, vertical 9:16 a 1080x1920 y 30 fps, en MP4 H.264/AAC.

La Skill **no publica nada automáticamente** y pide permiso antes de hacer llamadas de pago a APIs, subir, borrar o sobrescribir archivos.

> FFmpeg monta y codifica, pero no genera imágenes ni vídeo realista. ElevenLabs solo genera audio. Los planos cinematográficos los aportas tú o se generan con una herramienta externa. La Skill escribe los prompts y marca esos planos como `needs_asset`.

## Uso manual de los scripts

Ejecuta los comandos desde la raíz del repositorio. En Windows, usa `python` y barras invertidas.

```bash
# 1. Crear un proyecto nuevo (en projects/prueba-de-video/)
python3 .claude/skills/ai-video-studio/scripts/create_project.py "Prueba de video"

# 2. Generar la narración (requiere las variables de ElevenLabs y consume créditos)
python3 .claude/skills/ai-video-studio/scripts/generate_voice_elevenlabs.py \
  projects/prueba-de-video/voiceover/narracion.txt \
  projects/prueba-de-video/voiceover/narracion.mp3

# 3. Validar un render (1080x1920, H.264, 30 fps, AAC, entre 20 y 60 s)
python3 .claude/skills/ai-video-studio/scripts/validate_video.py \
  projects/prueba-de-video/renders/v01.mp4
```

`validate_video.py` comprueba resolución 1080x1920, H.264, 30 fps, audio AAC y duración. Admite `--min-seconds`, `--max-seconds` y `--fps` (por ejemplo `--fps 29.97`) para ajustar los límites.

## Tomas realistas con IA

Con el conector de ElevenLabs activo, la Skill puede generar imágenes fotorrealistas y clips cortos (Seedream, Gemini, Kling, Veo, LTX). Gastan créditos, así que siempre muestra primero un presupuesto y espera tu aprobación. La guía completa, con costos medidos y reglas de prompts, está en `.claude/skills/ai-video-studio/references/ai-generation.md`.

Pídele a Claude, por ejemplo: "Presupuesto de IA para el vídeo de la bici" o "Genera las tomas con IA".

Cada toma generada o de stock se registra así:

```bash
python3 .claude/skills/ai-video-studio/scripts/ai_assets.py add --project projects/mi-video \
  --scene S01 --kind video --url "URL_DEL_RESULTADO" --model kling-2.5-turbo --credits 2121 --prompt "..."
python3 .claude/skills/ai-video-studio/scripts/ai_assets.py budget --project projects/mi-video
```

## Prueba rápida sin ElevenLabs

```bash
ffmpeg -f lavfi -i color=c=navy:s=1080x1920:r=30:d=32 -f lavfi -i sine=f=440:d=32 \
  -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest prueba.mp4
python3 .claude/skills/ai-video-studio/scripts/validate_video.py prueba.mp4
# → QC: TECHNICAL CHECKS PASSED
```

## Notas

- `create_project.py` convierte el título en un nombre de carpeta sin tildes: "Cómo vuelan los aviones" → `projects/como-vuelan-los-aviones/`.
