"""Paso 5: elegir el modelo de tarjetas con los datos de ajuste.

Cada candidato se entrena con diseño y se mide en ajuste. Gana la PR-AUC más alta, salvo que
uno más sencillo no sea claramente peor. Todo queda en experimentos/tarjetas/.

Uso: uv run python pasos/05_elegir_modelo_tarjetas.py
     uv run python pasos/05_elegir_modelo_tarjetas.py --ensayo   (etiquetas barajadas, para probar)
"""

import json
import sys
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import precision_recall_curve

from fraudguard import tarjetas
from fraudguard.carga import cargar
from fraudguard.etiquetas import etiquetas
from fraudguard.evaluacion import diferencia, exhaustividad_en_k, pr_auc, precision_en_k, roc_auc

RAIZ = Path(__file__).resolve().parent.parent
K = 100  # las alertas que revisaría un analista

REGLA = ("Gana la PR-AUC más alta en ajuste. Pero si un modelo más sencillo no es claramente peor "
         "(el intervalo del 95 % de la diferencia, con 1.000 remuestreos, incluye el cero), gana el sencillo.")


def leer(periodo, motivo, ensayo):
    datos = cargar("ulb", periodo)
    marcas = etiquetas("ulb", periodo, motivo=motivo)
    assert (datos["id"].to_numpy() == marcas["id"].to_numpy()).all()
    y = marcas["es_fraude"].to_numpy()
    if ensayo:
        y = np.random.default_rng(0).permutation(y)
    return tarjetas.preparar(datos), y


def medir(y, puntos):
    return {
        "pr_auc": pr_auc(y, puntos),
        "roc_auc": roc_auc(y, puntos),
        f"precision_{K}": precision_en_k(y, puntos, K),
        f"exhaustividad_{K}": exhaustividad_en_k(y, puntos, K),
    }


def elegir(tabla, puntos, y):
    """Aplica la regla: del más sencillo al más complejo, el primero que no sea claramente peor."""
    aspirantes = tabla[tabla["familia"] != "suelo"]
    mejor = aspirantes.loc[aspirantes["pr_auc"].idxmax()]
    mejores_por_nivel = aspirantes.loc[aspirantes.groupby("sencillez")["pr_auc"].idxmax()].sort_values("sencillez")

    comparaciones = []
    for _, candidato in mejores_por_nivel.iterrows():
        if candidato["candidato"] == mejor["candidato"]:
            return candidato["candidato"], mejor["candidato"], comparaciones
        dif, inf, sup = diferencia(y, puntos[mejor["candidato"]], puntos[candidato["candidato"]], pr_auc)
        comparaciones.append({"sencillo": candidato["candidato"], "diferencia": round(dif, 4),
                              "inf": round(inf, 4), "sup": round(sup, 4)})
        if inf <= 0:
            return candidato["candidato"], mejor["candidato"], comparaciones


def dibujar(y, puntos, nombres, elegido, destino):
    fig, ax = plt.subplots(figsize=(7, 5))
    for nombre in nombres:
        precision, exhaustividad, _ = precision_recall_curve(y, puntos[nombre])
        ax.plot(exhaustividad, precision, lw=2.5 if nombre == elegido else 1.2,
                label=f"{nombre} (PR-AUC {pr_auc(y, puntos[nombre]):.2f})")
    ax.axhline(y.mean(), color="grey", ls="--", label=f"suelo ({y.mean():.4f})")
    ax.set(xlabel="Exhaustividad (fraudes encontrados)", ylabel="Precisión (alertas que son fraude)",
           title="Ajuste: curva de precisión y exhaustividad")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(destino, dpi=150)
    plt.close(fig)


def main():
    ensayo = "--ensayo" in sys.argv
    salida = RAIZ / "experimentos" / "tarjetas" / ("ensayo" if ensayo else "")
    (salida / "figuras").mkdir(parents=True, exist_ok=True)
    motivo = "elegir el modelo de tarjetas" + (" (ensayo, barajado)" if ensayo else "")

    X_diseno, y_diseno = leer("diseño", motivo, ensayo)
    X_ajuste, y_ajuste = leer("ajuste", motivo, ensayo)
    print(f"diseño {len(y_diseno):,} compras, {y_diseno.sum()} fraudes; ajuste {len(y_ajuste):,}, {y_ajuste.sum()}")

    filas, puntos = [], {}
    for candidato in tarjetas.candidatos():
        modelos = tarjetas.entrenar(candidato, X_diseno, y_diseno)
        puntos[candidato["nombre"]] = tarjetas.puntuar(modelos, X_ajuste)
        fila = {"candidato": candidato["nombre"], "familia": candidato["familia"],
                "sencillez": candidato["sencillez"], **medir(y_ajuste, puntos[candidato["nombre"]])}
        # En XGBoost, cuánto se mueve el resultado según la semilla
        if len(modelos) > 1:
            por_semilla = [pr_auc(y_ajuste, tarjetas.puntuar([m], X_ajuste)) for m in modelos]
            fila["pr_auc_semilla_min"], fila["pr_auc_semilla_max"] = min(por_semilla), max(por_semilla)
        filas.append(fila)
        print(f"  {candidato['nombre']:38} PR-AUC {fila['pr_auc']:.3f}")

    tabla = pd.DataFrame(filas)
    tabla.round(4).to_csv(salida / "ajuste.csv", index=False)

    elegido, mejor, comparaciones = elegir(tabla, puntos, y_ajuste)
    fila = tabla.set_index("candidato").loc[elegido]
    eleccion = {
        "elegido": elegido,
        "candidato": next(c for c in tarjetas.candidatos() if c["nombre"] == elegido),
        "pr_auc_ajuste": round(float(fila["pr_auc"]), 4),
        "mejor_en_ajuste": mejor,
        "comparaciones": comparaciones,
        "regla": REGLA,
        "fraudes": {"diseño": int(y_diseno.sum()), "ajuste": int(y_ajuste.sum())},
        "fecha": datetime.now().isoformat(timespec="seconds"),
    }
    (salida / "eleccion.json").write_text(json.dumps(eleccion, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    aspirantes = tabla[tabla["familia"] != "suelo"]
    mejores = aspirantes.loc[aspirantes.groupby("sencillez")["pr_auc"].idxmax(), "candidato"]
    dibujar(y_ajuste, puntos, mejores, elegido, salida / "figuras" / "pr_ajuste.png")
    print(f"Elegido: {elegido} (el mejor en ajuste era {mejor}). Resultados en {salida.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
