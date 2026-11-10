"""Pruebas de las piezas del paso 11 (la prueba final de blanqueo), con datos inventados.

Uso: uv run pytest
"""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

from fraudguard import blanqueo
from fraudguard.evaluacion import diferencia, intervalo, pr_auc

PASO = Path(__file__).resolve().parent.parent / "pasos" / "11_probar_blanqueo.py"
spec = importlib.util.spec_from_file_location("paso11", PASO)
paso11 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paso11)


def test_intervalos_da_lo_mismo_que_intervalo_y_diferencia():
    rng = np.random.default_rng(0)
    y = (rng.random(3000) < 0.05).astype(int)
    puntos = {o: rng.random(3000) + y * k for o, k in zip("abcd", (0.1, 0.2, 0.5, 0.8))}
    r = paso11.intervalos(y, puntos, n=50)
    assert [r["b"]["valor"], r["b"]["inf"], r["b"]["sup"]] == [round(v, 4) for v in intervalo(y, puntos["b"], pr_auc, n=50)]
    dif = diferencia(y, puntos["d"], puntos["a"], pr_auc, n=50)
    assert [r["d_menos_a"]["valor"], r["d_menos_a"]["inf"], r["d_menos_a"]["sup"]] == [round(v, 4) for v in dif]


def test_h2_separa_lo_que_conserva_el_contexto():
    base = pd.DataFrame({"disparo": [1, 2, 3, 4], "justifican": [[1, 10], [2], [3, 30], [4]]})
    contexto = base[base["disparo"].isin([1, 2])]
    r = paso11.h2(base, contexto, positivos=[10, 2, 30])
    assert r["conservadas"] == {"aciertan": 2, "no_aciertan": 0}
    assert r["descartadas"] == {"aciertan": 1, "no_aciertan": 1}
    # El 30 lo encontraba la base y el contexto lo pierde
    assert (r["blanqueo_base"], r["blanqueo_perdido"]) == (3, 1)


def test_tipologias_cuenta_los_intentos_tocados():
    tablas = {"R01": pd.DataFrame({"disparo": [5], "justifican": [[5, 6]]})}
    con_patron = pd.DataFrame({"id": [5, 6, 7, 8], "intento": [1, 1, 2, 3], "tipologia": ["CICLO", "CICLO", "CICLO", "FAN-IN"]})
    r = paso11.tipologias(tablas, con_patron)
    assert r["intentos"] == {"CICLO": 2, "FAN-IN": 1}
    assert r["tocados"]["R01"] == {"CICLO": 1, "FAN-IN": 0}


def test_las_reglas_de_la_prueba_son_las_que_se_quedan(tmp_path, monkeypatch):
    pd.DataFrame([
        {"codigo": "R00", "version": 1, "estado": "descartada", "parametros": '{"corte_usd": 1}'},
        {"codigo": "R05", "version": 1, "estado": "descartada", "parametros": '{"horas": 24}'},
        {"codigo": "R06", "version": 1, "estado": "descartada", "parametros": '{"horas": 24}'},
        {"codigo": "R10", "version": 1, "estado": "descartada", "parametros": '{"horas": 24}'},
        {"codigo": "R10", "version": 2, "estado": "se queda", "parametros": '{"horas": 72}'},
    ]).to_csv(tmp_path / "reglas.csv", index=False)
    monkeypatch.setattr(paso11, "REGISTRO", tmp_path / "reglas.csv")
    congeladas, referencias = paso11.reglas_de_la_prueba()
    assert congeladas == {"R10": {"horas": 72}}
    assert list(referencias) == ["R00", "R05", "R06"]


def test_la_importancia_cubre_todas_las_variables():
    rng = np.random.default_rng(0)
    tabla = pd.DataFrame({v: rng.random(500) for v in blanqueo.VARIABLES}).assign(R01=rng.integers(0, 2, 500))
    y = (tabla["importe"] + rng.random(500) > 1.2).astype(int).to_numpy()
    X = blanqueo.preparar(tabla, ["R01"])
    modelos = blanqueo.entrenar(blanqueo.candidatos()[3], X, y)
    r = paso11.importancia(modelos, X)
    assert set(r) == set(X.columns) and list(r)[0] == "importe"
