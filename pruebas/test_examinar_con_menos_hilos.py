"""Pruebas del paso 16: lanza el paso 14 con trozos más cortos o menos hilos si una regla se queda sin memoria.

Uso: uv run pytest
"""

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import duckdb
import pytest

RAIZ = Path(__file__).resolve().parent.parent
RUTA = RAIZ / "pasos" / "16_examinar_con_menos_hilos.py"


def cargar():
    spec = importlib.util.spec_from_file_location("paso16", RUTA)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


paso16 = cargar()


def hilos(con):
    return con.execute("SELECT current_setting('threads')").fetchone()[0]


def test_sin_indicar_nada_usa_los_hilos_de_duckdb(tmp_path, monkeypatch):
    monkeypatch.setattr(paso16.paso14, "TEMPORAL", tmp_path)
    monkeypatch.setattr(paso16, "HILOS", None)
    with paso16.conectar() as con, duckdb.connect() as normal:
        assert hilos(con) == hilos(normal)


def test_con_hilos_indicados_los_usa(tmp_path, monkeypatch):
    monkeypatch.setattr(paso16.paso14, "TEMPORAL", tmp_path)
    monkeypatch.setattr(paso16, "HILOS", 3)
    with paso16.conectar() as con:
        assert hilos(con) == 3


def test_el_paso_14_usa_la_conexion_y_el_lanzador_de_este_paso():
    assert paso16.paso14.conectar is paso16.conectar
    assert paso16.paso14.lanzar is paso16.lanzar


def test_quien_mide_sigue_con_semanas_aunque_haya_dias_en_el_entorno(monkeypatch):
    monkeypatch.setenv("FRAUDGUARD_DIAS", "1")
    monkeypatch.setattr(sys, "argv", ["paso16", "--conjunto", "hi_large"])
    assert cargar().paso14.DIAS == 7


def test_quien_marca_usa_los_dias_que_le_pasan(monkeypatch):
    monkeypatch.setenv("FRAUDGUARD_DIAS", "1")
    monkeypatch.setattr(sys, "argv", ["paso16", "--marcar", "R14 v1", "--periodo", "réplica", "--conjunto", "hi_large"])
    assert cargar().paso14.DIAS == 1


def test_lee_los_dias_por_regla(monkeypatch):
    monkeypatch.setenv("FRAUDGUARD_DIAS_POR_REGLA", "R14 v1=1; R16 v1=3")
    assert paso16.dias_por_regla() == {"R14 v1": 1, "R16 v1": 3}
    monkeypatch.delenv("FRAUDGUARD_DIAS_POR_REGLA")
    assert paso16.dias_por_regla() == {}


def simular(monkeypatch, codigos, hilos_iniciales, por_regla=""):
    """Sustituye el lanzamiento de procesos y apunta con cuántos días y cuántos hilos se lanzó cada uno."""
    llamadas = []

    def run(orden, env):
        llamadas.append((env.get("FRAUDGUARD_DIAS"), env.get("FRAUDGUARD_HILOS")))
        return SimpleNamespace(returncode=codigos[len(llamadas) - 1])

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(paso16, "HILOS", hilos_iniciales)
    monkeypatch.setattr(paso16.os, "cpu_count", lambda: 16)
    monkeypatch.delenv("FRAUDGUARD_HILOS", raising=False)
    monkeypatch.delenv("FRAUDGUARD_DIAS", raising=False)
    monkeypatch.setenv("FRAUDGUARD_DIAS_POR_REGLA", por_regla)
    return llamadas


ORDEN = ["--marcar", "R14 v1", "--periodo", "réplica", "--conjunto", "hi_large"]


def test_si_se_queda_sin_memoria_repite_por_dias_y_despues_con_menos_hilos(monkeypatch):
    llamadas = simular(monkeypatch, [paso16.SIN_MEMORIA, paso16.SIN_MEMORIA, 0], None)
    assert paso16.lanzar(ORDEN) == 0
    assert llamadas == [("7", None), ("1", None), ("1", "8")]


def test_una_regla_puede_empezar_por_dias(monkeypatch):
    llamadas = simular(monkeypatch, [0], None, por_regla="R14 v1=1")
    assert paso16.lanzar(ORDEN) == 0
    assert llamadas == [("1", None)]


def test_las_demas_reglas_empiezan_por_semanas(monkeypatch):
    llamadas = simular(monkeypatch, [0], None, por_regla="R14 v1=1")
    assert paso16.lanzar(["--marcar", "R16 v1", "--periodo", "réplica", "--conjunto", "hi_large"]) == 0
    assert llamadas == [("7", None)]


def test_se_rinde_al_llegar_a_un_dia_y_dos_hilos(monkeypatch):
    llamadas = simular(monkeypatch, [paso16.SIN_MEMORIA] * 4, 8, por_regla="R14 v1=1")
    assert paso16.lanzar(ORDEN) == paso16.SIN_MEMORIA
    assert llamadas == [("1", "8"), ("1", "4"), ("1", "2")]


@pytest.mark.parametrize("codigo", [0, 1])
def test_otro_resultado_no_se_repite(monkeypatch, codigo):
    llamadas = simular(monkeypatch, [codigo], None)
    assert paso16.lanzar(ORDEN) == codigo
    assert llamadas == [("7", None)]


def test_sin_indicar_nada_entran_las_20(monkeypatch):
    monkeypatch.delenv("FRAUDGUARD_FUERA", raising=False)
    examen = paso16.paso14.reglas_del_examen("hi_large")
    assert len(examen) == 20 and "R14 v1" in examen


def test_la_que_se_deja_fuera_no_entra_y_las_demas_si(monkeypatch):
    monkeypatch.setenv("FRAUDGUARD_FUERA", "R14 v1")
    examen = paso16.paso14.reglas_del_examen("hi_large")
    assert len(examen) == 19 and "R14 v1" not in examen


def test_se_pueden_dejar_fuera_varias(monkeypatch):
    monkeypatch.setenv("FRAUDGUARD_FUERA", "R14 v1; R17 v1")
    assert not {"R14 v1", "R17 v1"} & set(paso16.paso14.reglas_del_examen("li_large"))
