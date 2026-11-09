"""Paso 9: elegir en ajuste la configuración de cada opción de H3.

Las cuatro opciones (a, b, c y d) se miden con las mismas transferencias de HI-Small. Los modelos
se entrenan con diseño y se miden en ajuste. Dentro de cada opción gana la PR-AUC más alta, salvo
que una configuración más sencilla no sea claramente peor, igual que en el modelo de tarjetas.
Las reglas son las que se quedaron en ajuste, cada una con su versión. Todo queda en
experimentos/blanqueo/ y se congela con freeze-v1; la comparación de verdad es en la prueba final.

Uso: uv run python pasos/09_elegir_modelo_blanqueo.py
"""

import json
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd

from fraudguard import blanqueo
from fraudguard.carga import abrir
from fraudguard.etiquetas import etiquetas
from fraudguard.evaluacion import diferencia, pr_auc, roc_auc

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "experimentos" / "blanqueo"
REGISTRO = RAIZ / "registro" / "reglas.csv"
MOTIVO = "elegir las opciones de H3"

REGLA = ("Dentro de cada opción gana la PR-AUC más alta en ajuste. Pero si una configuración más sencilla "
         "no es claramente peor (el intervalo del 95 % de la diferencia, con 1.000 remuestreos, incluye el cero), "
         "gana la sencilla.")


def aceptadas():
    """Las reglas que se quedaron en ajuste: {código: parámetros}, y su versión."""
    registro = pd.read_csv(REGISTRO)
    quedan = registro[registro["estado"] == "se queda"]
    return ({f["codigo"]: json.loads(f["parametros"]) for _, f in quedan.iterrows()},
            {f["codigo"]: int(f["version"]) for _, f in quedan.iterrows()})


def leer(periodo, reglas):
    """Las variables y las marcas de cada regla en el periodo, y después su etiqueta."""
    with duckdb.connect() as con:
        abrir(con, "hi_small", periodo, blanqueo.HORAS // 24)
        tabla = blanqueo.variables(con)
    for codigo, ids in blanqueo.marcar("hi_small", periodo, reglas).items():
        tabla[codigo] = tabla["id"].isin(ids).astype(int)
    marcas = etiquetas("hi_small", periodo, motivo=MOTIVO)
    assert (tabla["id"].to_numpy() == marcas["id"].to_numpy()).all()
    return tabla, marcas["es_blanqueo"].to_numpy()


def elegir(filas, puntos, y):
    """Aplica la regla en una opción: del más sencillo al más complejo, el primero que no sea claramente peor."""
    mejor = filas.loc[filas["pr_auc"].idxmax()]
    comparaciones = []
    for _, candidato in filas.loc[filas.groupby("sencillez")["pr_auc"].idxmax()].sort_values("sencillez").iterrows():
        if candidato["candidato"] == mejor["candidato"]:
            return candidato["candidato"], mejor["candidato"], comparaciones
        dif, inf, sup = diferencia(y, puntos[mejor["candidato"]], puntos[candidato["candidato"]], pr_auc)
        comparaciones.append({"sencillo": candidato["candidato"], "diferencia": round(dif, 4),
                              "inf": round(inf, 4), "sup": round(sup, 4)})
        if inf <= 0:
            return candidato["candidato"], mejor["candidato"], comparaciones


def main():
    reglas, versiones = aceptadas()
    SALIDA.mkdir(parents=True, exist_ok=True)
    diseno, y_diseno = leer("diseño", reglas)
    ajuste, y_ajuste = leer("ajuste", reglas)
    print(f"Reglas: {', '.join(reglas)}")
    print(f"diseño {len(y_diseno):,} transferencias, {y_diseno.sum()} de blanqueo; ajuste {len(y_ajuste):,}, {y_ajuste.sum()}")

    filas, puntos = [], {}
    for candidato in blanqueo.candidatos():
        nombre = candidato["nombre"]
        if candidato["familia"] == "reglas":
            puntos[nombre] = blanqueo.contar(ajuste, reglas)
            por_semilla = []
        else:
            columnas = reglas if candidato["opcion"] == "d" else ()
            X_diseno, X_ajuste = blanqueo.preparar(diseno, columnas), blanqueo.preparar(ajuste, columnas)
            modelos = blanqueo.entrenar(candidato, X_diseno, y_diseno)
            puntos[nombre] = blanqueo.puntuar(modelos, X_ajuste)
            # Cuánto se mueve el resultado según la semilla
            por_semilla = [pr_auc(y_ajuste, blanqueo.puntuar([m], X_ajuste)) for m in modelos]
        filas.append({"candidato": nombre, "opcion": candidato["opcion"], "sencillez": candidato["sencillez"],
                      "pr_auc": pr_auc(y_ajuste, puntos[nombre]), "roc_auc": roc_auc(y_ajuste, puntos[nombre]),
                      "pr_auc_semilla_min": min(por_semilla, default=None),
                      "pr_auc_semilla_max": max(por_semilla, default=None)})
        print(f"  {nombre:28} PR-AUC {filas[-1]['pr_auc']:.4f}  ROC-AUC {filas[-1]['roc_auc']:.3f}", flush=True)

    tabla = pd.DataFrame(filas)
    tabla.round(4).to_csv(SALIDA / "ajuste.csv", index=False)

    elegidas = {}
    for opcion, de_la_opcion in tabla.groupby("opcion"):
        elegido, mejor, comparaciones = elegir(de_la_opcion, puntos, y_ajuste)
        elegidas[opcion] = {
            "elegido": elegido,
            "candidato": next(c for c in blanqueo.candidatos() if c["nombre"] == elegido),
            "pr_auc_ajuste": round(float(tabla.set_index("candidato").loc[elegido, "pr_auc"]), 4),
            "mejor_en_ajuste": mejor, "comparaciones": comparaciones,
        }
        print(f"Opción {opcion}: {elegido} (la mejor en ajuste era {mejor})")

    eleccion = {
        "opciones": elegidas,
        "reglas": {codigo: {"version": versiones[codigo], "parametros": reglas[codigo]} for codigo in reglas},
        "variables": blanqueo.VARIABLES, "horas": blanqueo.HORAS,
        "regla": REGLA,
        "blanqueo": {"diseño": int(y_diseno.sum()), "ajuste": int(y_ajuste.sum())},
        "fecha": datetime.now().isoformat(timespec="seconds"),
    }
    (SALIDA / "eleccion.json").write_text(json.dumps(eleccion, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Resultados en {SALIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
