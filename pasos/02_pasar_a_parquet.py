"""Paso 2: pasar los datos a Parquet, con las etiquetas aparte.

Por cada conjunto deja:
  datos/preparados/<conjunto>.parquet            las operaciones, sin la etiqueta
  datos/etiquetas/<conjunto>_etiquetas.parquet   el id de cada operación y su etiqueta
En los de IBM, además:
  datos/preparados/<conjunto>_cuentas.parquet    las cuentas y a qué entidad pertenecen
  datos/etiquetas/<conjunto>_patrones.parquet    los intentos de blanqueo del fichero de patrones

Uso:
  uv run python pasos/02_pasar_a_parquet.py            # la ULB y HI-Small
  uv run python pasos/02_pasar_a_parquet.py --todos    # además LI-Small y HI-Medium
"""

import csv
import sys
from pathlib import Path

import duckdb
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
ORIGINALES = RAIZ / "datos" / "originales"
PREPARADOS = RAIZ / "datos" / "preparados"
ETIQUETAS = RAIZ / "datos" / "etiquetas"
REGISTRO = RAIZ / "registro" / "datos.csv"

# Transferencias de IBM: nombre en español y tipo de cada columna, en el orden del CSV.
# En el original hay dos columnas que se llaman igual («Account»); aquí ya no.
# Bancos y cuentas van como texto porque los códigos llevan ceros delante (010).
COLUMNAS_IBM = {
    "fecha_hora": "TIMESTAMP",
    "banco_origen": "VARCHAR",
    "cuenta_origen": "VARCHAR",
    "banco_destino": "VARCHAR",
    "cuenta_destino": "VARCHAR",
    "importe_recibido": "DOUBLE",
    "moneda_recibida": "VARCHAR",
    "importe_pagado": "DOUBLE",
    "moneda_pago": "VARCHAR",
    "formato_pago": "VARCHAR",
    "es_blanqueo": "TINYINT",
}

COLUMNAS_CUENTAS = {
    "nombre_banco": "VARCHAR",
    "id_banco": "VARCHAR",
    "cuenta": "VARCHAR",
    "id_entidad": "VARCHAR",
    "nombre_entidad": "VARCHAR",
}


def como_sql(columnas):
    """Pasa el diccionario de columnas al formato que entiende DuckDB."""
    return "{" + ", ".join(f"'{nombre}': '{tipo}'" for nombre, tipo in columnas.items()) + "}"


def filas_registradas(fichero):
    """Filas que apuntamos para ese fichero en el paso 1."""
    with open(REGISTRO, encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            if fila["fichero"] == fichero:
                return int(fila["filas"])
    raise ValueError(f"{fichero} no está en el registro")


def guardar(con, consulta, destino):
    con.execute(f"COPY ({consulta}) TO '{destino}' (FORMAT parquet)")


def separar(con, tabla, etiqueta):
    """Guarda la tabla en dos ficheros: las operaciones sin la etiqueta, y la etiqueta sola."""
    guardar(con, f"SELECT * EXCLUDE ({etiqueta}) FROM {tabla} ORDER BY id", PREPARADOS / f"{tabla}.parquet")
    guardar(con, f"SELECT id, {etiqueta} FROM {tabla} ORDER BY id", ETIQUETAS / f"{tabla}_etiquetas.parquet")


def convertir_ulb(con):
    con.execute(f"""
        CREATE OR REPLACE TABLE ulb AS
        SELECT row_number() OVER () AS id, * EXCLUDE (Class), CAST(Class AS TINYINT) AS es_fraude
        FROM read_csv('{ORIGINALES / "ulb" / "creditcard.csv"}', header = true)
    """)
    filas, fraudes = con.execute("SELECT count(*), sum(es_fraude) FROM ulb").fetchone()
    assert filas == filas_registradas("creditcard.csv"), "no cuadran las filas de la ULB"
    separar(con, "ulb", "es_fraude")
    con.execute("DROP TABLE ulb")
    print(f"ulb        {filas:>12,} operaciones, {fraudes:,} de fraude")


def leer_patrones(ruta):
    """Convierte el fichero de patrones en una tabla: una fila por transferencia,
    con el número de intento y su tipología (FAN-OUT, CYCLE...)."""
    filas, intento, tipologia = [], 0, None
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if linea.startswith("BEGIN LAUNDERING ATTEMPT"):
                intento += 1
                tipologia = linea.split(" - ", 1)[1].split(":")[0].strip()
            elif linea and not linea.startswith("END LAUNDERING ATTEMPT"):
                filas.append([intento, tipologia, *linea.split(",")[:10]])
    patrones = pd.DataFrame(filas, columns=["intento", "tipologia", *list(COLUMNAS_IBM)[:10]])
    patrones["fecha_hora"] = pd.to_datetime(patrones["fecha_hora"], format="%Y/%m/%d %H:%M")
    for columna in ("importe_recibido", "importe_pagado"):
        patrones[columna] = patrones[columna].astype(float)
    return patrones


def convertir_ibm(con, conjunto):
    tabla = conjunto.lower().replace("-", "_")  # HI-Small -> hi_small
    carpeta = ORIGINALES / "ibm_aml"

    con.execute(f"""
        CREATE OR REPLACE TABLE {tabla} AS
        SELECT row_number() OVER () AS id, *
        FROM read_csv('{carpeta / f"{conjunto}_Trans.csv"}', header = true,
                      columns = {como_sql(COLUMNAS_IBM)}, timestampformat = '%Y/%m/%d %H:%M')
    """)
    filas, blanqueo = con.execute(f"SELECT count(*), sum(es_blanqueo) FROM {tabla}").fetchone()
    assert filas == filas_registradas(f"{conjunto}_Trans.csv"), f"no cuadran las filas de {conjunto}"
    separar(con, tabla, "es_blanqueo")
    con.execute(f"DROP TABLE {tabla}")

    guardar(con, f"""
        SELECT * FROM read_csv('{carpeta / f"{conjunto}_accounts.csv"}', header = true,
                               columns = {como_sql(COLUMNAS_CUENTAS)})
    """, PREPARADOS / f"{tabla}_cuentas.parquet")

    patrones = leer_patrones(carpeta / f"{conjunto}_Patterns.txt")
    patrones.to_parquet(ETIQUETAS / f"{tabla}_patrones.parquet", index=False)

    print(f"{tabla:10} {filas:>12,} transferencias, {blanqueo:,} de blanqueo; "
          f"{patrones['intento'].nunique()} intentos en el fichero de patrones")


def main():
    conjuntos = ["HI-Small", "LI-Small", "HI-Medium"] if "--todos" in sys.argv else ["HI-Small"]
    PREPARADOS.mkdir(parents=True, exist_ok=True)
    ETIQUETAS.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    con.execute(f"SET temp_directory = '{PREPARADOS / '.temporal'}'")  # por si falta memoria

    convertir_ulb(con)
    for conjunto in conjuntos:
        convertir_ibm(con, conjunto)
    con.close()


if __name__ == "__main__":
    main()
