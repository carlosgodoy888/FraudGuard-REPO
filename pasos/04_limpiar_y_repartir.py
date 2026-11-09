"""Paso 4: limpiar los datos y repartirlos por tiempo.

Cada fila queda marcada con su periodo. En la ULB: diseño, ajuste o prueba.
En IBM: calentamiento, diseño, ajuste, prueba y cola en HI-Small, y calentamiento,
réplica y cola en LI-Small y HI-Medium. Los cortes y los tipos de cambio se apuntan en registro/.

Uso: uv run python pasos/04_limpiar_y_repartir.py
"""

from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parent.parent
PREPARADOS = RAIZ / "datos" / "preparados"
REGISTRO = RAIZ / "registro"

# Cortes por días de septiembre de 2022: cada periodo llega hasta el día indicado, sin incluirlo.
# Lo que queda después es la cola de la simulación, con muy pocas transferencias sueltas.
CORTES = {
    "hi_small": [("calentamiento", "2022-09-05"), ("diseño", "2022-09-07"),
                 ("ajuste", "2022-09-09"), ("prueba", "2022-09-11")],
    "li_small": [("calentamiento", "2022-09-05"), ("réplica", "2022-09-11")],
    "hi_medium": [("calentamiento", "2022-09-05"), ("réplica", "2022-09-17")],
}

# El tipo de cambio sale de los seis primeros días de cada conjunto, sin mirar etiquetas
CAMBIO_HASTA = "2022-09-07"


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
    con.execute(f"""
        INSERT INTO cambios
        SELECT '{conjunto}', moneda_pago, median(importe_recibido / importe_pagado), count(*)
        FROM '{PREPARADOS / f"{conjunto}.parquet"}'
        WHERE moneda_recibida = 'US Dollar' AND fecha_hora < TIMESTAMP '{CAMBIO_HASTA}'
        GROUP BY moneda_pago
    """)


def limpiar_ibm(con, conjunto):
    # Aquí no se quita nada: las transferencias repetidas son microtransferencias en bitcoin
    periodos = " ".join(f"WHEN fecha_hora < TIMESTAMP '{hasta}' THEN '{periodo}'" for periodo, hasta in CORTES[conjunto])
    con.execute(f"""
        COPY (
            SELECT t.*,
                   t.importe_pagado * c.dolares_por_unidad AS importe_usd,
                   CASE {periodos} ELSE 'cola' END AS periodo
            FROM '{PREPARADOS / f"{conjunto}.parquet"}' t
            JOIN cambios c ON c.conjunto = '{conjunto}' AND c.moneda = t.moneda_pago
            ORDER BY t.id
        ) TO '{PREPARADOS / f"{conjunto}_limpio.parquet"}' (FORMAT parquet)
    """)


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
    # LI-Small y HI-Medium solo si ya se han pasado a Parquet (paso 2 con --todos)
    conjuntos = [c for c in CORTES if (PREPARADOS / f"{c}.parquet").exists()]

    con = duckdb.connect()
    con.execute(f"SET temp_directory = '{PREPARADOS / '.temporal'}'")  # por si falta memoria
    limpiar_ulb(con)

    con.execute("CREATE TABLE cambios (conjunto VARCHAR, moneda VARCHAR, dolares_por_unidad DOUBLE, casos BIGINT)")
    for conjunto in conjuntos:
        tipos_de_cambio(con, conjunto)
        limpiar_ibm(con, conjunto)
    con.execute(f"COPY (SELECT * FROM cambios ORDER BY conjunto, moneda) TO '{REGISTRO / 'tipos_de_cambio.csv'}' (HEADER)")

    apuntar_particiones(con, conjuntos)
    con.close()


if __name__ == "__main__":
    main()
