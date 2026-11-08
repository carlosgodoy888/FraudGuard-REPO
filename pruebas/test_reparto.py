"""Pruebas del paso 4: limpieza, reparto por tiempo y sello de la prueba final.

Uso: uv run pytest
"""

from pathlib import Path

import duckdb
import pytest

from fraudguard.carga import cargar

RAIZ = Path(__file__).resolve().parent.parent
PREPARADOS = RAIZ / "datos" / "preparados"
ORDEN = ["diseño", "ajuste", "prueba"]


@pytest.fixture(scope="module")
def con():
    conexion = duckdb.connect()
    yield conexion
    conexion.close()


def ruta(nombre):
    fichero = PREPARADOS / f"{nombre}.parquet"
    if not fichero.exists():
        pytest.skip(f"falta {fichero.relative_to(RAIZ)}: ejecuta antes pasos/04_limpiar_y_repartir.py")
    return f"'{fichero}'"


def limites(con, tabla, columna):
    filas = con.execute(f"SELECT periodo, min({columna}), max({columna}) FROM {tabla} GROUP BY periodo").fetchall()
    return {periodo: (desde, hasta) for periodo, desde, hasta in filas}


# ---------- ULB ----------

def test_ulb_sin_repetidas(con):
    t = ruta("ulb_limpio")
    total = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    distintas = con.execute(f"SELECT count(*) FROM (SELECT DISTINCT * EXCLUDE (id, periodo) FROM {t})").fetchone()[0]
    assert total == distintas


def test_ulb_periodos_en_orden(con):
    lim = limites(con, ruta("ulb_limpio"), "Time")
    assert set(lim) == set(ORDEN)
    for antes, despues in zip(ORDEN, ORDEN[1:]):
        assert lim[antes][1] < lim[despues][0]


def test_ulb_reparto_60_20_20(con):
    t = ruta("ulb_limpio")
    total = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    for periodo, esperado in {"diseño": 0.6, "ajuste": 0.2, "prueba": 0.2}.items():
        filas = con.execute(f"SELECT count(*) FROM {t} WHERE periodo = '{periodo}'").fetchone()[0]
        assert abs(filas / total - esperado) < 0.01


# ---------- HI-Small ----------

def test_hi_small_no_se_pierde_nada(con):
    limpio = con.execute(f"SELECT count(*) FROM {ruta('hi_small_limpio')}").fetchone()[0]
    original = con.execute(f"SELECT count(*) FROM {ruta('hi_small')}").fetchone()[0]
    assert limpio == original


def test_hi_small_periodos_en_orden(con):
    lim = limites(con, ruta("hi_small_limpio"), "fecha_hora")
    orden = ORDEN + ["cola"]
    assert set(lim) == set(orden)
    for antes, despues in zip(orden, orden[1:]):
        assert lim[antes][1] < lim[despues][0]


def test_hi_small_importe_en_dolares(con):
    t = ruta("hi_small_limpio")
    vacios, no_positivos, dolares_distintos = con.execute(f"""SELECT
        count(*) - count(importe_usd),
        sum(CAST(importe_usd <= 0 AS INT)),
        sum(CAST(moneda_pago = 'US Dollar' AND importe_usd <> importe_pagado AS INT))
        FROM {t}""").fetchone()
    assert (vacios, no_positivos, dolares_distintos) == (0, 0, 0)


# ---------- El sello de la prueba final ----------

def test_la_prueba_esta_sellada():
    ruta("hi_small_limpio")
    with pytest.raises(PermissionError):
        cargar("hi_small", "prueba")
    with pytest.raises(PermissionError):
        cargar("ulb", ["diseño", "prueba"])


def test_la_carga_da_solo_lo_que_se_pide():
    ruta("ulb_limpio")
    diseno = cargar("ulb", "diseño")
    assert set(diseno["periodo"]) == {"diseño"}
