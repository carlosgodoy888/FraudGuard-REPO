"""Paso 4: limpiar los datos y repartirlos por tiempo.

Cada fila queda marcada con su periodo. En la ULB: diseño, ajuste o prueba.
En IBM: calentamiento, diseño, ajuste, prueba y cola en HI-Small, y calentamiento, réplica y cola
en los demás. Los cortes y los tipos de cambio se apuntan en registro/.

Uso: uv run python pasos/04_limpiar_y_repartir.py
     uv run python pasos/04_limpiar_y_repartir.py --conjunto li_medium   (solo ese, sin rehacer los demás)
     uv run python pasos/04_limpiar_y_repartir.py --conjunto hi_medium --comprobar
         (lo rehace aparte y comprueba que sale igual que lo que ya hay, sin tocar nada)
"""

import shutil
import sys
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parent.parent
PREPARADOS = RAIZ / "datos" / "preparados"
REGISTRO = RAIZ / "registro"

# Cortes por días de 2022: cada periodo llega hasta el día indicado, sin incluirlo. Los Large
# empiezan el 1 de agosto y llevan cuatro semanas de historia. Lo que queda después es la cola
# de la simulación, con muy pocas transferencias sueltas.
CORTES = {
    "hi_small": [("calentamiento", "2022-09-05"), ("diseño", "2022-09-07"),
                 ("ajuste", "2022-09-09"), ("prueba", "2022-09-11")],
    "li_small": [("calentamiento", "2022-09-05"), ("réplica", "2022-09-11")],
    "hi_medium": [("calentamiento", "2022-09-05"), ("réplica", "2022-09-17")],
    "li_medium": [("calentamiento", "2022-09-05"), ("réplica", "2022-09-17")],
    "hi_large": [("calentamiento", "2022-08-29"), ("réplica", "2022-11-06")],
    "li_large": [("calentamiento", "2022-08-29"), ("réplica", "2022-11-06")],
}

# El tipo de cambio sale de los seis primeros días de cada conjunto, sin mirar etiquetas.
# Todos empiezan el 1 de septiembre menos los Large, que empiezan el 1 de agosto.
CAMBIO_HASTA = {"hi_large": "2022-08-07", "li_large": "2022-08-07"}


def limpiar_ulb(con):
    ulb = PREPARADOS / "ulb.parquet"

    # Las compras repetidas se quitan mirando solo los datos, no la etiqueta; se queda la de menor id.
    con.execute(f"CREATE TABLE ulb AS SELECT min(id) AS id, * EXCLUDE (id) FROM '{ulb}' GROUP BY ALL")

    # 60 % para diseño, 20 % para ajuste y 20 % para prueba, siempre por orden de tiempo
    corte_ajuste, corte_prueba = con.execute(
        "SELECT quantile_disc(Time, 0.6), quantile_disc(Time, 0.8) FROM ulb").fetchone()
    con.execute(f"""
        COPY (
            SELECT *, CASE WHEN Time < {corte_ajuste} THEN 'diseño'
                           WHEN Time < {corte_prueba} THEN 'ajuste'
                           ELSE 'prueba' END AS periodo
            FROM ulb ORDER BY id
        ) TO '{PREPARADOS / "ulb_limpio.parquet"}' (FORMAT parquet)
    """)
    quitadas = con.execute(f"SELECT count(*) FROM '{ulb}'").fetchone()[0] - con.execute("SELECT count(*) FROM ulb").fetchone()[0]
    print(f"ulb: {quitadas:,} compras repetidas quitadas")


def tipos_de_cambio(con, conjunto):
    # Cuando se paga en una moneda y se cobra en dólares, lo cobrado entre lo pagado es el cambio.
    # Se usa la mediana.
    hasta = CAMBIO_HASTA.get(conjunto, "2022-09-07")
    con.execute(f"""
        INSERT INTO cambios
        SELECT '{conjunto}', moneda_pago, median(importe_recibido / importe_pagado), count(*)
        FROM '{PREPARADOS / f"{conjunto}.parquet"}'
        WHERE moneda_recibida = 'US Dollar' AND fecha_hora < TIMESTAMP '{hasta}'
        GROUP BY moneda_pago
    """)


