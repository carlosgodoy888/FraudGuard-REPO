"""Paso 1: registrar los datos originales con su huella.

Uso: uv run python pasos/01_registrar_datos.py
"""

import csv
import hashlib
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ORIGINALES = RAIZ / "datos" / "originales"
SALIDA = RAIZ / "registro" / "datos.csv"

# Los dos conjuntos los sacamos de Kaggle
ORIGEN = {
    "ulb": ("kaggle.com/datasets/mlg-ulb/creditcardfraud", "3"),
    "ibm_aml": ("kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml", "8"),
}


def huella_y_lineas(ruta):
    # Leemos el fichero a trozos de 1 MB, calculando su huella y contando las líneas a la vez
    huella = hashlib.sha256()
    lineas = 0
    ultimo = b""
    with open(ruta, "rb") as f:
        while trozo := f.read(1024 * 1024):
            huella.update(trozo)
            lineas += trozo.count(b"\n")
            ultimo = trozo[-1:]
    if ultimo and ultimo != b"\n":
        lineas += 1
    return huella.hexdigest(), lineas


def main():
    hoy = date.today().isoformat()
    registro = []

    for ruta in sorted(ORIGINALES.rglob("*")):
        if not ruta.is_file() or ruta.name.startswith("."):
            continue
        origen, version = ORIGEN[ruta.parent.name]
        huella, lineas = huella_y_lineas(ruta)
        filas = lineas - 1 if ruta.suffix == ".csv" else lineas  # los CSV tienen cabecera
        registro.append({
            "conjunto": ruta.parent.name,
            "fichero": ruta.name,
            "bytes": ruta.stat().st_size,
            "filas": filas,
            "sha256": huella,
            "origen": origen,
            "version": version,
            "fecha_registro": hoy,
        })
        print(f"{ruta.name:24} {filas:>12,} filas   {huella[:16]}...")

    with open(SALIDA, "w", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, fieldnames=list(registro[0]))
        escritor.writeheader()
        escritor.writerows(registro)
    print(f"\n{len(registro)} ficheros registrados en registro/datos.csv")


if __name__ == "__main__":
    main()
