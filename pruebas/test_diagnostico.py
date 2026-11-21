"""Prueba del paso 13, con transferencias inventadas.

Uso: uv run pytest
"""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd

import fraudguard.carga as carga
from inventados import inventar, sembrar

PASO = Path(__file__).resolve().parent.parent / "pasos" / "13_diagnosticar_r10_r13.py"


def test_diagnostico_cuenta_r10_y_r13_sin_etiquetas(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("paso13", PASO)
    paso = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(paso)
    # Cuatro días: los dos primeros son historia y los dos últimos, la réplica
    datos = pd.concat([inventar(semilla=1).assign(fecha_hora=lambda d: d["fecha_hora"] - pd.Timedelta(days=2)),
                       sembrar(inventar())], ignore_index=True)
    datos["id"] = np.arange(1, len(datos) + 1)
    datos["periodo"] = np.where(datos["fecha_hora"] < pd.Timestamp("2022-09-05"), "calentamiento", "réplica")
    datos.to_parquet(tmp_path / "hi_medium_limpio.parquet")
    monkeypatch.setattr(carga, "PREPARADOS", tmp_path)
    monkeypatch.setattr(paso, "SALIDA", tmp_path / "hi_medium.json")
    monkeypatch.setattr(paso, "TEMPORAL", tmp_path / "temporal")
    paso.main()
    resultado = json.loads((tmp_path / "hi_medium.json").read_text(encoding="utf-8"))
    assert resultado["R10"]["alertas"] > 0 and resultado["R13"]["transferencias_marcadas"] > 0
    # Lo que quedaría con fuentes fiables y destino nuevo nunca es más que lo que marca R13
    assert resultado["R13"]["quedarian_con_fiables_y_destino_nuevo"] <= resultado["R13"]["transferencias_marcadas"]
