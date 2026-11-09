"""Prueba del paso 10, con transferencias inventadas.

Uso: uv run pytest
"""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

import fraudguard.carga as carga
from inventados import inventar, sembrar

PASO = Path(__file__).resolve().parent.parent / "pasos" / "10_comprobar_escala.py"


def test_medir_corre_la_regla_y_apunta_lo_que_cuesta(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("paso10", PASO)
    paso = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(paso)
    datos = sembrar(inventar())
    datos.assign(periodo=np.where(datos["fecha_hora"] < pd.Timestamp("2022-09-06"), "calentamiento", "réplica")
                 ).to_parquet(tmp_path / "hi_medium_limpio.parquet")
    pd.DataFrame([{"codigo": "R07", "estado": "se queda", "parametros": '{"horas": 24, "minimo": 5}'}]).to_csv(
        tmp_path / "reglas.csv", index=False)
    monkeypatch.setattr(carga, "PREPARADOS", tmp_path)
    monkeypatch.setattr(paso, "REGISTRO", tmp_path / "reglas.csv")
    fila = paso.medir("hi_medium", "R07")
    assert fila["regla"] == "R07" and fila["alertas"] > 0 and fila["memoria_mb"] > 0
    # Solo lee el calentamiento: la réplica sigue sellada
    assert fila["filas"] == (datos["fecha_hora"] < pd.Timestamp("2022-09-06")).sum()
