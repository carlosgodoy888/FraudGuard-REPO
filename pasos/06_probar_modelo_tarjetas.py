"""Paso 6: abrir la prueba final del modelo de tarjetas, una sola vez.

Antes comprueba que la elección del paso 5 está congelada en la etiqueta de git tarjetas-v1,
que el código del modelo no ha cambiado desde entonces y que la prueba no se ha abierto ya.
Después reentrena el modelo elegido con diseño y ajuste, lo mide en la prueba y lo explica con SHAP.

Uso: uv run python pasos/06_probar_modelo_tarjetas.py
     uv run python pasos/06_probar_modelo_tarjetas.py --ensayo
     (el ensayo no abre la prueba: entrena con diseño, mide en ajuste y baraja las etiquetas)
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
from sklearn.metrics import precision_recall_curve

from fraudguard import tarjetas
from fraudguard.carga import cargar
from fraudguard.etiquetas import etiquetas
from fraudguard.evaluacion import (comprobar_congelacion, exhaustividad_en_k, intervalo, pr_auc,
                                   precision_en_k, roc_auc)

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = "experimentos/tarjetas"
K = 100
ETIQUETA_GIT = "tarjetas-v1"
# Lo que no puede cambiar desde la congelación: el código del modelo y la forma de elegirlo
CONGELADOS = ["src", "pasos/05_elegir_modelo_tarjetas.py", "pyproject.toml", "uv.lock"]


def leer(periodo, motivo, ensayo, abrir_prueba=False):
    datos = cargar("ulb", periodo, abrir_prueba=abrir_prueba)
    marcas = etiquetas("ulb", periodo, motivo=motivo, abrir_prueba=abrir_prueba)
    assert (datos["id"].to_numpy() == marcas["id"].to_numpy()).all()
    y = marcas["es_fraude"].to_numpy()
    if ensayo:
        y = np.random.default_rng(0).permutation(y)
    return datos, tarjetas.preparar(datos), y


def con_intervalo(y, puntos, metrica):
    valor, inf, sup = intervalo(y, puntos, metrica)
    return {"valor": round(valor, 4), "inf": round(inf, 4), "sup": round(sup, 4)}


def en_castellano(eje_x=None):
    # SHAP pone los rótulos en inglés: se pasan a castellano
    fig = plt.gcf()
    ax = fig.axes[0]
    if eje_x:
        ax.set_xlabel(eje_x)
    textos = [t.get_text() for t in ax.get_yticklabels()]
    textos = [re.sub(r"(Sum of )?(\d+) other features", r"Otras \2 variables", t) for t in textos]
    ax.set_yticks(ax.get_yticks(), textos)
    if len(fig.axes) > 1 and fig.axes[-1].get_ylabel() == "Feature value":
        fig.axes[-1].set_ylabel("Valor de la variable")
        fig.axes[-1].set_yticks(fig.axes[-1].get_yticks(), ["Bajo", "Alto"])


def guardar_figura(destino):
    plt.gcf().tight_layout()
    plt.savefig(destino, dpi=150, bbox_inches="tight")
    plt.close("all")


def main():
    ensayo = "--ensayo" in sys.argv
    carpeta = RAIZ / CARPETA / ("ensayo" if ensayo else "")
    figuras = carpeta / "figuras"

    if ensayo:
        commit = "ensayo"
    else:
        commit = comprobar_congelacion(RAIZ, ETIQUETA_GIT, f"{CARPETA}/eleccion.json", CONGELADOS,
                                       f"{CARPETA}/prueba.json")
    eleccion = json.loads((carpeta / "eleccion.json").read_text(encoding="utf-8"))
    candidato = eleccion["candidato"]
    figuras.mkdir(parents=True, exist_ok=True)

    if ensayo:
        motivo = "probar el paso 6 (ensayo, barajado)"
        _, X_entreno, y_entreno = leer("diseño", motivo, ensayo)
        datos, X, y = leer("ajuste", motivo, ensayo)
    else:
        _, X_diseno, y_diseno = leer("diseño", "reentrenar el modelo elegido", ensayo)
        _, X_ajuste, y_ajuste = leer("ajuste", "reentrenar el modelo elegido", ensayo)
        X_entreno, y_entreno = pd.concat([X_diseno, X_ajuste]), np.concatenate([y_diseno, y_ajuste])
        datos, X, y = leer("prueba", f"prueba final {ETIQUETA_GIT}", ensayo, abrir_prueba=True)

    modelos = tarjetas.entrenar(candidato, X_entreno, y_entreno)
    puntos = tarjetas.puntuar(modelos, X)

    resultado = {
        "modelo": eleccion["elegido"],
        "etiqueta_git": ETIQUETA_GIT,
        "commit": commit,
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "compras": int(len(y)),
        "fraudes": int(y.sum()),
        "fraudes_entrenamiento": int(y_entreno.sum()),
        "suelo": round(float(y.mean()), 5),
        "pr_auc": con_intervalo(y, puntos, pr_auc),
        f"precision_{K}": con_intervalo(y, puntos, lambda a, b: precision_en_k(a, b, K)),
        f"exhaustividad_{K}": con_intervalo(y, puntos, lambda a, b: exhaustividad_en_k(a, b, K)),
        "roc_auc": con_intervalo(y, puntos, roc_auc),
    }

    # La curva de precisión y exhaustividad
    precision, exhaustividad, _ = precision_recall_curve(y, puntos)
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.plot(exhaustividad, precision, lw=2.5, label=f"{eleccion['elegido']} (PR-AUC {resultado['pr_auc']['valor']:.2f})")
    ax.axhline(y.mean(), color="grey", ls="--", label=f"suelo ({y.mean():.4f})")
    ax.set(xlabel="Exhaustividad (fraudes encontrados)", ylabel="Precisión (alertas que son fraude)",
           title="Prueba final: curva de precisión y exhaustividad")
    ax.legend(fontsize=8)
    guardar_figura(figuras / "pr_prueba.png")

    # SHAP: qué pesa en general y tres compras explicadas una a una
    explicacion = tarjetas.explicar(modelos, X, X_entreno)
    shap.plots.beeswarm(explicacion, max_display=15, show=False)
    en_castellano("Contribución a la puntuación (SHAP, en log-odds)")
    guardar_figura(figuras / "shap_global.png")
    shap.plots.bar(explicacion, max_display=15, show=False)
    en_castellano("Contribución media, sin signo (SHAP)")
    guardar_figura(figuras / "shap_importancia.png")

    fraudes, normales = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    casos = {
        "acierto": fraudes[np.argmax(puntos[fraudes])],     # el fraude con la puntuación más alta
        "falsa_alarma": normales[np.argmax(puntos[normales])],  # la compra normal más sospechosa
        "fallo": fraudes[np.argmin(puntos[fraudes])],       # el fraude que menos sospecha levantó
    }
    resultado["casos"] = {}
    for nombre, fila in casos.items():
        shap.plots.waterfall(explicacion[fila], max_display=12, show=False)
        en_castellano()
        guardar_figura(figuras / f"shap_{nombre}.png")
        resultado["casos"][nombre] = {"id": int(datos["id"].iloc[fila]), "puntuacion": round(float(puntos[fila]), 4),
                                      "puesto": int((puntos > puntos[fila]).sum() + 1)}

    destino = carpeta / "prueba.json"
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in resultado.items() if k != "casos"}, ensure_ascii=False, indent=2))
    print(f"Resultados en {destino.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
