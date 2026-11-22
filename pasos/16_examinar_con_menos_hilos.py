"""Paso 16: el examen del paso 14, con menos hilos de DuckDB cuando una regla se queda sin memoria.

En HI-Large, R14 v1 se quedó sin memoria con los 16 hilos que DuckDB usa por defecto en este Mac
(12,7 GB de los 12,7 que se permite). Este paso lanza el paso 14 tal cual, sin cambiar nada de lo
que calcula: solo cuántos hilos usa DuckDB, como si se ejecutara en una máquina con menos núcleos.
Si una regla se queda sin memoria, se repite con la mitad de hilos, hasta 2.

Uso:
    uv run python pasos/16_examinar_con_menos_hilos.py --conjunto hi_large
    FRAUDGUARD_HILOS=8 uv run python pasos/16_examinar_con_menos_hilos.py --conjunto hi_large
"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("paso14", RAIZ / "pasos" / "14_examinar_segunda_ronda.py")
paso14 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paso14)

HILOS = int(os.environ["FRAUDGUARD_HILOS"]) if os.environ.get("FRAUDGUARD_HILOS") else None  # None: los de DuckDB
SIN_MEMORIA = 3  # código de salida de un proceso que se ha quedado sin memoria


def conectar():
    paso14.TEMPORAL.mkdir(parents=True, exist_ok=True)
    config = {"temp_directory": str(paso14.TEMPORAL)}
    if HILOS:
        config["threads"] = HILOS
    return duckdb.connect(config=config)


def lanzar(orden):
    """Cada regla en su proceso, como en el paso 14, pero a través de este paso; si se queda sin
    memoria, se repite con la mitad de hilos."""
    hilos = HILOS
    while True:
        entorno = dict(os.environ)
        if hilos:
            entorno["FRAUDGUARD_HILOS"] = str(hilos)
        codigo = subprocess.run([sys.executable, __file__, *orden], env=entorno).returncode
        actuales = hilos or os.cpu_count()
        if codigo != SIN_MEMORIA or actuales <= 2:
            return codigo
        hilos = max(2, actuales // 2)
        print(f"  {orden[1]}: sin memoria con {actuales} hilos; se repite con {hilos}", flush=True)


paso14.conectar = conectar
paso14.lanzar = lanzar


if __name__ == "__main__":
    try:
        paso14.main()
    except duckdb.OutOfMemoryException as error:
        print(f"Sin memoria con {HILOS or os.cpu_count()} hilos: {str(error).splitlines()[0]}", file=sys.stderr, flush=True)
        sys.exit(SIN_MEMORIA)
