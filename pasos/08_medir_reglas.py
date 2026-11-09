"""Paso 8: medir una regla de blanqueo con señuelos.

- En diseño se miden todas sus variantes y se elige una (ver elegir). Se puede repetir; la
  elegida queda en registro/reglas.csv. Las reglas con contexto (R06 y R08) usan la versión que
  eligió su regla base, y R13 lleva la versión elegida de cada una de sus fuentes.
- En ajuste se mide la versión elegida una sola vez. Después se recalcula Holm con todas las
  versiones medidas en ajuste y se decide cuáles se quedan.

Resultados en experimentos/reglas/.

Uso: uv run python pasos/08_medir_reglas.py --regla R00 --periodo diseño
     uv run python pasos/08_medir_reglas.py --regla R00 --periodo ajuste
"""

import argparse
import json
import math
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
        "lift_dia_minimo": peor(r["por_dia"], "lift"),
        "marcadas_dia_minimo": peor(r["por_dia"], "marcadas"),
        "marcadas_por_acierto": round(r["por_acierto"], 1), "cuentas": r["cuentas"],
        "intentos": int(intentos[intentos["id"].isin(ids)]["intento"].nunique()),
    }


def peor(por_dia, campo):
    """El valor más bajo entre los días. Un día sin nada que comparar cuenta como 0."""
    return min((0 if math.isnan(d[campo]) else d[campo] for d in por_dia), default=0)


def leer_registro():
    return pd.read_csv(REGISTRO, dtype={"version": "Int64"})


def variantes_de(regla):
    """Las variantes que se miden en diseño. Una regla con base usa la versión que eligió su base
    y una con fuentes lleva, en cada variante, la última versión elegida de cada fuente."""
    registro = leer_registro()

    def elegida(codigo):
        filas = registro[registro["codigo"] == codigo]
        if filas.empty:
            raise SystemExit(f"Primero hay que medir {codigo} en diseño")
        return json.loads(filas.iloc[-1]["parametros"])

    if regla.base:
        return [elegida(regla.base)]
    if regla.fuentes:
        fuentes = {codigo: elegida(codigo) for codigo in regla.fuentes}
        return [{**variante, "fuentes": fuentes} for variante in regla.variantes]
    return regla.variantes


def resumen(parametros):
    # Para la pantalla, sin los parámetros de las fuentes, que ya quedan en el registro
    return json.dumps({k: v for k, v in parametros.items() if k != "fuentes"}, ensure_ascii=False)


def elegir(tabla):
    """La variante que pasa a ajuste, con su estado y el motivo.

    Solo valen las que marcan al menos 20 transferencias cada día; si ninguna llega, la regla se
    descarta en diseño. De las que valen, la de más lift entre las que superan 1 cada día, igual
    que se pide en ajuste. Si ninguna lo supera, pasa la de más lift y ajuste decide.
    """
    probadas = f"variantes probadas: {len(tabla)}"
    validas = tabla[tabla["marcadas_dia_minimo"] >= MINIMO_POR_DIA]
    estables = validas[validas["lift_dia_minimo"] > 1]
    if validas.empty:
        motivo = f"ninguna variante marca {MINIMO_POR_DIA} transferencias cada día ({probadas})"
        return tabla.loc[tabla["marcadas"].idxmax()], "descartada en diseño", motivo
    if estables.empty:
        motivo = f"ninguna supera lift 1 cada día, pasa la de más lift ({probadas})"
        return validas.loc[validas["lift"].idxmax()], "elegida en diseño", motivo
    motivo = f"la de más lift entre las que superan 1 cada día ({probadas})"
    return estables.loc[estables["lift"].idxmax()], "elegida en diseño", motivo


def disenar(con, regla, blanqueo, intentos):
    filas = []
    for variante in variantes_de(regla):
        parametros = regla.fijar(con, variante) if regla.fijar else variante
        filas.append(medir(con, regla, parametros, blanqueo, intentos))
        f = filas[-1]
        print(f"  {resumen(parametros):50} alertas {f['alertas']:>7}  lift {f['lift']:.2f} ({f['lift_por_dia']})  p {f['p']:.2g}")
    tabla = pd.DataFrame(filas)
    elegida, estado, motivo = elegir(tabla)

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
    print(f"{estado.capitalize()}: {resumen(json.loads(elegida['parametros']))} (versión {version}). {motivo.capitalize()}")
    tabla.insert(1, "version", version)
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
                # Las versiones ya medidas en ajuste se quedan; la que se repite se sustituye
                anteriores = pd.read_csv(fichero)
                repetida = (anteriores["regla"] == regla.codigo) & (anteriores["version"] == tabla["version"].iloc[0])
                tabla = pd.concat([anteriores[~repetida], tabla]).sort_values(["regla", "version"], kind="stable")
            tabla.to_csv(fichero, index=False)
        else:
            medir_ajuste(con, regla, version, blanqueo, intentos)


if __name__ == "__main__":
    main()
