"""Comparar lo que marca una regla con el azar: los señuelos.

Cada transferencia marcada se compara con las parecidas: mismo día, mismo tipo
(autotransferencia o no) y una cuenta que envía igual de activa. No se sortea nada: en cada
grupo, el blanqueo que saldría al azar sigue una hipergeométrica y se calcula exacto.

Aquí nunca se leen etiquetas: llegan como listas de id desde los pasos.
"""

import numpy as np
import pandas as pd
from scipy.stats import hypergeom

# Actividad: cuántas transferencias envía la cuenta en el periodo medido.
# Deciles de cuentas, con los empates juntos y el 1 % más activo aparte.
DECILES = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
MUY_ACTIVAS = 0.99

AGRUPACIONES = {
    "completa": ["dia", "actividad", "auto"],
    "dia": ["dia"],  # señuelos más simples, para ver si el resultado aguanta
    "ninguna": [],   # sin señuelos
}


def agrupar(con, transferencias):
    """Crea la tabla grupos con el grupo de cada transferencia y devuelve los cortes de actividad."""
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE filas AS
        SELECT id, CAST(fecha_hora AS DATE) AS dia, formato_pago = 'ACH' AS ach,
               banco_origen || '/' || cuenta_origen AS origen,
               banco_destino || '/' || cuenta_destino AS destino
        FROM {transferencias}
    """)
    con.execute("CREATE OR REPLACE TEMP TABLE envios AS SELECT origen, count(*) AS envios FROM filas GROUP BY origen")
    cortes, tope = con.execute(
        f"SELECT quantile_disc(envios, {DECILES}), quantile_disc(envios, {MUY_ACTIVAS}) FROM envios").fetchall()[0]
    cortes, tope = sorted(set(cortes or [])), tope or 0

    # Cada cuenta va al primer decil que la cubre; las que pasan del percentil 99, al último grupo
    casos = " ".join(f"WHEN envios <= {c} THEN {i}" for i, c in enumerate(cortes, 1))
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE grupos AS
        SELECT f.*, origen = destino AS auto, envios,
               CASE WHEN envios > {tope} THEN {len(cortes) + 2} {casos} ELSE {len(cortes) + 1} END AS actividad
        FROM filas f JOIN envios USING (origen)
    """)
    con.execute("DROP TABLE filas")
    con.execute("DROP TABLE envios")
    return cortes, tope


def comparar(con, marcadas, blanqueo, agrupacion="completa", solo_ach=False, quitar=()):
    """Lift y p de lo que marca una regla frente a sus señuelos.

    marcadas, blanqueo y quitar son listas de id. Las marcadas repetidas cuentan una vez y las de
    fuera del periodo no cuentan. solo_ach mide solo dentro de ACH (H5) y quitar saca esas
    transferencias del cálculo (H6, el blanqueo con patrón).
    """
    lista(con, "marcadas", marcadas)
    lista(con, "blanqueo", blanqueo)
    lista(con, "quitar", quitar)
    filtro = "g.id NOT IN (SELECT id FROM quitar)" + (" AND g.ach" if solo_ach else "")
    claves = AGRUPACIONES[agrupacion]
    extra = "".join(f"g.{c}, " for c in claves if c != "dia")

    tabla = con.execute(f"""
        SELECT g.dia, {extra}count(*) AS n, count(b.id) AS positivas, count(m.id) AS marcadas,
               count(m.id) FILTER (WHERE b.id IS NOT NULL) AS aciertos
        FROM grupos g
        LEFT JOIN marcadas m ON g.id = m.id
        LEFT JOIN blanqueo b ON g.id = b.id
        WHERE {filtro}
        GROUP BY ALL
    """).df()
    cuentas = con.execute(f"""
        SELECT count(DISTINCT cuenta) FROM (
            SELECT unnest([g.origen, g.destino]) AS cuenta
            FROM grupos g JOIN marcadas m ON g.id = m.id
            WHERE {filtro})
    """).fetchall()[0][0]

    total = medir(tabla, claves)
    return {
        **total,
        "por_acierto": total["marcadas"] / total["aciertos"] if total["aciertos"] else float("nan"),
        "cuentas": cuentas,
        "por_dia": [{"dia": str(pd.Timestamp(dia).date()), **medir(del_dia, claves)}
                    for dia, del_dia in tabla.groupby("dia")],
    }


def p_exacta(grupos, aciertos):
    """Probabilidad de tener al menos tantos aciertos por pura suerte.

    grupos: (transferencias, de ellas blanqueo, de ellas marcadas) de cada grupo.
    """
    if aciertos <= 0:
        return 1.0
    desde, prob = 0, np.array([1.0])
    for n, positivas, marcadas in grupos:
        n, positivas, marcadas = int(n), int(positivas), int(marcadas)
        if positivas == 0 or marcadas == 0:
            continue
        minimo = max(0, marcadas - (n - positivas))
        valores = np.arange(minimo, min(marcadas, positivas) + 1)
        prob = np.convolve(prob, hypergeom.pmf(valores, n, positivas, marcadas))
        # Se quitan las colas despreciables para que no crezca sin control
        vivos = np.flatnonzero(prob > 1e-300)
        prob, desde = prob[vivos[0]:vivos[-1] + 1], desde + minimo + vivos[0]
    i = aciertos - desde
    return 1.0 if i <= 0 else float(min(1.0, prob[i:].sum()))


def holm(ps):
    """Corrige las p por Holm, en el mismo orden en que llegan.

    La más pequeña se multiplica por el número de pruebas, la siguiente por uno menos, y
    ninguna puede quedar por debajo de la anterior.
    """
    ps = np.asarray(ps, dtype=float)
    orden = np.argsort(ps, kind="stable")
    corregidas = np.empty(len(ps))
    corregidas[orden] = np.maximum.accumulate(np.minimum(1, ps[orden] * (len(ps) - np.arange(len(ps)))))
    return corregidas


def lista(con, nombre, ids):
    con.register("ids", pd.DataFrame({"id": np.asarray(list(ids), dtype="int64")}))
    con.execute(f"CREATE OR REPLACE TEMP TABLE {nombre} AS SELECT DISTINCT id FROM ids")
    con.unregister("ids")


def medir(tabla, claves):
    columnas = ["n", "positivas", "marcadas", "aciertos"]
    grupos = tabla.groupby(claves)[columnas].sum() if claves else tabla[columnas].sum().to_frame().T
    grupos = grupos[grupos["n"] > 0]
    esperados = float((grupos["marcadas"] * grupos["positivas"] / grupos["n"]).sum())
    aciertos = int(grupos["aciertos"].sum())
    return {
        "marcadas": int(grupos["marcadas"].sum()),
        "aciertos": aciertos,
        "esperados": esperados,
        "lift": aciertos / esperados if esperados else float("nan"),
        "p": p_exacta(grupos[["n", "positivas", "marcadas"]].itertuples(index=False), aciertos),
    }
