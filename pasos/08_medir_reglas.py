"""Paso 8: medir una regla de blanqueo con señuelos.

- En diseño se miden todas sus variantes y se elige la de más lift entre las que marcan al menos
  20 transferencias cada día. Se puede repetir; la elegida queda en registro/reglas.csv. Las
  reglas con contexto (R06 y R08) usan la versión que eligió su regla base.
- En ajuste se mide la versión elegida una sola vez. Después se recalcula Holm con todas las
  versiones medidas en ajuste y se decide cuáles se quedan.

Resultados en experimentos/reglas/.

Uso: uv run python pasos/08_medir_reglas.py --regla R00 --periodo diseño
     uv run python pasos/08_medir_reglas.py --regla R00 --periodo ajuste
"""

import argparse
import json
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from fraudguard.carga import abrir
from fraudguard.etiquetas import etiquetas, patrones
from fraudguard.evaluacion import azar
from fraudguard.reglas import REGLAS, alertas, marcadas

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "experimentos" / "reglas"
REGISTRO = RAIZ / "registro" / "reglas.csv"
MINIMO_POR_DIA = 20


def medir(con, regla, parametros, blanqueo, intentos):
    tabla = alertas(con, regla, parametros)
    ids = marcadas(tabla)
    r = azar.comparar(con, ids, blanqueo)
    por_dia = tabla.groupby(tabla["momento"].dt.date).size()
    return {
        "regla": regla.codigo, "parametros": json.dumps(parametros, ensure_ascii=False),
        "alertas": len(tabla), "alertas_por_dia": " ".join(str(n) for n in por_dia),
        "marcadas": r["marcadas"], "aciertos": r["aciertos"], "esperados": round(r["esperados"], 1),
        "lift": round(r["lift"], 3), "p": r["p"],
        "lift_por_dia": " ".join(f"{d['lift']:.2f}" for d in r["por_dia"]),
        "lift_dia_minimo": min((d["lift"] for d in r["por_dia"]), default=float("nan")),
        "marcadas_dia_minimo": min((d["marcadas"] for d in r["por_dia"]), default=0),
        "marcadas_por_acierto": round(r["por_acierto"], 1), "cuentas": r["cuentas"],
        "intentos": int(intentos[intentos["id"].isin(ids)]["intento"].nunique()),
    }


def leer_registro():
    return pd.read_csv(REGISTRO, dtype={"version": "Int64"})


def variantes_de(regla):
    """Las variantes que se miden en diseño. Una regla con base usa la versión que eligió su base."""
    if not regla.base:
        return regla.variantes
    registro = leer_registro()
    base = registro[registro["codigo"] == regla.base]
    if base.empty:
        raise SystemExit(f"Primero hay que medir {regla.base} en diseño")
    return [json.loads(base.iloc[-1]["parametros"])]


def disenar(con, regla, blanqueo, intentos):
    filas = []
    for variante in variantes_de(regla):
        parametros = regla.fijar(con, variante) if regla.fijar else variante
        filas.append(medir(con, regla, parametros, blanqueo, intentos))
        f = filas[-1]
        print(f"  {f['parametros']:50} alertas {f['alertas']:>7}  lift {f['lift']:.2f} ({f['lift_por_dia']})  p {f['p']:.2g}")
    tabla = pd.DataFrame(filas)

    validas = tabla[tabla["marcadas_dia_minimo"] >= MINIMO_POR_DIA]
    if validas.empty:
        # No hay bastante para medirla: se apunta como descartada y no pasa a ajuste
        elegida, estado = tabla.loc[tabla["marcadas"].idxmax()], "descartada en diseño"
        motivo = f"ninguna variante marca {MINIMO_POR_DIA} transferencias cada día (variantes probadas: {len(tabla)})"
    else:
        elegida, estado = validas.loc[validas["lift"].idxmax()], "elegida en diseño"
        motivo = f"la de más lift en diseño (variantes probadas: {len(tabla)})"

    # Lo que aún no se ha medido en ajuste se sustituye; lo medido se queda para siempre
    registro = leer_registro()
    sin_medir = registro["estado"].isin(["elegida en diseño", "descartada en diseño"])
    medidas = registro[(registro["codigo"] == regla.codigo) & ~sin_medir]
    registro = registro[(registro["codigo"] != regla.codigo) | ~sin_medir]
    version = int(medidas["version"].max()) + 1 if len(medidas) else 1
    nueva = {
        "codigo": regla.codigo, "version": version, "nombre": regla.nombre,
        "patron_simulador": regla.patron, "indicador_catalogo": regla.indicador,
        "parametros": elegida["parametros"], "memoria_dias": regla.memoria,
        "fecha_alta": date.today().isoformat(), "estado": estado, "motivo": motivo,
    }
    pd.concat([registro, pd.DataFrame([nueva])]).sort_values(["codigo", "version"]).to_csv(REGISTRO, index=False)
    print(f"{estado.capitalize()}: {elegida['parametros']} (versión {version}). {motivo.capitalize()}")
    return tabla.assign(elegida=tabla.index == elegida.name)


