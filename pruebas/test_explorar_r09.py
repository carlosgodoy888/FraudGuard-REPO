"""Prueba del paso 17, con transferencias e intentos inventados.

Uso: uv run pytest
"""

import importlib.util
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

import fraudguard.carga as carga
from inventados import inventar

PASO = Path(__file__).resolve().parent.parent / "pasos" / "17_explorar_r09.py"


def cargar_paso():
    spec = importlib.util.spec_from_file_location("paso17", PASO)
    paso = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(paso)
    return paso


def reparto_y_reunion(intento, n, importe, vuelta, horas, desde):
    """Un intento inventado: una cuenta reparte entre n intermedias y cada una pasa a otra cuenta."""
    filas = []
    for i in range(n):
        ida = pd.Timestamp(desde) + pd.Timedelta(minutes=i)
        filas.append((intento, ida, f"{intento}A", f"{intento}{i}", importe))
        filas.append((intento, ida + pd.Timedelta(hours=horas), f"{intento}{i}", f"{intento}C", importe * vuelta))
    return filas


def datos_inventados(carpeta):
    filas = (reparto_y_reunion("Z", 6, 1000, 0.98, 30, "2022-09-05 10:00")     # cumple todo
             + reparto_y_reunion("Y", 5, 2000, 0.97, 100, "2022-09-05 08:00")  # tarda más de 72 h
             + reparto_y_reunion("X", 3, 1500, 0.99, 10, "2022-09-05 12:00")   # solo 3 intermedias
             + reparto_y_reunion("W", 6, 1000, 0.80, 10, "2022-09-05 14:00")   # se pierde un 20 %
             + reparto_y_reunion("V", 6, 1000, 0.99, 10, "2022-09-05 16:00"))  # es de otra tipología
    intento = pd.DataFrame(filas, columns=["intento", "fecha_hora", "cuenta_origen", "cuenta_destino", "importe_usd"])
    fondo = inventar()
    datos = pd.concat([fondo, intento.drop(columns="intento").assign(banco_origen="070", banco_destino="070")],
                      ignore_index=True)
    datos["id"] = np.arange(1, len(datos) + 1)
    datos["periodo"] = "réplica"
    datos.to_parquet(carpeta / "li_medium_limpio.parquet")
    intentos = pd.DataFrame({"id": datos["id"].iloc[len(fondo):].to_numpy(), "intento": intento["intento"].to_numpy()})
    intentos["tipologia"] = np.where(intentos["intento"] == "V", "GATHER-SCATTER", "SCATTER-GATHER")
    return intentos


def test_el_embudo_dice_que_condicion_no_se_cumple(tmp_path):
    paso = cargar_paso()
    intentos = datos_inventados(tmp_path)
    with duckdb.connect() as con:
        r = paso.embudo(con, intentos, tmp_path / "li_medium_limpio.parquet")
    assert r["intentos"] == 4  # V no es de reparto y reunión
    assert r["con_5_intermedias"] == 3  # Z, Y y W
    assert r["y_con_importe_parecido"] == 2  # Z e Y
    assert r["y_que_vuelven_en_72_h"] == 1  # Z
    assert r["y_juntas_en_72_h_cumplen_la_regla"] == 1
    assert r["cumplirian_con_otro_minimo"] == {2: 2, 3: 2, 4: 1}  # con 3, también X
    assert r["intermedias_por_intento"]["maximo"] == 6


def test_pide_los_patrones_por_la_puerta_y_guarda_el_resultado(tmp_path, monkeypatch):
    paso = cargar_paso()
    intentos = datos_inventados(tmp_path)
    pedidos = []

    def puerta(conjunto, periodos, motivo, abrir_prueba=False):
        pedidos.append((conjunto, periodos, motivo, abrir_prueba))
        return intentos

    monkeypatch.setattr(paso, "patrones", puerta)
    monkeypatch.setattr(carga, "PREPARADOS", tmp_path)
    monkeypatch.setattr(paso, "CONJUNTOS", ["li_medium"])
    monkeypatch.setattr(paso, "SALIDA", tmp_path / "exploratorio_r09.json")
    monkeypatch.setattr(paso, "RAIZ", tmp_path)
    paso.main()
    assert pedidos == [("li_medium", "réplica", paso.MOTIVO, True)]
    assert "exploratorio" in paso.MOTIVO
    guardado = json.loads((tmp_path / "exploratorio_r09.json").read_text(encoding="utf-8"))
    assert guardado["li_medium"]["y_juntas_en_72_h_cumplen_la_regla"] == 1
