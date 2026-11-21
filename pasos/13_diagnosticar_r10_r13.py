"""Paso 13: ver, sin etiquetas, por qué R10 y R13 marcaban tanto en HI-Medium.

La réplica de HI-Medium ya se examinó en la primera ronda, así que aquí solo se mira volumen y no
se pide ninguna etiqueta. Se pasan R10 y R13 tal como quedaron congeladas y se cuenta:

- R10: cuántas transferencias trae cada alerta, con cuántas cuentas, y cuántas alertas son de
  cuentas que ya cumplían el mínimo en el plazo anterior, es decir, que siempre mueven mucho.
- R13: de qué reglas vienen sus marcas, cuántas van a un destino nuevo para la cuenta y cuántas
  quedarían si solo partiera de R01, R03 y R08 y solo marcara destinos nuevos.

No cambia nada del pre-registro: sirve para explicar en la memoria por qué daban tanto trabajo.
Tarda unos 20 minutos, casi todo en R13. El resultado queda en experimentos/diagnostico/hi_medium.json.

Uso: uv run python pasos/13_diagnosticar_r10_r13.py
"""

import json
import re
import time
from pathlib import Path

import duckdb
import pandas as pd

from fraudguard.carga import abrir
from fraudguard.reglas import BASE, REGLAS, alertas, marcadas
from fraudguard.reglas.nuevas import NUEVAS

RAIZ = Path(__file__).resolve().parent.parent
REGISTRO = RAIZ / "registro" / "reglas.csv"
TEMPORAL = RAIZ / "datos" / "temporal"
SALIDA = RAIZ / "experimentos" / "diagnostico" / "hi_medium.json"
CONJUNTO = "hi_medium"  # solo este: los conjuntos del examen nuevo siguen precintados
FIABLES = {"R01", "R03", "R08"}


def congeladas():
    # Las de freeze-v1: sin las versiones que añade la segunda ronda
    registro = pd.read_csv(REGISTRO).sort_values(["codigo", "version"])
    primera = [not (c in NUEVAS and v == NUEVAS[c].version) for c, v in zip(registro["codigo"], registro["version"])]
    ultima = registro[primera].groupby("codigo").tail(1)
    return {f["codigo"]: json.loads(f["parametros"]) for _, f in ultima.iterrows() if f["estado"] == "se queda"}


def reparto(serie):
    # Media, mediana, percentil 90 y máximo: así se ve si unas pocas alertas se llevan casi todo
    return {"media": round(float(serie.mean()), 1), "mediana": float(serie.median()),
            "p90": float(serie.quantile(0.9)), "maximo": int(serie.max())}


def pct(parte, total):
    return round(100 * parte / total, 1) if total else None


def r10(con, p):
    tabla = alertas(con, REGLAS["R10"], p)
    con.register("a10", tabla[["disparo", "momento"]])
    h, m = p["horas"], p["minimo"]
    # La cuenta de la alerta es la que envía la transferencia que la dispara. En el plazo anterior,
    # de cuántas cuentas recibió y a cuántas envió
    antes = con.execute(f"""
        WITH t AS ({BASE}),
        movimientos AS (
            SELECT fecha_hora, destino AS cuenta, origen AS otra, false AS sale FROM t
            UNION ALL SELECT fecha_hora, origen, destino, true FROM t),
        a AS (SELECT a.disparo, a.momento, t.origen AS cuenta FROM a10 a JOIN t ON t.id = a.disparo)
        SELECT a.disparo, a.cuenta,
               count(DISTINCT m.otra) FILTER (WHERE NOT m.sale) AS recibia,
               count(DISTINCT m.otra) FILTER (WHERE m.sale) AS enviaba
        FROM a LEFT JOIN movimientos m ON m.cuenta = a.cuenta
             AND m.fecha_hora >= a.momento - INTERVAL {2 * h} HOUR AND m.fecha_hora < a.momento - INTERVAL {h} HOUR
        GROUP BY a.disparo, a.cuenta
    """).df()
    tabla = tabla.merge(antes, on="disparo")
    tabla["marcas"] = tabla["justifican"].apply(len)
    tabla["contrapartes"] = tabla["cuentas"].apply(len) - 1
    tabla["ya_cumplia"] = (tabla["recibia"] >= m) & (tabla["enviaba"] >= m)
    total = len(marcadas(tabla))
    return {
        "parametros": p,
        "alertas": len(tabla),
        "transferencias_marcadas": total,
        "marcadas_por_alerta": round(total / len(tabla), 1),
        "marcas_por_alerta": reparto(tabla["marcas"]),
        "contrapartes_por_alerta": reparto(tabla["contrapartes"]),
        "cuentas_distintas": int(tabla["cuenta"].nunique()),
        "alertas_que_ya_cumplian_antes": int(tabla["ya_cumplia"].sum()),
        "pct_alertas_que_ya_cumplian_antes": pct(tabla["ya_cumplia"].sum(), len(tabla)),
        "pct_marcas_de_esas_alertas": pct(tabla.loc[tabla["ya_cumplia"], "marcas"].sum(), tabla["marcas"].sum()),
    }


