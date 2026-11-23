"""Paso 16: el examen del paso 14 cuando una regla se queda sin memoria.

En HI-Large, R14 v1 se quedó sin memoria (12,7 GB de los 12,7 que DuckDB se permite en este Mac)
con 16 hilos y también con 8, 4 y 2: lo que no cabe no es el trabajo en paralelo, sino lo que entra
en cada trozo de 7 días. Este paso lanza el paso 14 tal cual, sin cambiar nada de lo que calcula;
solo cambia cómo se ejecuta: de cuántos días es cada trozo de una regla y cuántos hilos usa DuckDB.
Si una regla se queda sin memoria, se repite por trozos de 1 día, que dan las mismas marcas que por
semanas (lo comprobó el paso 14 --troceo antes de congelar), y después con la mitad de hilos, hasta 2.
Las semanas con las que se resume el resultado no cambian: los trozos más cortos solo afectan a marcar.

Si una regla no cabe ni así, se puede dejar fuera del examen con FRAUDGUARD_FUERA. Las demás se miden igual;
la decisión y su motivo se apuntan antes de pedir las etiquetas ("documentacion/incidencias_examenes.md").

Uso:
    uv run python pasos/16_examinar_con_menos_hilos.py --conjunto hi_large
    FRAUDGUARD_DIAS_POR_REGLA="R14 v1=1" uv run python pasos/16_examinar_con_menos_hilos.py --conjunto hi_large
    FRAUDGUARD_HILOS=8 uv run python pasos/16_examinar_con_menos_hilos.py --conjunto hi_large
    FRAUDGUARD_FUERA="R14 v1" uv run python pasos/16_examinar_con_menos_hilos.py --conjunto hi_large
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


def en_dias(n):
    return f"{n} día" if n == 1 else f"{n} días"


def dias_por_regla():
    """Las reglas que empiezan con trozos más cortos, por ejemplo FRAUDGUARD_DIAS_POR_REGLA="R14 v1=1"."""
    texto = os.environ.get("FRAUDGUARD_DIAS_POR_REGLA", "")
    return {regla.strip(): int(dias) for regla, dias in (par.split("=") for par in texto.split(";") if par.strip())}


def fuera():
    """Las reglas que se dejan fuera del examen, por ejemplo FRAUDGUARD_FUERA="R14 v1"."""
    return {regla.strip() for regla in os.environ.get("FRAUDGUARD_FUERA", "").split(";") if regla.strip()}


def reglas_del_examen(conjunto, pendientes=False):
    """Las del paso 14 menos las que se dejan fuera."""
    quitar = fuera()
    return {nombre: regla for nombre, regla in REGLAS_DEL_PASO14(conjunto, pendientes).items() if nombre not in quitar}


def conectar():
    paso14.TEMPORAL.mkdir(parents=True, exist_ok=True)
    config = {"temp_directory": str(paso14.TEMPORAL)}
    if HILOS:
        config["threads"] = HILOS
    return duckdb.connect(config=config)


def lanzar(orden):
    """Cada regla en su proceso, como en el paso 14, pero a través de este paso. Si se queda sin
    memoria, se repite primero por trozos de 1 día y después con la mitad de hilos."""
    regla = orden[1]
    hilos, dias = HILOS, dias_por_regla().get(regla, paso14.DIAS)
    while True:
        entorno = dict(os.environ)
        entorno["FRAUDGUARD_DIAS"] = str(dias)
        if hilos:
            entorno["FRAUDGUARD_HILOS"] = str(hilos)
        if dias != paso14.DIAS:
            print(f"  {regla}: por trozos de {en_dias(dias)}", flush=True)
        codigo = subprocess.run([sys.executable, __file__, *orden], env=entorno).returncode
        if codigo != SIN_MEMORIA:
            return codigo
        actuales = hilos or os.cpu_count()
        if dias > 1:
            print(f"  {regla}: sin memoria por trozos de {en_dias(dias)}; se repite por trozos de 1 día", flush=True)
            dias = 1
        elif actuales > 2:
            hilos = max(2, actuales // 2)
            print(f"  {regla}: sin memoria con {actuales} hilos; se repite con {hilos}", flush=True)
        else:
            return codigo


REGLAS_DEL_PASO14 = paso14.reglas_del_examen
paso14.conectar = conectar
paso14.lanzar = lanzar
paso14.reglas_del_examen = reglas_del_examen
# Solo el proceso que marca una regla cambia el tamaño de sus trozos
if "--marcar" in sys.argv and os.environ.get("FRAUDGUARD_DIAS"):
    paso14.DIAS = int(os.environ["FRAUDGUARD_DIAS"])


if __name__ == "__main__":
    if fuera() and "--marcar" not in sys.argv:
        print(f"  Fuera del examen: {', '.join(sorted(fuera()))}", flush=True)
    try:
        paso14.main()
    except duckdb.OutOfMemoryException as error:
        print(f"Sin memoria con {HILOS or os.cpu_count()} hilos y trozos de {en_dias(paso14.DIAS)}: "
              f"{str(error).splitlines()[0]}", file=sys.stderr, flush=True)
        sys.exit(SIN_MEMORIA)