def limpiar_ibm(con, conjunto, comprobar=False):
    # Aquí no se quita nada: las transferencias repetidas son microtransferencias en bitcoin
    periodos = " ".join(f"WHEN fecha_hora < TIMESTAMP '{hasta}' THEN '{periodo}'" for periodo, hasta in CORTES[conjunto])
    # El cambio va en un CASE y no en un JOIN: así las filas salen en el mismo orden de id que el
    # preparado y no hay que reordenarlas, que con los Large no cabe en memoria
    cambio = " ".join(f"WHEN '{moneda}' THEN CAST('{valor!r}' AS DOUBLE)" for moneda, valor in con.execute(
        "SELECT moneda, dolares_por_unidad FROM cambios WHERE conjunto = ?", [conjunto]).fetchall())
    ya_hecho = limpio = PREPARADOS / f"{conjunto}_limpio.parquet"
    if comprobar:
        limpio = PREPARADOS / ".comprobar" / limpio.name
        limpio.parent.mkdir(exist_ok=True)
    con.execute(f"""
        COPY (
            SELECT *,
                   importe_pagado * CASE moneda_pago {cambio} END AS importe_usd,
                   CASE {periodos} ELSE 'cola' END AS periodo
            FROM '{PREPARADOS / f"{conjunto}.parquet"}'
        ) TO '{limpio}' (FORMAT parquet)
    """)

    # Toda moneda tiene su cambio y la fila n sigue llevando el id n
    sin_cambio, desfases, primero = con.execute(f"""
        SELECT count(*) - count(importe_usd), count(DISTINCT id - file_row_number), min(id)
        FROM read_parquet('{limpio}', file_row_number = true)""").fetchone()
    assert sin_cambio == 0, f"{conjunto}: {sin_cambio:,} transferencias en una moneda sin cambio"
    assert (desfases, primero) == (1, 1), f"{conjunto}: el limpio no ha quedado en orden de id"

    if comprobar:
        columnas = lambda fichero: con.execute(f"DESCRIBE SELECT * FROM '{fichero}'").fetchall()
        distintas = con.execute(f"""
            SELECT count(*) FROM (
                (SELECT * FROM '{ya_hecho}' EXCEPT ALL SELECT * FROM '{limpio}')
                UNION ALL
                (SELECT * FROM '{limpio}' EXCEPT ALL SELECT * FROM '{ya_hecho}'))""").fetchone()[0]
        iguales = columnas(ya_hecho) == columnas(limpio) and distintas == 0
        shutil.rmtree(limpio.parent)
        assert iguales, f"{conjunto}: el limpio no sale igual que el que ya había ({distintas:,} filas distintas)"
        print(f"{conjunto}: el limpio sale igual que el que ya había")


def apuntar_particiones(con, conjuntos):
    partes = [f"""
        SELECT 'ulb' AS conjunto, periodo, CAST(min(Time) AS VARCHAR) AS desde,
               CAST(max(Time) AS VARCHAR) AS hasta, count(*) AS filas
        FROM '{PREPARADOS / "ulb_limpio.parquet"}' GROUP BY periodo"""]
    partes += [f"""
        SELECT '{c}', periodo, CAST(min(fecha_hora) AS VARCHAR), CAST(max(fecha_hora) AS VARCHAR), count(*)
        FROM '{PREPARADOS / f"{c}_limpio.parquet"}' GROUP BY periodo""" for c in conjuntos]
    con.execute(f"COPY ({' UNION ALL '.join(partes)} ORDER BY conjunto, desde) TO '{REGISTRO / 'particiones.csv'}' (HEADER)")
    for conjunto, periodo, desde, hasta, filas in con.execute(
            f"SELECT * FROM read_csv('{REGISTRO / 'particiones.csv'}')").fetchall():
        print(f"{conjunto:9} {periodo:13} {filas:>11,} filas   de {desde} a {hasta}")


def main():
    # Cada conjunto de IBM, solo si ya se ha pasado a Parquet (paso 2)
    conjuntos = [c for c in CORTES if (PREPARADOS / f"{c}.parquet").exists()]
    # Con --conjunto se limpia solo ese y se respetan los tipos de cambio ya apuntados de los demás
    solo = sys.argv[sys.argv.index("--conjunto") + 1] if "--conjunto" in sys.argv else None
    if solo and solo not in conjuntos:
        sys.exit(f"{solo} no tiene cortes o no está pasado a Parquet (paso 2)")
    comprobar = "--comprobar" in sys.argv
    if comprobar and not solo:
        sys.exit("--comprobar va con --conjunto")

    con = duckdb.connect()
    con.execute(f"SET temp_directory = '{PREPARADOS / '.temporal'}'")  # por si falta memoria
    con.execute("CREATE TABLE cambios (conjunto VARCHAR, moneda VARCHAR, dolares_por_unidad DOUBLE, casos BIGINT)")
    if solo:
        con.execute(f"INSERT INTO cambios SELECT * FROM read_csv('{REGISTRO / 'tipos_de_cambio.csv'}') WHERE conjunto <> '{solo}'")
    else:
        limpiar_ulb(con)

    for conjunto in [solo] if solo else conjuntos:
        tipos_de_cambio(con, conjunto)
        limpiar_ibm(con, conjunto, comprobar)
    if comprobar:
        # Solo se compara: no se toca el registro
        con.close()
        return
    con.execute(f"COPY (SELECT * FROM cambios ORDER BY conjunto, moneda) TO '{REGISTRO / 'tipos_de_cambio.csv'}' (HEADER)")

    # Con --conjunto puede haber alguno ya en Parquet pero sin limpiar todavía: ese no se apunta
    apuntar_particiones(con, [c for c in conjuntos if (PREPARADOS / f"{c}_limpio.parquet").exists()])
    con.close()


if __name__ == "__main__":
    main()
