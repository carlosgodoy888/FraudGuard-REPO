"""El modelo de blanqueo para H3: qué ve, qué opciones se comparan y cómo se entrenan.

Aquí no se leen etiquetas: las pide el paso 9 y llegan como números.
"""

import duckdb
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from xgboost import XGBClassifier

from fraudguard.carga import abrir
from fraudguard.reglas import REGLAS, alertas, marcadas

# Lo que ve el modelo. Todo sale de las 72 h anteriores de la cuenta que envía, sin contar su
# mismo minuto. Nunca la forma de pago, la moneda concreta ni el id.
HORAS = 72
VARIABLES = ["importe", "autotransferencia", "movido", "cuentas", "relacion_nueva", "horas_desde_ultima"]

# Cada modelo se entrena con estas semillas y se promedia, como en el modelo de tarjetas
SEMILLAS = [0, 1, 2, 3, 4]


def variables(con):
    """Las variables de cada transferencia del periodo medido, por orden de id.

    Necesita la vista transferencias con al menos 3 días de historia (abrir con memoria=3).
    """
    return con.execute(f"""
        SELECT id, importe, autotransferencia, movido, cuentas, relacion_nueva, horas_desde_ultima FROM (
            SELECT id, medir, importe_usd AS importe, autotransferencia::INT AS autotransferencia,
                   coalesce(sum(importe_usd) OVER antes, 0) AS movido,
                   count(DISTINCT destino) OVER antes AS cuentas,
                   (count(*) OVER pareja = 0)::INT AS relacion_nueva,
                   coalesce(date_diff('minute', max(fecha_hora) OVER antes, fecha_hora) / 60, {HORAS}) AS horas_desde_ultima
            FROM (SELECT *, banco_origen || '/' || cuenta_origen AS origen,
                         banco_destino || '/' || cuenta_destino AS destino,
                         banco_origen = banco_destino AND cuenta_origen = cuenta_destino AS autotransferencia
                  FROM transferencias)
            WINDOW antes AS (PARTITION BY origen ORDER BY fecha_hora
                             RANGE BETWEEN INTERVAL {HORAS} HOUR PRECEDING AND INTERVAL 1 MINUTE PRECEDING),
                   pareja AS (PARTITION BY origen, destino ORDER BY fecha_hora
                              RANGE BETWEEN INTERVAL {HORAS} HOUR PRECEDING AND INTERVAL 1 MINUTE PRECEDING))
        WHERE medir
        ORDER BY id
    """).df()


def marcar(conjunto, periodo, reglas, abrir_prueba=False):
    """Qué transferencias marca cada regla en el periodo: {código: set de id}.

    reglas: {código: parámetros}. Cada regla corre con su propia memoria, igual que cuando se midió.
    """
    marcas = {}
    for codigo, parametros in reglas.items():
        with duckdb.connect() as con:
            abrir(con, conjunto, periodo, REGLAS[codigo].memoria, abrir_prueba)
            marcas[codigo] = set(marcadas(alertas(con, REGLAS[codigo], parametros)))
    return marcas


def candidatos():
    """La lista cerrada de candidatos de cada opción. No se cambia después de ver resultados.

    (a) cuántas reglas marcan la transferencia, (b) Isolation Forest, (c) XGBoost y (d) XGBoost
    con las reglas como variables. sencillez: dentro de una opción, la profundidad 3 va antes.
    """
    lista = [{"nombre": "a_reglas", "opcion": "a", "familia": "reglas", "sencillez": 1}]
    for muestras in (256, 4096):
        lista.append({"nombre": f"b_isolation_{muestras}", "opcion": "b", "familia": "isolation",
                      "sencillez": 1, "muestras": muestras})
    for opcion in ("c", "d"):
        for profundidad in (3, 6):
            for peso in ("1", "raiz"):
                lista.append({"nombre": f"{opcion}_xgboost_prof{profundidad}_peso_{peso}", "opcion": opcion,
                              "familia": "xgboost", "sencillez": 1 if profundidad == 3 else 2,
                              "profundidad": profundidad, "peso": peso})
    return lista


def preparar(tabla, reglas=()):
    """La matriz que ve un modelo: importes y recuentos en logaritmo y, si se piden, una columna por regla."""
    X = tabla[VARIABLES].astype(float)
    for columna in ("importe", "movido", "cuentas"):
        X[columna] = np.log1p(X[columna])
    return pd.concat([X, tabla[list(reglas)].astype(float)], axis=1)


def contar(tabla, reglas):
    """La opción (a): cuántas reglas marcan cada transferencia."""
    return tabla[list(reglas)].sum(axis=1).to_numpy(dtype=float)


def entrenar(candidato, X, y):
    """Devuelve los cinco modelos entrenados, uno por semilla."""
    if candidato["familia"] == "isolation":
        # No usa la etiqueta: aprende cómo es lo normal y puntúa lo raro
        return [IsolationForest(n_estimators=200, max_samples=candidato["muestras"], random_state=s).fit(X)
                for s in SEMILLAS]

    # El peso del blanqueo: 1 (nada) o la raíz de normales/blanqueo
    peso = {"1": 1.0, "raiz": np.sqrt(np.sum(y == 0) / np.sum(y == 1))}[candidato["peso"]]
    return [XGBClassifier(n_estimators=500, learning_rate=0.05, max_depth=candidato["profundidad"],
                          subsample=0.8, colsample_bytree=0.8, scale_pos_weight=peso,
                          tree_method="hist", random_state=s).fit(X, y)
            for s in SEMILLAS]


def puntuar(modelos, X):
    """La puntuación de sospecha de cada transferencia, promediada entre los modelos."""
    if isinstance(modelos[0], IsolationForest):
        return -np.mean([m.score_samples(X) for m in modelos], axis=0)
    return np.mean([m.predict(X, output_margin=True) for m in modelos], axis=0)
