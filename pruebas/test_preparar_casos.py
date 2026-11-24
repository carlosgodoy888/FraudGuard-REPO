"""Prueba del paso 18, con transferencias inventadas.

Uso: uv run pytest
"""

import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

import fraudguard.carga as carga
from test_trozos import dieciseis_dias

PASO = Path(__file__).resolve().parent.parent / "pasos" / "18_preparar_casos.py"


def cargar_paso():
    spec = importlib.util.spec_from_file_location("paso18", PASO)
    paso = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(paso)
    return paso


def lanzar(paso, carpeta, *argumentos):
    viejos = carga.PREPARADOS, sys.argv
    carga.PREPARADOS, sys.argv = carpeta, ["paso18", *argumentos]
    try:
        paso.main()
    finally:
        carga.PREPARADOS, sys.argv = viejos


@pytest.fixture(scope="module")
def preparado(tmp_path_factory):
    """Los 16 días inventados de la prueba del troceo: como HI-Medium (4 de historia y 12 de réplica) y
    repartidos como HI-Small (días 9 y 10 de prueba)."""
    carpeta = tmp_path_factory.mktemp("pantalla")
    dieciseis_dias(carpeta, conjunto="hi_medium")
    datos = dieciseis_dias(carpeta, conjunto="hi_small")
    cortes = pd.to_datetime(["2022-09-05", "2022-09-07", "2022-09-09", "2022-09-11"])
    nombres = ["calentamiento", "diseño", "ajuste", "prueba", "cola"]
    datos["periodo"] = [nombres[cortes.searchsorted(f, side="right")] for f in datos["fecha_hora"]]
    datos.to_parquet(carpeta / "hi_small_limpio.parquet")
    paso = cargar_paso()
    paso.CARPETA, paso.TEMPORAL = carpeta / "pantalla", carpeta / "temporal"
    lanzar(paso, carpeta)
    lanzar(paso, carpeta, "--conjunto", "hi_medium")
    return paso, carpeta


def leer(base, consulta):
    with sqlite3.connect(base) as db:
        return pd.read_sql_query(consulta, db)


@pytest.fixture(params=["hi_small", "hi_medium"])
def base(preparado, request):
    return preparado[1] / "pantalla" / f"{request.param}.sqlite"


def test_las_12_reglas_con_su_estado(base):
    reglas = leer(base, "SELECT * FROM reglas")
    assert len(reglas) == 12
    assert (reglas["estado"] == "aprobada").sum() == 9
    observacion = reglas[reglas["estado"] == "en observación"]
    assert set(observacion["nombre"]) == {"R14 v1", "R09 v2", "R02 v2"}
    assert observacion["motivo"].notna().all()
    # Las aprobadas llevan lo que marcaron y acertaron en HI-Large
    assert reglas.loc[reglas["estado"] == "aprobada", "aciertos_examen"].gt(0).all()


def test_cada_alerta_va_al_caso_de_la_cuenta_de_su_frase(base):
    alertas = leer(base, "SELECT a.*, c.cuenta FROM alertas a JOIN casos c ON a.caso = c.id")
    assert len(alertas) > 0 and alertas["regla"].nunique() >= 6
    for a in alertas.itertuples():
        assert a.cuenta in json.loads(a.cuentas)
        assert a.frase.find(a.cuenta) >= 0


def test_solo_los_dias_que_se_ensenan(preparado):
    _, carpeta = preparado
    pequeno = leer(carpeta / "pantalla" / "hi_small.sqlite", "SELECT DISTINCT dia FROM alertas")
    assert set(pequeno["dia"]) <= {"2022-09-09", "2022-09-10"}
    mediano = leer(carpeta / "pantalla" / "hi_medium.sqlite", "SELECT DISTINCT dia FROM alertas")
    assert set(mediano["dia"]) <= {f"2022-09-{d:02d}" for d in range(5, 17)} and len(mediano) > 2


