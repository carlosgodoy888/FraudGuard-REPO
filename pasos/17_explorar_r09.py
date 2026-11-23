"""Paso 17 (exploratorio, después de los exámenes): por qué R09 v2 no salta en los Large.

R09 v2 salta cuando una cuenta reparte dinero entre al menos 5 cuentas intermedias y cada una pasa a una
misma cuenta, en menos de 72 h, un importe parecido (un 10 % arriba o abajo) al que recibió. En LI-Medium
dio 6 alertas, todas de blanqueo, y en HI-Large y LI-Large ninguna.

Este paso mira los intentos de reparto y reunión que apunta el simulador en la réplica de cada conjunto y
cuenta qué condición de la regla no cumplen: cuántas intermedias tienen, si el importe se mantiene por el
camino y si el dinero vuelve a juntarse dentro de las 72 h. Pide los patrones por la puerta, que lo apunta
en registro/accesos_etiquetas.csv. No cambia ninguna regla ni ningún resultado de los exámenes: es un
análisis exploratorio, hecho después, y en la memoria va aparte. Tarda unos minutos.

Uso: uv run python pasos/17_explorar_r09.py
"""

import json
from pathlib import Path

import duckdb

import fraudguard.carga as carga
from fraudguard.etiquetas import patrones

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "experimentos" / "segunda" / "exploratorio_r09.json"
CONJUNTOS = ["li_medium", "hi_large", "li_large"]
HORAS, MINIMO, TOLERANCIA = 72, 5, 0.1  # los de R09 v2
MOTIVO = "exploratorio, después de los exámenes: por qué R09 v2 no salta en los Large"


def reparto(con, columna, tabla):
    fila = con.execute(f"""
        SELECT min({columna}), quantile_cont({columna}, 0.1), median({columna}), quantile_cont({columna}, 0.9),
               max({columna}) FROM {tabla}""").fetchall()[0]
    return dict(zip(["minimo", "p10", "mediana", "p90", "maximo"], [None if v is None else round(v, 2) for v in fila]))


def embudo(con, intentos, limpio):
    """Para los intentos de reparto y reunión: cuántos tienen 5 intermedias, cuántos además con un
    importe parecido, cuántos además vuelven en 72 h y cuántos cumplen la regla entera."""
    con.register("intentos", intentos[intentos["tipologia"] == "SCATTER-GATHER"][["id", "intento"]])
    # Cada intermedia con lo que recibió (ida) y lo que pasó después (vuelta)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE pares AS
        WITH m AS (
            SELECT i.intento, l.fecha_hora, l.importe_usd,
                   l.banco_origen || '/' || l.cuenta_origen AS origen,
                   l.banco_destino || '/' || l.cuenta_destino AS destino
            FROM intentos i JOIN '{limpio}' l USING (id)),
        intermedias AS (SELECT intento, destino AS cuenta FROM m INTERSECT SELECT intento, origen FROM m)
        SELECT x.intento, ida.origen AS inicio, vuelta.destino AS final, x.cuenta AS intermedia,
               vuelta.fecha_hora AS momento,
               date_diff('minute', ida.fecha_hora, vuelta.fecha_hora) / 60.0 AS horas,
               vuelta.importe_usd / ida.importe_usd AS proporcion,
               vuelta.importe_usd BETWEEN ida.importe_usd * {1 - TOLERANCIA}
                                      AND ida.importe_usd * {1 + TOLERANCIA} AS importe_ok,
               vuelta.fecha_hora <= ida.fecha_hora + INTERVAL {HORAS} HOUR AS plazo_ok
        FROM intermedias x
        JOIN m ida ON ida.intento = x.intento AND ida.destino = x.cuenta
        JOIN m vuelta ON vuelta.intento = x.intento AND vuelta.origen = x.cuenta
        WHERE vuelta.fecha_hora >= ida.fecha_hora AND vuelta.destino <> ida.origen""")
    # Por intento: las intermedias que cumplen cada condición y, como la regla, el máximo que se junta
    # en una misma ventana de 72 h
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE por_intento AS
        WITH ventana AS (
            SELECT intento, count(DISTINCT intermedia) OVER (PARTITION BY intento, inicio, final ORDER BY momento
                       RANGE BETWEEN INTERVAL {HORAS} HOUR PRECEDING AND CURRENT ROW) AS n
            FROM pares WHERE importe_ok AND plazo_ok)
        SELECT p.intento, count(DISTINCT p.intermedia) AS intermedias,
               count(DISTINCT p.intermedia) FILTER (WHERE p.importe_ok) AS con_importe,
               count(DISTINCT p.intermedia) FILTER (WHERE p.importe_ok AND p.plazo_ok) AS con_las_dos,
               coalesce(any_value(v.n), 0) AS en_72_h
        FROM pares p LEFT JOIN (SELECT intento, max(n) AS n FROM ventana GROUP BY intento) v USING (intento)
        GROUP BY p.intento""")
    total = con.execute("SELECT count(DISTINCT intento) FROM intentos").fetchall()[0][0]
    cuenta = lambda condicion: con.execute(f"SELECT count(*) FROM por_intento WHERE {condicion}").fetchall()[0][0]
    pct = lambda condicion: con.execute(
        f"SELECT round(100 * avg(({condicion})::INT), 1) FROM pares").fetchall()[0][0]
    return {
        "intentos": total,
        "con_alguna_intermedia_completa": cuenta("true"),
        "con_5_intermedias": cuenta(f"intermedias >= {MINIMO}"),
        "y_con_importe_parecido": cuenta(f"con_importe >= {MINIMO}"),
        "y_que_vuelven_en_72_h": cuenta(f"con_las_dos >= {MINIMO}"),
        "y_juntas_en_72_h_cumplen_la_regla": cuenta(f"en_72_h >= {MINIMO}"),
        "cumplirian_con_otro_minimo": {m: cuenta(f"en_72_h >= {m}") for m in (2, 3, 4)},
        "intermedias_por_intento": reparto(con, "intermedias", "por_intento"),
        "horas_entre_recibir_y_pasar": reparto(con, "horas", "pares"),
        "pct_que_pasa_en_72_h": pct("plazo_ok"),
        "proporcion_que_pasa_de_lo_recibido": reparto(con, "proporcion", "pares"),
        "pct_con_importe_parecido": pct("importe_ok"),
    }


def main():
    resultado = {}
    with duckdb.connect() as con:
        for conjunto in CONJUNTOS:
            intentos = patrones(conjunto, "réplica", MOTIVO, abrir_prueba=True)
            resultado[conjunto] = embudo(con, intentos, carga.PREPARADOS / f"{conjunto}_limpio.parquet")
            print(conjunto, json.dumps(resultado[conjunto], ensure_ascii=False), flush=True)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Guardado en {SALIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
