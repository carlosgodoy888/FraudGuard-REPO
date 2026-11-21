"""Paso 2: pasar los datos a Parquet, con las etiquetas aparte.

Uso: uv run python pasos/02_pasar_a_parquet.py            (ULB y HI-Small)
     uv run python pasos/02_pasar_a_parquet.py --todos    (también LI-Small y HI-Medium)
     uv run python pasos/02_pasar_a_parquet.py --conjunto LI-Medium   (solo ese, sin rehacer los demás)
     uv run python pasos/02_pasar_a_parquet.py --conjunto HI-Medium --comprobar
         (lo rehace aparte y comprueba que sale igual que lo que ya hay, sin tocarlo)

Las transferencias de IBM se numeran semana a semana, para que los Large quepan en el Mac.
"""

import csv
import shutil
import sys
from datetime import timedelta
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


def numerar_por_semanas(con, origen, preparado, etiquetas):
    # Da los mismos id que numerar() y separar(), pero semana a semana: con los Large, ordenar
    # 180 millones de filas de golpe no cabe. Como el orden va primero por fecha, cada semana
    # empieza justo donde acabó la anterior.
    trozos_p = preparado.parent / f".trozos_{preparado.stem}"
    trozos_e = etiquetas.parent / f".trozos_{etiquetas.stem}"
    trozos_p.mkdir(parents=True, exist_ok=True)
    trozos_e.mkdir(parents=True, exist_ok=True)

    # Primero se lee el CSV una vez, con su número de fila. Lleva la etiqueta, así que va con las etiquetas
    crudo = trozos_e / "crudo.parquet"
    guardar(con, f"SELECT row_number() OVER () AS fila, * FROM {origen}", crudo)
    columnas = [c for c, *_ in con.execute(f"DESCRIBE SELECT * FROM '{crudo}'").fetchall()
                if c not in ("fila", "es_blanqueo")]
    huella = "md5(concat_ws('|', " + ", ".join(f'"{c}"' for c in columnas) + "))"
    semanas = con.execute(f"""
        SELECT date_trunc('week', fecha_hora), count(*) FROM '{crudo}' GROUP BY 1 ORDER BY 1""").fetchall()
    assert None not in [semana for semana, _ in semanas], "hay transferencias sin fecha"

    hechas = 0
    for i, (semana, filas) in enumerate(semanas):
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE trozo AS
            SELECT {hechas} + row_number() OVER (ORDER BY fecha_hora, {huella}, fila) AS id, * EXCLUDE (fila)
            FROM '{crudo}'
            WHERE fecha_hora >= TIMESTAMP '{semana}' AND fecha_hora < TIMESTAMP '{semana + timedelta(days=7)}'
        """)
        assert con.execute("SELECT count(*) FROM trozo").fetchone()[0] == filas, f"la semana {semana} no cuadra"
        guardar(con, "SELECT * EXCLUDE (es_blanqueo) FROM trozo ORDER BY id", trozos_p / f"{i:03}.parquet")
        guardar(con, "SELECT id, es_blanqueo FROM trozo ORDER BY id", trozos_e / f"{i:03}.parquet")
        hechas += filas
    con.execute("DROP TABLE trozo")
    crudo.unlink()

    # Se juntan las semanas en su orden y se comprueba que no se ha movido nada
    for trozos, destino in ((trozos_p, preparado), (trozos_e, etiquetas)):
        partes = [str(trozos / f"{i:03}.parquet") for i in range(len(semanas))]
        guardar(con, f"SELECT * FROM read_parquet({partes})", destino)
        en_orden(con, destino, hechas)
        shutil.rmtree(trozos)
    return hechas


def en_orden(con, fichero, filas):
    # La fila n del fichero tiene que llevar el id n: sin huecos, sin repetidos y en orden
    total, desfases, primero = con.execute(f"""
        SELECT count(*), count(DISTINCT id - file_row_number), min(id)
        FROM read_parquet('{fichero}', file_row_number = true)""").fetchone()
    assert (total, desfases, primero) == (filas, 1, 1), f"{fichero.name} no ha quedado en orden de id"


def comparar(con, ya_hecho, nuevo):
    # Mismas columnas y mismas filas. Como los id no se repiten, eso es que son iguales fila a fila
    columnas = lambda fichero: con.execute(f"DESCRIBE SELECT * FROM '{fichero}'").fetchall()
    assert columnas(ya_hecho) == columnas(nuevo), f"{nuevo.name}: cambian las columnas"
    distintas = con.execute(f"""
        SELECT count(*) FROM (
            (SELECT * FROM '{ya_hecho}' EXCEPT ALL SELECT * FROM '{nuevo}')
            UNION ALL
            (SELECT * FROM '{nuevo}' EXCEPT ALL SELECT * FROM '{ya_hecho}'))""").fetchone()[0]
    assert distintas == 0, f"{nuevo.name}: {distintas:,} filas no coinciden"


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


def convertir_ibm(con, conjunto, comprobar=False):
    tabla = conjunto.lower().replace("-", "_")  # HI-Small -> hi_small
    carpeta = ORIGINALES / "ibm_aml"
    preparado = PREPARADOS / f"{tabla}.parquet"
    etiquetas = ETIQUETAS / f"{tabla}_etiquetas.parquet"
    if comprobar:
        # Se rehace en una carpeta aparte, para compararlo con lo que ya hay sin tocarlo
        preparado = PREPARADOS / ".comprobar" / preparado.name
        etiquetas = ETIQUETAS / ".comprobar" / etiquetas.name

    filas = numerar_por_semanas(con, f"""read_csv('{carpeta / f"{conjunto}_Trans.csv"}', header = true,
        columns = {como_sql(COLUMNAS_IBM)}, timestampformat = '%Y/%m/%d %H:%M')""", preparado, etiquetas)
    assert filas == filas_registradas(f"{conjunto}_Trans.csv"), f"no cuadran las filas de {conjunto}"

    if comprobar:
        comparar(con, PREPARADOS / preparado.name, preparado)
        comparar(con, ETIQUETAS / etiquetas.name, etiquetas)
        shutil.rmtree(preparado.parent)
        shutil.rmtree(etiquetas.parent)
        print(f"{tabla:10} {filas:>12,} transferencias: semana a semana sale igual que lo que ya había")
        return

    blanqueo = con.execute(f"SELECT sum(es_blanqueo) FROM '{etiquetas}'").fetchone()[0]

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
        convertir_ibm(con, conjunto, comprobar="--comprobar" in sys.argv)
    con.close()


if __name__ == "__main__":
    main()