def test_la_bandeja_la_ordenan_las_aprobadas(base):
    casos = leer(base, "SELECT * FROM casos ORDER BY orden")
    alertas = leer(base, "SELECT caso, estado_regla, fiabilidad FROM alertas")
    bandeja = casos[casos["apartado"] == "bandeja"]
    observacion = casos[casos["apartado"] == "observación"]
    assert bandeja["prioridad"].notna().all() and observacion["prioridad"].isna().all()
    # Primero la bandeja, de más a menos fiable, y al final los casos solo con reglas en observación
    assert list(casos["apartado"]) == ["bandeja"] * len(bandeja) + ["observación"] * len(observacion)
    assert bandeja["prioridad"].is_monotonic_decreasing
    # La prioridad de cada caso es la de su mejor regla aprobada
    mejores = alertas[alertas["estado_regla"] == "aprobada"].groupby("caso")["fiabilidad"].max()
    assert (bandeja.set_index("id")["prioridad"] - mejores.reindex(bandeja["id"])).abs().max() < 1e-12
    # Un caso solo con reglas en observación no tiene ninguna aprobada
    assert not alertas[alertas["caso"].isin(observacion["id"])]["estado_regla"].eq("aprobada").any()


def test_cada_alerta_trae_sus_transferencias_y_cada_caso_su_perfil(base):
    enlaces = leer(base, "SELECT * FROM alerta_transferencias")
    transferencias = leer(base, "SELECT id FROM transferencias")
    alertas = leer(base, "SELECT id FROM alertas")
    assert set(enlaces["transferencia"]) <= set(transferencias["id"])
    assert set(enlaces.loc[enlaces["papel"] == "dispara", "alerta"]) == set(alertas["id"])
    casos = leer(base, "SELECT cuenta FROM casos")
    perfiles = leer(base, "SELECT * FROM perfiles")
    assert set(perfiles["cuenta"]) == set(casos["cuenta"])
    assert perfiles["dias_de_historia"].between(1, 7).all()


def test_el_perfil_es_de_la_semana_anterior_a_la_primera_alerta(preparado):
    _, carpeta = preparado
    perfil = leer(carpeta / "pantalla" / "hi_medium.sqlite",
                  "SELECT substr(c.desde, 1, 10) AS dia, p.dias_de_historia FROM casos c JOIN perfiles p USING (cuenta)")
    # Los datos empiezan el 1 de septiembre: el día 5 hay 4 días detrás, y del 8 en adelante, los 7
    assert perfil.loc[perfil["dia"] == "2022-09-05", "dias_de_historia"].eq(4).all()
    assert perfil.loc[perfil["dia"] >= "2022-09-08", "dias_de_historia"].eq(7).all()


def test_no_hay_etiquetas_en_ningun_sitio(base):
    columnas = leer(base, "SELECT m.name AS tabla, p.name AS columna FROM sqlite_master m, pragma_table_info(m.name) p "
                          "WHERE m.type = 'table'")
    assert not columnas["columna"].str.contains("blanqueo|etiqueta|laundering|patron_real", case=False).any()
    assert "fraudguard.etiquetas" not in PASO.read_text(encoding="utf-8")


def test_no_borra_el_trabajo_de_la_pantalla_sin_rehacer(preparado):
    paso, carpeta = preparado
    base = carpeta / "pantalla" / "hi_small.sqlite"
    antes = base.stat().st_mtime_ns
    with pytest.raises(SystemExit):
        lanzar(paso, carpeta)
    assert base.stat().st_mtime_ns == antes


def test_hi_large_no_se_puede_ensenar(preparado):
    paso, carpeta = preparado
    with pytest.raises(SystemExit, match="HI-Large no"):
        lanzar(paso, carpeta, "--conjunto", "hi_large")
    with pytest.raises(SystemExit, match="desconocido"):
        lanzar(paso, carpeta, "--conjunto", "li_small")