def r13(con, p):
    tabla = alertas(con, REGLAS["R13"], p)
    # La frase dice de qué reglas venía la última alerta que señaló la cuenta
    tabla["fuentes"] = tabla["frase"].apply(lambda f: set(re.search(r"alerta de (.+?) sobre ", f).group(1).split(", ")))
    con.register("a13", tabla[["disparo"]])
    nuevos = con.execute(f"""
        WITH t AS ({BASE}),
        primera AS (SELECT origen, destino, min(fecha_hora) AS primera FROM t GROUP BY origen, destino)
        SELECT a.disparo, t.origen, t.fecha_hora = p.primera AS nuevo
        FROM a13 a JOIN t ON t.id = a.disparo JOIN primera p ON p.origen = t.origen AND p.destino = t.destino
    """).df()
    tabla = tabla.merge(nuevos, on="disparo")
    trafico = con.execute("SELECT count(*) FROM transferencias WHERE medir").fetchall()[0][0]
    con_r04 = tabla["fuentes"].apply(lambda f: "R04" in f)
    fiable = tabla["fuentes"].apply(lambda f: bool(f & FIABLES))
    por_fuente = {c: int(tabla["fuentes"].apply(lambda f, c=c: c in f).sum()) for c in sorted(p["fuentes"])}
    quedarian = int((fiable & tabla["nuevo"]).sum())
    return {
        "parametros": {k: v for k, v in p.items() if k != "fuentes"},
        "transferencias_marcadas": len(tabla),
        "trafico_del_periodo": trafico,
        "pct_trafico": pct(len(tabla), trafico),
        "cuentas_senaladas": int(tabla["origen"].nunique()),
        "marcas_por_fuente": por_fuente,
        "pct_con_R04": pct(con_r04.sum(), len(tabla)),
        "pct_solo_R04": pct(tabla["fuentes"].apply(lambda f: f == {"R04"}).sum(), len(tabla)),
        "pct_con_alguna_fiable": pct(fiable.sum(), len(tabla)),
        "pct_a_destino_nuevo": pct(tabla["nuevo"].sum(), len(tabla)),
        "quedarian_con_fiables_y_destino_nuevo": quedarian,
        "pct_trafico_que_quedaria": pct(quedarian, trafico),
    }


def main():
    reglas = congeladas()
    TEMPORAL.mkdir(parents=True, exist_ok=True)
    resultado = {"conjunto": CONJUNTO, "periodo": "réplica", "nota": "solo volumen"}
    for codigo, calcular in (("R10", r10), ("R13", r13)):
        inicio = time.perf_counter()
        with duckdb.connect(config={"temp_directory": str(TEMPORAL)}) as con:
            abrir(con, CONJUNTO, "réplica", REGLAS[codigo].memoria, abrir_prueba=True)
            resultado[codigo] = calcular(con, reglas[codigo])
        resultado[codigo]["segundos"] = round(time.perf_counter() - inicio, 1)
        print(codigo, json.dumps(resultado[codigo], ensure_ascii=False, indent=2), flush=True)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Guardado en experimentos/diagnostico/hi_medium.json")


if __name__ == "__main__":
    main()