def pendiente(regla):
    """La versión elegida en diseño que falta medir en ajuste. Si no hay, se para antes de pedir nada."""
    registro = leer_registro()
    elegidas = registro[(registro["codigo"] == regla.codigo) & (registro["estado"] == "elegida en diseño")]
    if elegidas.empty:
        raise SystemExit(f"{regla.codigo} no tiene ninguna versión elegida en diseño pendiente de medir en ajuste")
    return elegidas.iloc[-1]


def medir_ajuste(con, regla, version, blanqueo, intentos):
    registro = leer_registro()
    fichero = SALIDA / "ajuste.csv"
    anteriores = pd.read_csv(fichero) if fichero.exists() else pd.DataFrame()

    fila = {"regla": regla.codigo, "version": int(version["version"]),
            **medir(con, regla, json.loads(version["parametros"]), blanqueo, intentos)}
    tabla = pd.concat([anteriores, pd.DataFrame([fila])], ignore_index=True)

    # Holm con todas las versiones medidas en ajuste, también las descartadas
    tabla["p_holm"] = azar.holm(tabla["p"])
    tabla["se_queda"] = (tabla["lift"] > 1) & (tabla["p_holm"] < 0.05) & (tabla["lift_dia_minimo"] > 1)
    tabla.to_csv(fichero, index=False)

    estados = {(f["regla"], f["version"]): "se queda" if f["se_queda"] else "descartada" for _, f in tabla.iterrows()}
    registro["estado"] = [estados.get((c, v), e) for c, v, e in zip(registro["codigo"], registro["version"], registro["estado"])]
    registro.to_csv(REGISTRO, index=False)
    print(tabla[["regla", "version", "alertas", "lift", "lift_por_dia", "p_holm", "se_queda"]].to_string(index=False))


def main():
    argumentos = argparse.ArgumentParser()
    argumentos.add_argument("--regla", required=True, choices=sorted(REGLAS))
    argumentos.add_argument("--periodo", required=True, choices=["diseño", "ajuste"])
    args = argumentos.parse_args()
    regla, periodo = REGLAS[args.regla], args.periodo
    motivo = f"medir {regla.codigo} en {periodo}"
    version = pendiente(regla) if periodo == "ajuste" else None

    marcas = etiquetas("hi_small", periodo, motivo=motivo)
    intentos = patrones("hi_small", periodo, motivo=motivo)
    blanqueo = marcas.loc[marcas["es_blanqueo"] == 1, "id"]
    SALIDA.mkdir(parents=True, exist_ok=True)

    with duckdb.connect() as con:
        abrir(con, "hi_small", periodo, regla.memoria)
        azar.agrupar(con, "(SELECT * FROM transferencias WHERE medir)")
        print(f"{regla.codigo} ({regla.nombre}) en {periodo}: {len(blanqueo)} transferencias de blanqueo")
        if periodo == "diseño":
            tabla = disenar(con, regla, blanqueo, intentos)
            fichero = SALIDA / "diseño.csv"
            if fichero.exists():
                anteriores = pd.read_csv(fichero)
                tabla = pd.concat([anteriores[anteriores["regla"] != regla.codigo], tabla])
            tabla.to_csv(fichero, index=False)
        else:
            medir_ajuste(con, regla, version, blanqueo, intentos)


if __name__ == "__main__":
    main()
