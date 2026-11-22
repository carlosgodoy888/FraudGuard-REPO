"""Pruebas del paso 16: lanza el paso 14 con menos hilos de DuckDB si una regla se queda sin memoria.

Uso: uv run pytest
"""

import importlib.util
import subprocess
from pathlib import Path
from types import SimpleNamespace

import duckdb
import pytest

RAIZ = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("paso16", RAIZ / "pasos" / "16_examinar_con_menos_hilos.py")
paso16 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paso16)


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


def simular(monkeypatch, codigos, inicial):
    """Sustituye el lanzamiento de procesos y apunta con cuántos hilos se lanzó cada uno."""
    llamadas = []

    def run(orden, env):
        llamadas.append(env.get("FRAUDGUARD_HILOS"))
        return SimpleNamespace(returncode=codigos[len(llamadas) - 1])

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(paso16, "HILOS", inicial)
    monkeypatch.setattr(paso16.os, "cpu_count", lambda: 16)
    monkeypatch.delenv("FRAUDGUARD_HILOS", raising=False)
    return llamadas


ORDEN = ["--marcar", "R14 v1", "--periodo", "réplica", "--conjunto", "hi_large"]


def test_si_se_queda_sin_memoria_repite_con_la_mitad_de_hilos(monkeypatch):
    llamadas = simular(monkeypatch, [paso16.SIN_MEMORIA, paso16.SIN_MEMORIA, 0], None)
    assert paso16.lanzar(ORDEN) == 0
    assert llamadas == [None, "8", "4"]


def test_se_rinde_al_llegar_a_dos_hilos(monkeypatch):
    llamadas = simular(monkeypatch, [paso16.SIN_MEMORIA] * 4, 8)
    assert paso16.lanzar(ORDEN) == paso16.SIN_MEMORIA
    assert llamadas == ["8", "4", "2"]


@pytest.mark.parametrize("codigo", [0, 1])
def test_otro_resultado_no_se_repite(monkeypatch, codigo):
    llamadas = simular(monkeypatch, [codigo], None)
    assert paso16.lanzar(ORDEN) == codigo
    assert llamadas == [None]
