"""Paso 10: comprobar antes de congelar que las reglas aguantan el tamaño de HI-Medium.

Pasa cada regla que se queda por los días de calentamiento, que no están sellados, y apunta cuántas
filas lee, cuántas alertas da, cuánto tarda y cuánta memoria usa como mucho. No pide etiquetas.
Cada regla corre en un proceso aparte, para que la memoria de una no se sume a la de la siguiente.
La réplica de HI-Medium lee unas 3,5 veces más filas que su calentamiento, así que esto se queda corto.

Uso: uv run python pasos/10_comprobar_escala.py
     uv run python pasos/10_comprobar_escala.py --conjunto li_small
"""

import argparse
import json
import resource
import subprocess
import sys
import time
from pathlib import Path

import duckdb
import pandas as pd

from fraudguard.carga import abrir
from fraudguard.reglas import REGLAS, alertas

RAIZ = Path(__file__).resolve().parent.parent
REGISTRO = RAIZ / "registro" / "reglas.csv"
SALIDA = RAIZ / "experimentos" / "escala"


def aceptadas():
    registro = pd.read_csv(REGISTRO)
    return {f["codigo"]: json.loads(f["parametros"]) for _, f in registro[registro["estado"] == "se queda"].iterrows()}


def medir(conjunto, codigo):
    """Corre una regla sobre el calentamiento y devuelve lo que ha costado."""
    inicio = time.perf_counter()
    with duckdb.connect() as con:
        abrir(con, conjunto, "calentamiento")
        filas = con.execute("SELECT count(*) FROM transferencias").fetchall()[0][0]
        limite = con.execute("SELECT current_setting('memory_limit')").fetchall()[0][0]
        n = len(alertas(con, REGLAS[codigo], aceptadas()[codigo]))
    pico = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS da el pico en bytes y Linux en kilobytes
    mb = pico / 2**20 if sys.platform == "darwin" else pico / 2**10
    return {"regla": codigo, "filas": filas, "alertas": n, "segundos": round(time.perf_counter() - inicio, 1),
            "memoria_mb": round(mb), "limite_duckdb": limite}


def main():
    argumentos = argparse.ArgumentParser()
    argumentos.add_argument("--conjunto", default="hi_medium", choices=["li_small", "hi_medium"])
    argumentos.add_argument("--regla", help="solo la usa el propio paso para lanzar cada regla aparte")
    args = argumentos.parse_args()

    if args.regla:
        print(json.dumps(medir(args.conjunto, args.regla)))
        return

    filas = []
    for codigo in aceptadas():
        hecho = subprocess.run([sys.executable, __file__, "--conjunto", args.conjunto, "--regla", codigo],
                               capture_output=True, text=True)
        if hecho.returncode == 0:
            filas.append(json.loads(hecho.stdout.strip().splitlines()[-1]))
        else:
            # Si una regla no cabe, se apunta y se sigue con las demás
            error = (hecho.stderr.strip().splitlines() or [f"código de salida {hecho.returncode}"])[-1]
            filas.append({"regla": codigo, "error": error})
        print({k: v for k, v in filas[-1].items() if k != "limite_duckdb"}, flush=True)

    SALIDA.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(filas).to_csv(SALIDA / f"{args.conjunto}.csv", index=False)
    print(f"Límite de memoria de DuckDB: {filas[0].get('limite_duckdb', '?')}. Resultados en experimentos/escala/{args.conjunto}.csv")


if __name__ == "__main__":
    main()
