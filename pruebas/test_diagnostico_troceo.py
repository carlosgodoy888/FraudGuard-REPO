"""Pruebas del paso 15, el diagnóstico del troceo, con datos inventados.

Uso: uv run pytest
"""

import importlib.util
import json
from pathlib import Path

import pandas as pd

import fraudguard.carga as carga
from test_eleccion_nuevas import primera_ronda
from test_trozos import dieciseis_dias

RAIZ = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("paso15", RAIZ / "pasos" / "15_diagnosticar_troceo.py")
paso15 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paso15)


def test_con_los_dieciseis_dias_todo_sale_igual(tmp_path, monkeypatch, capsys):
    dieciseis_dias(tmp_path)
    registro = primera_ronda()
    r14 = {**registro.iloc[0].to_dict(), "codigo": "R14", "version": 1, "estado": "se queda",
           "parametros": json.dumps({"minimo": 3, "saca": 0.8})}
    pd.concat([registro, pd.DataFrame([r14])]).to_csv(tmp_path / "reglas.csv", index=False)
    for modulo, nombre, valor in [(carga, "PREPARADOS", tmp_path), (paso15.paso14, "REGISTRO", tmp_path / "reglas.csv"),
                                  (paso15.paso14, "TEMPORAL", tmp_path / "temporal")]:
        monkeypatch.setattr(modulo, nombre, valor)
    paso15.diagnosticar(["R18 importe x3", "R14 v1"])
    salida = capsys.readouterr().out
    assert salida.count("marcas iguales: sí") == 4 and salida.count("frases distintas: 0") == 4 and "NO" not in salida


def test_cuenta_lo_que_cambia(capsys):
    momento = pd.Timestamp("2022-09-10 10:00")
    una = pd.DataFrame({"disparo": [1, 2, 3], "momento": [momento] * 3, "justifican": [[1], [2, 5], [3]],
                        "frase": ["A envió 12.346 $", "B envió 10 $", "C envió 7 $"]})
    # Una alerta de menos y otra con un dólar menos en la frase
    otra = una.iloc[:2].assign(frase=["A envió 12.345 $", "B envió 10 $"])
    paso15.comparar("prueba", una, otra)
    salida = capsys.readouterr().out
    assert "marcas iguales: NO (1 solo en la primera, 0 solo en la segunda)" in salida
    assert "alertas sin la frase iguales: NO (1 solo en la primera, 0 solo en la segunda)" in salida
    assert "frases distintas: 1" in salida and "alerta 1: 12.346 frente a 12.345" in salida
