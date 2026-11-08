"""Paso 4: limpiar los datos y repartirlos por tiempo.

Cada fila queda marcada con su periodo: diseño, ajuste o prueba (y cola, en IBM).
Los cortes y los tipos de cambio se apuntan en registro/.

Uso: uv run python pasos/04_limpiar_y_repartir.py
"""

from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parent.parent
PREPARADOS = RAIZ / "datos" / "preparados"
REGISTRO = RAIZ / "registro"

# HI-Small por días de septiembre de 2022. Del 11 en adelante es la cola de la simulación.
DISENO_HASTA = "2022-09-07"
AJUSTE_HASTA = "2022-09-09"
PRUEBA_HASTA = "2022-09-11"


def limpiar_ulb(con):
    ulb = PREPARADOS / "ulb.parquet"

    # Quitamos las compras repetidas mirando solo los datos, no la etiqueta. Se queda la de menor id.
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


def tipos_de_cambio(con):
    # Cuando se paga en una moneda y se cobra en dólares, lo cobrado entre lo pagado es el cambio.
    # Usamos la mediana y solo los días de diseño.
    con.execute(f"""
        CREATE TABLE cambios AS
        SELECT moneda_pago AS moneda,
               median(importe_recibido / importe_pagado) AS dolares_por_unidad,
               count(*) AS casos
        FROM '{PREPARADOS / "hi_small.parquet"}'
        WHERE moneda_recibida = 'US Dollar' AND fecha_hora < TIMESTAMP '{DISENO_HASTA}'
        GROUP BY moneda_pago
        ORDER BY moneda_pago
    """)
    con.execute(f"COPY cambios TO '{REGISTRO / 'tipos_de_cambio.csv'}' (HEADER)")


def limpiar_hi_small(con):
    # Aquí no se quita nada: las 9 repetidas son microtransferencias en bitcoin que dejamos tal cual
    con.execute(f"""
        COPY (
            SELECT t.*,
                   t.importe_pagado * c.dolares_por_unidad AS importe_usd,
                   CASE WHEN fecha_hora < TIMESTAMP '{DISENO_HASTA}' THEN 'diseño'
                        WHEN fecha_hora < TIMESTAMP '{AJUSTE_HASTA}' THEN 'ajuste'
                        WHEN fecha_hora < TIMESTAMP '{PRUEBA_HASTA}' THEN 'prueba'
                        ELSE 'cola' END AS periodo
            FROM '{PREPARADOS / "hi_small.parquet"}' t
            JOIN cambios c ON c.moneda = t.moneda_pago
            ORDER BY t.id
        ) TO '{PREPARADOS / "hi_small_limpio.parquet"}' (FORMAT parquet)
    """)


def apuntar_particiones(con):
    con.execute(f"""
        COPY (
            SELECT 'ulb' AS conjunto, periodo, CAST(min(Time) AS VARCHAR) AS desde,
                   CAST(max(Time) AS VARCHAR) AS hasta, count(*) AS filas
            FROM '{PREPARADOS / "ulb_limpio.parquet"}' GROUP BY periodo
            UNION ALL
            SELECT 'hi_small', periodo, CAST(min(fecha_hora) AS VARCHAR),
                   CAST(max(fecha_hora) AS VARCHAR), count(*)
            FROM '{PREPARADOS / "hi_small_limpio.parquet"}' GROUP BY periodo
            ORDER BY conjunto, desde
        ) TO '{REGISTRO / 'particiones.csv'}' (HEADER)
    """)
    for conjunto, periodo, desde, hasta, filas in con.execute(
            f"SELECT * FROM read_csv('{REGISTRO / 'particiones.csv'}')").fetchall():
        print(f"{conjunto:9} {periodo:7} {filas:>10,} filas   de {desde} a {hasta}")


def main():
    con = duckdb.connect()
    con.execute(f"SET temp_directory = '{PREPARADOS / '.temporal'}'")  # por si falta memoria
    limpiar_ulb(con)
    tipos_de_cambio(con)
    limpiar_hi_small(con)
    apuntar_particiones(con)
    con.close()


if __name__ == "__main__":
    main()
