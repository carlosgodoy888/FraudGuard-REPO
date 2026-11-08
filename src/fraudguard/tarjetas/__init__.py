"""El modelo de fraude con tarjeta: qué ve, qué candidatos hay, cómo se entrena y cómo se explica.

Aquí no se leen etiquetas: las piden los pasos 5 y 6 y llegan como números.
"""

import numpy as np
import pandas as pd
import shap
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler
from xgboost import XGBClassifier

# Lo que ve el modelo: las 28 componentes y el importe. Ni id, ni Time, ni periodo.
VARIABLES = [f"V{i}" for i in range(1, 29)] + ["Amount"]

# Cada XGBoost se entrena con estas semillas y se promedia, para no depender de la suerte de una
SEMILLAS = [0, 1, 2, 3, 4]


def preparar(datos):
    return datos[VARIABLES].astype(float)


def candidatos():
    """La lista cerrada de candidatos. No se cambia después de ver resultados.

    sencillez: 0 el suelo (no compite), 1 la logística, 2 y 3 XGBoost de profundidad 3 y 6.
    """
    lista = [{"nombre": "suelo", "familia": "suelo", "sencillez": 0}]
    for c in (0.01, 0.1, 1):
        for compensar in (False, True):
            lista.append({
                "nombre": f"logistica_C{c}_{'compensada' if compensar else 'sin_compensar'}",
                "familia": "logistica", "sencillez": 1, "C": c, "compensar": compensar,
            })
    for profundidad in (3, 6):
        for peso in ("1", "raiz", "proporcion"):
            lista.append({
                "nombre": f"xgboost_prof{profundidad}_peso_{peso}",
                "familia": "xgboost", "sencillez": 2 if profundidad == 3 else 3,
                "profundidad": profundidad, "peso": peso,
            })
    return lista


def log_importe(X):
    return X.assign(Amount=np.log1p(X["Amount"]))


def crear(candidato, y, semilla=0):
    if candidato["familia"] == "suelo":
        return DummyClassifier(strategy="prior")

    if candidato["familia"] == "logistica":
        return make_pipeline(
            FunctionTransformer(log_importe),
            StandardScaler(),
            LogisticRegression(C=candidato["C"], max_iter=5000,
                               class_weight="balanced" if candidato["compensar"] else None),
        )

    # El peso del fraude: 1 (nada), la raíz de normales/fraudes o normales/fraudes entero
    proporcion = np.sum(y == 0) / np.sum(y == 1)
    peso = {"1": 1.0, "raiz": np.sqrt(proporcion), "proporcion": proporcion}[candidato["peso"]]
    return XGBClassifier(
        n_estimators=500, learning_rate=0.05, max_depth=candidato["profundidad"],
        subsample=0.8, colsample_bytree=0.8, scale_pos_weight=peso,
        tree_method="hist", random_state=semilla,
    )


def entrenar(candidato, X, y):
    """Devuelve la lista de modelos entrenados: cinco si es XGBoost, uno si no."""
    semillas = SEMILLAS if candidato["familia"] == "xgboost" else [0]
    return [crear(candidato, y, semilla).fit(X, y) for semilla in semillas]


def margen(modelos, X):
    """La puntuación antes de pasarla a probabilidad (log-odds), promediada entre modelos."""
    if isinstance(modelos[0], XGBClassifier):
        return np.mean([m.predict(X, output_margin=True) for m in modelos], axis=0)
    return modelos[0].decision_function(X)


def puntuar(modelos, X):
    """La puntuación de sospecha de cada operación, entre 0 y 1."""
    if isinstance(modelos[0], DummyClassifier):
        return modelos[0].predict_proba(X)[:, 1]
    return 1 / (1 + np.exp(-margen(modelos, X)))


def explicar(modelos, X, fondo):
    """Contribuciones SHAP de cada variable. Sumadas a la base dan el margen de cada operación.

    fondo: los datos de entrenamiento, que hacen de referencia en la logística.
    """
    if isinstance(modelos[0], XGBClassifier):
        partes = [shap.TreeExplainer(m)(X) for m in modelos]
        valores = np.mean([p.values for p in partes], axis=0)
        base = np.mean([p.base_values for p in partes], axis=0)
        return shap.Explanation(values=valores, base_values=base, data=X.to_numpy(), feature_names=VARIABLES)

    # Logística: SHAP lineal sobre los datos ya transformados (importe en logaritmo y escalado)
    transformar, logistica = modelos[0][:-1], modelos[0][-1]
    Xt = pd.DataFrame(transformar.transform(X), columns=VARIABLES, index=X.index)
    ft = pd.DataFrame(transformar.transform(fondo), columns=VARIABLES, index=fondo.index)
    e = shap.LinearExplainer(logistica, shap.maskers.Independent(ft, max_samples=len(ft)))(Xt)
    return shap.Explanation(values=e.values, base_values=e.base_values, data=X.to_numpy(), feature_names=VARIABLES)
