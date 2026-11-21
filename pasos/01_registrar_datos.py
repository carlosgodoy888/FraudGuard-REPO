"""Paso 1: registrar los datos originales con su huella.

Si el registro ya existe, no lo reescribe: comprueba que los ficheros son los mismos y, si alguno
ha cambiado, falta o sobra, avisa y se para. Con --anadir apunta los ficheros nuevos sin tocar los
que ya estaban, y con --nuevo lo reescribe entero a propósito.

Uso: uv run python pasos/01_registrar_datos.py
     uv run python pasos/01_registrar_datos.py --anadir  (apuntar ficheros nuevos, como LI-Medium)
     uv run python pasos/01_registrar_datos.py --nuevo   (reescribir el registro)
"""

import csv
import hashlib
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ORIGINALES = RAIZ / "datos" / "originales"
SALIDA = RAIZ / "registro" / "datos.csv"

# Los dos conjuntos vienen de Kaggle
ORIGEN = {
    "ulb": ("kaggle.com/datasets/mlg-ulb/creditcardfraud", "3"),
    "ibm_aml": ("kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml", "8"),
}


def huella_y_lineas(ruta):
    # Se lee a trozos de 1 MB, calculando la huella y contando las líneas a la vez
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


def leer():
    """Huella y tamaño de cada fichero original."""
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
        })
        print(f"{ruta.name:24} {filas:>12,} filas   {huella[:16]}...")
    return registro


def diferencias(guardado, actual):
    """Lo que no cuadra entre el registro guardado y los ficheros de ahora."""
    antes = {(f["conjunto"], f["fichero"]): f["sha256"] for f in guardado}
    ahora = {(f["conjunto"], f["fichero"]): f["sha256"] for f in actual}
    avisos = [f"{c}/{f}: falta" for c, f in antes.keys() - ahora.keys()]
    avisos += [f"{c}/{f}: no está en el registro" for c, f in ahora.keys() - antes.keys()]
    avisos += [f"{c}/{f}: la huella ha cambiado" for (c, f) in antes.keys() & ahora.keys() if antes[c, f] != ahora[c, f]]
    return sorted(avisos)


def anadir(guardado, actual):
    """Apunta al final los ficheros nuevos. Los que ya estaban tienen que seguir igual."""
    claves = {(f["conjunto"], f["fichero"]) for f in guardado}
    nuevos = [f for f in actual if (f["conjunto"], f["fichero"]) not in claves]
    avisos = diferencias(guardado, [f for f in actual if f not in nuevos])
    if avisos:
        print("\nLos ficheros ya registrados no son los mismos:\n  " + "\n  ".join(avisos))
        sys.exit("No toco el registro.")
    hoy = date.today().isoformat()
    with open(SALIDA, "a", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, fieldnames=list(guardado[0]))
        escritor.writerows({**fila, "fecha_registro": hoy} for fila in nuevos)
    print(f"\n{len(nuevos)} ficheros nuevos apuntados en registro/datos.csv")


def main(argumentos=None):
    argumentos = sys.argv[1:] if argumentos is None else argumentos
    actual = leer()

    if SALIDA.exists() and "--nuevo" not in argumentos:
        with open(SALIDA, encoding="utf-8") as f:
            guardado = list(csv.DictReader(f))
        if "--anadir" in argumentos:
            anadir(guardado, actual)
            return
        avisos = diferencias(guardado, actual)
        if avisos:
            print("\nLos datos no son los del registro:\n  " + "\n  ".join(avisos))
            sys.exit("No toco el registro. Si el cambio es a propósito, usa --nuevo.")
        print(f"\nLos datos son los mismos que en registro/datos.csv ({len(actual)} ficheros)")
        return

    hoy = date.today().isoformat()
    with open(SALIDA, "w", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, fieldnames=[*actual[0], "fecha_registro"])
        escritor.writeheader()
        escritor.writerows({**fila, "fecha_registro": hoy} for fila in actual)
    print(f"\n{len(actual)} ficheros registrados en registro/datos.csv")


if __name__ == "__main__":
    main()
