#!/usr/bin/env python3
"""Comprobación básica del repositorio: sintaxis de Python y Bash, y JSON válido.

No ejecuta los scripts ni revisa los vídeos: para un render, usa validate_video.py.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]


def main():
    lista = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "-z", "*.py", "*.sh", "*.json"],
        cwd=RAIZ, capture_output=True, text=True, check=True,
    ).stdout
    archivos = sorted(RAIZ / nombre for nombre in lista.split("\0") if nombre)
    bash = shutil.which("bash")
    errores, sin_revisar, revisados = [], 0, 0
    for archivo in archivos:
        if not archivo.is_file():
            continue
        try:
            if archivo.suffix == ".py":
                compile(archivo.read_bytes(), str(archivo), "exec")
            elif archivo.suffix == ".json":
                json.loads(archivo.read_text(encoding="utf-8"))
            elif bash:
                r = subprocess.run([bash, "-n", str(archivo)], capture_output=True, text=True)
                if r.returncode:
                    raise ValueError(r.stderr.strip())
            else:
                sin_revisar += 1
                continue
            revisados += 1
        except (SyntaxError, ValueError) as error:
            errores.append(f"{archivo.relative_to(RAIZ)}: {error}")
    print(f"Archivos revisados: {revisados}. Con errores: {len(errores)}. Sin revisar por falta de Bash: {sin_revisar}.")
    for error in errores:
        print(f"- {error}")
    sys.exit(1 if errores else 0)


if __name__ == "__main__":
    main()
