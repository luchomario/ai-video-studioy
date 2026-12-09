#!/usr/bin/env python3
"""Create a clean AI Video Studio project skeleton."""
import argparse, json, re, unicodedata
from pathlib import Path

FOLDERS = ["assets/video", "assets/image", "assets/audio", "assets/fonts", "voiceover", "subtitles", "renders", "reports"]

def slugify(value: str) -> str:
    # Quita tildes y diacríticos (á→a, ñ→n, ü→u) en lugar de borrar la letra.
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.lower().strip()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "nuevo-video"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("title", help="Video topic/title")
    parser.add_argument("--root", default="projects", help="Projects root")
    args = parser.parse_args()
    slug = slugify(args.title)
    root = Path(args.root) / slug
    if root.exists() and any(root.iterdir()):
        raise SystemExit(f"Refusing to overwrite non-empty project: {root}")
    for folder in FOLDERS:
        (root / folder).mkdir(parents=True, exist_ok=True)
    (root / "brief.md").write_text(f"# {args.title}\n\n- Audiencia:\n- Objetivo:\n- Duración: 30–45 s\n- Formato: 9:16, 1080x1920, 30 fps\n- Plataformas: TikTok, Reels, Shorts\n", encoding="utf-8")
    (root / "research.md").write_text("# Investigación y registro de afirmaciones\n\n| Afirmación | Fuente | Fecha | Confianza | Nota visual |\n|---|---|---|---|---|\n", encoding="utf-8")
    (root / "script.md").write_text("# Guion\n\n## Narración\n\n## Texto en pantalla\n\n## CTA\n", encoding="utf-8")
    (root / "storyboard.md").write_text("# Storyboard\n\n| Tiempo | Voz | Visual | Cámara | Texto | Sonido | Estado |\n|---|---|---|---|---|---|---|\n", encoding="utf-8")
    manifest = {"project": slug, "format": {"width": 1080, "height": 1920, "fps": 30}, "scenes": []}
    (root / "scenes.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(root.resolve())

if __name__ == "__main__":
    main()
