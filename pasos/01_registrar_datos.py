"""Paso 1: registrar los datos originales.

Recorre datos/originales/ y guarda en registro/datos.csv una fila por fichero,
con su nombre, tamaño, filas, huella SHA-256, origen, versión y fecha de registro.

Uso:  uv run python pasos/01_registrar_datos.py
"""

import csv
import hashlib
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ORIGINALES = RAIZ / "datos" / "originales"
SALIDA = RAIZ / "registro" / "datos.csv"
TROZO = 1024 * 1024  # se lee de 1 MB en 1 MB

# De dónde sale cada conjunto: carpeta -> (página de Kaggle, versión)
ORIGEN = {
    "ulb": ("kaggle.com/datasets/mlg-ulb/creditcardfraud", "3"),
    "ibm_aml": ("kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml", "8"),
}


def huella_y_lineas(ruta):
    """Lee el fichero una sola vez: calcula su huella y cuenta sus líneas a la vez."""
    huella = hashlib.sha256()
    lineas = 0
    ultimo = b""
    with open(ruta, "rb") as f:
        while trozo := f.read(TROZO):
            huella.update(trozo)
            lineas += trozo.count(b"\n")
            ultimo = trozo[-1:]
    if ultimo and ultimo != b"\n":  # la última línea no acaba en salto de línea
        lineas += 1
    return huella.hexdigest(), lineas


def main():
    hoy = date.today().isoformat()
    registro = []
    for ruta in sorted(ORIGINALES.rglob("*")):
        if not ruta.is_file() or ruta.name.startswith("."):
            continue
        conjunto = ruta.parent.name
        origen, version = ORIGEN[conjunto]
        huella, lineas = huella_y_lineas(ruta)
        # Los CSV llevan cabecera; los ficheros de patrones, no.
        filas = lineas - 1 if ruta.suffix == ".csv" else lineas
        registro.append({
            "conjunto": conjunto,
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
    print(f"\n{len(registro)} ficheros registrados en {SALIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
