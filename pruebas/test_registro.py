"""Pruebas del registro de los datos (paso 1).

Usan ficheros inventados en una carpeta temporal.
Uso: uv run pytest
"""

import importlib.util
from pathlib import Path

import pytest

PASO = Path(__file__).resolve().parent.parent / "pasos" / "01_registrar_datos.py"


@pytest.fixture
def paso1(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("paso1", PASO)
    paso = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(paso)
    originales = tmp_path / "originales"
    (originales / "ulb").mkdir(parents=True)
    (originales / "ulb" / "creditcard.csv").write_text("a,b\n1,2\n")
    (originales / "ibm_aml").mkdir()
    (originales / "ibm_aml" / "HI-Small_Trans.csv").write_text("x\n1\n2\n")
    monkeypatch.setattr(paso, "ORIGINALES", originales)
    monkeypatch.setattr(paso, "SALIDA", tmp_path / "datos.csv")
    paso.main([])
    return paso


def test_si_nada_cambia_no_toca_el_registro(paso1):
    antes = paso1.SALIDA.read_text()
    paso1.main([])
    assert paso1.SALIDA.read_text() == antes


@pytest.mark.parametrize("cambio", ["cambia", "falta", "sobra"])
def test_si_algo_cambia_se_para(paso1, cambio):
    fichero = paso1.ORIGINALES / "ulb" / "creditcard.csv"
    if cambio == "cambia":
        fichero.write_text("a,b\n1,3\n")
    elif cambio == "falta":
        fichero.unlink()
    else:
        (paso1.ORIGINALES / "ulb" / "otro.csv").write_text("a\n1\n")
    antes = paso1.SALIDA.read_text()
    with pytest.raises(SystemExit):
        paso1.main([])
    assert paso1.SALIDA.read_text() == antes


def test_anadir_apunta_solo_los_nuevos(paso1):
    antes = paso1.SALIDA.read_text()
    (paso1.ORIGINALES / "ibm_aml" / "LI-Medium_Trans.csv").write_text("x\n1\n")
    paso1.main(["--anadir"])
    despues = paso1.SALIDA.read_text()
    assert despues.startswith(antes) and "LI-Medium_Trans.csv" in despues[len(antes):]
    paso1.main([])  # y desde ahí el registro cuadra con los ficheros


def test_anadir_se_para_si_cambia_uno_que_ya_estaba(paso1):
    (paso1.ORIGINALES / "ulb" / "creditcard.csv").write_text("a,b\n1,3\n")
    (paso1.ORIGINALES / "ibm_aml" / "LI-Medium_Trans.csv").write_text("x\n1\n")
    antes = paso1.SALIDA.read_text()
    with pytest.raises(SystemExit):
        paso1.main(["--anadir"])
    assert paso1.SALIDA.read_text() == antes
