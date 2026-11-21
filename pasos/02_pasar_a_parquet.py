"""Paso 2: pasar los datos a Parquet, con las etiquetas aparte.

Uso: uv run python pasos/02_pasar_a_parquet.py            (ULB y HI-Small)
     uv run python pasos/02_pasar_a_parquet.py --todos    (también LI-Small y HI-Medium)
     uv run python pasos/02_pasar_a_parquet.py --conjunto LI-Medium   (solo ese, sin rehacer los demás)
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

# Columnas de las transferencias de IBM, en el orden del CSV.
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
    return "{" + ", ".join(f"'{nombre}': '{tipo}'" for nombre, tipo in columnas.items()) + "}"


def filas_registradas(fichero):
    with open(REGISTRO, encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            if fila["fichero"] == fichero:
                return int(fila["filas"])
    raise ValueError(f"{fichero} no está en el registro")


def guardar(con, consulta, destino):
    con.execute(f"COPY ({consulta}) TO '{destino}' (FORMAT parquet)")


def numerar(con, tabla, origen, tiempo, etiqueta):
    # El id va por tiempo y, si empatan, por una huella de la fila.
    # El orden del fichero no vale: en IBM el blanqueo va al principio de cada minuto.
    con.execute(f"CREATE OR REPLACE TEMP VIEW leido AS SELECT row_number() OVER () AS fila, * FROM {origen}")
    columnas = [c for c, *_ in con.execute("DESCRIBE leido").fetchall() if c not in ("fila", etiqueta)]
    huella = "md5(concat_ws('|', " + ", ".join(f'"{c}"' for c in columnas) + "))"
    con.execute(f"""
        CREATE OR REPLACE TABLE {tabla} AS
        SELECT row_number() OVER (ORDER BY "{tiempo}", {huella}, fila) AS id, * EXCLUDE (fila)
        FROM leido
    """)
    con.execute("DROP VIEW leido")


def separar(con, tabla, etiqueta):
    # Las operaciones van a preparados sin la etiqueta; la etiqueta, sola, a etiquetas
    guardar(con, f"SELECT * EXCLUDE ({etiqueta}) FROM {tabla} ORDER BY id", PREPARADOS / f"{tabla}.parquet")
    guardar(con, f"SELECT id, {etiqueta} FROM {tabla} ORDER BY id", ETIQUETAS / f"{tabla}_etiquetas.parquet")


def convertir_ulb(con):
    numerar(con, "ulb", f"""(
        SELECT * EXCLUDE (Class), CAST(Class AS TINYINT) AS es_fraude
        FROM read_csv('{ORIGINALES / "ulb" / "creditcard.csv"}', header = true))""", "Time", "es_fraude")
    filas, fraudes = con.execute("SELECT count(*), sum(es_fraude) FROM ulb").fetchone()
    assert filas == filas_registradas("creditcard.csv"), "no cuadran las filas de la ULB"

    separar(con, "ulb", "es_fraude")
    con.execute("DROP TABLE ulb")
    print(f"ulb        {filas:>12,} operaciones, {fraudes:,} de fraude")


def leer_patrones(ruta):
    # Cada intento de blanqueo va entre "BEGIN LAUNDERING ATTEMPT - TIPO" y "END ..."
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

    numerar(con, tabla, f"""read_csv('{carpeta / f"{conjunto}_Trans.csv"}', header = true,
        columns = {como_sql(COLUMNAS_IBM)}, timestampformat = '%Y/%m/%d %H:%M')""", "fecha_hora", "es_blanqueo")
    filas, blanqueo = con.execute(f"SELECT count(*), sum(es_blanqueo) FROM {tabla}").fetchone()
    assert filas == filas_registradas(f"{conjunto}_Trans.csv"), f"no cuadran las filas de {conjunto}"

    separar(con, tabla, "es_blanqueo")
    con.execute(f"DROP TABLE {tabla}")

    guardar(con, f"""
        SELECT * FROM read_csv('{carpeta / f"{conjunto}_accounts.csv"}', header = true,
                               columns = {como_sql(COLUMNAS_CUENTAS)})
    """, PREPARADOS / f"{tabla}_cuentas.parquet")

    # Los patrones también dicen qué es blanqueo, así que van con las etiquetas
    patrones = leer_patrones(carpeta / f"{conjunto}_Patterns.txt")
    patrones.to_parquet(ETIQUETAS / f"{tabla}_patrones.parquet", index=False)

    print(f"{tabla:10} {filas:>12,} transferencias, {blanqueo:,} de blanqueo; "
          f"{patrones['intento'].nunique()} intentos en el fichero de patrones")


def main():
    if "--conjunto" in sys.argv:
        # Solo ese conjunto de IBM, por ejemplo LI-Medium, sin rehacer los que ya están
        conjuntos = [sys.argv[sys.argv.index("--conjunto") + 1]]
    else:
        conjuntos = ["HI-Small", "LI-Small", "HI-Medium"] if "--todos" in sys.argv else ["HI-Small"]
    PREPARADOS.mkdir(parents=True, exist_ok=True)
    ETIQUETAS.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    con.execute(f"SET temp_directory = '{PREPARADOS / '.temporal'}'")  # por si falta memoria

    if "--conjunto" not in sys.argv:
        convertir_ulb(con)
    for conjunto in conjuntos:
        convertir_ibm(con, conjunto)
    con.close()


if __name__ == "__main__":
    main()
