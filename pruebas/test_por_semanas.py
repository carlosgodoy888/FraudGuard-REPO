"""Prueba de que el paso 2 numera igual semana a semana que todo de golpe.

Usa transferencias inventadas en una carpeta temporal.
Uso: uv run pytest
"""

import importlib.util
from pathlib import Path

import duckdb
import pandas as pd

PASO = Path(__file__).resolve().parent.parent / "pasos" / "02_pasar_a_parquet.py"


def test_por_semanas_da_los_mismos_id_que_de_golpe(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("paso2", PASO)
    paso = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(paso)

    # Tres semanas, desordenadas, con empates en el mismo minuto, una fila repetida con
    # distinta etiqueta y transferencias justo antes y justo después del cambio de semana
    filas = [
        ["2022/08/14 23:59", "001", "A", "002", "B", 5.0, "US Dollar", 5.0, "US Dollar", "ACH", 0],
        ["2022/08/01 10:00", "001", "A", "002", "B", 10.0, "US Dollar", 10.0, "US Dollar", "ACH", 1],
        ["2022/08/01 10:00", "001", "A", "002", "B", 10.0, "US Dollar", 10.0, "US Dollar", "ACH", 0],
        ["2022/08/01 10:00", "003", "C", "004", "D", 7.5, "Euro", 7.5, "Euro", "Wire", 0],
        ["2022/08/08 00:00", "005", "E", "006", "F", 1.0, "Bitcoin", 1.0, "Bitcoin", "Bitcoin", 1],
        ["2022/08/15 00:00", "001", "A", "002", "B", 3.0, "US Dollar", 3.0, "US Dollar", "Cash", 0],
        ["2022/08/07 23:59", "007", "G", "008", "H", 2.0, "Yuan", 2.0, "Yuan", "Cheque", 0],
    ]
    fichero = tmp_path / "trans.csv"
    pd.DataFrame(filas).to_csv(fichero, index=False)
    origen = f"""read_csv('{fichero}', header = true, columns = {paso.como_sql(paso.COLUMNAS_IBM)},
        timestampformat = '%Y/%m/%d %H:%M')"""

    de_golpe = tmp_path / "de_golpe"
    de_golpe.mkdir()
    monkeypatch.setattr(paso, "PREPARADOS", de_golpe)
    monkeypatch.setattr(paso, "ETIQUETAS", de_golpe)
    con = duckdb.connect()
    paso.numerar(con, "t", origen, "fecha_hora", "es_blanqueo")
    paso.separar(con, "t", "es_blanqueo")

    semanas = tmp_path / "semanas"
    assert paso.numerar_por_semanas(con, origen, semanas / "t.parquet", semanas / "t_etiquetas.parquet") == len(filas)
    for nombre in ("t.parquet", "t_etiquetas.parquet"):
        assert pd.read_parquet(semanas / nombre).equals(pd.read_parquet(de_golpe / nombre))
    # No deja nada a medias
    assert sorted(p.name for p in semanas.iterdir()) == ["t.parquet", "t_etiquetas.parquet"]
