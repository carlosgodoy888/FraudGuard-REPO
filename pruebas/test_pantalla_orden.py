"""Pruebas del orden de la bandeja día a día.

Con los casos que prepara el paso 18 a partir de transferencias inventadas, y con la base pequeña de la
pantalla. Lo importante: cada día la bandeja solo usa lo que ha llegado hasta ese día, y el último día sale
el orden del paso 18.

Uso: uv run pytest pruebas/test_pantalla_orden.py
"""

import hashlib
import json
import sqlite3

import pytest

from pantalla.servidor import base, datos_inventados
from test_preparar_casos import cargar_paso, lanzar
from test_trozos import dieciseis_dias


@pytest.fixture(scope="module")
def del_paso_18(tmp_path_factory):
    """La base que deja el paso 18 con los 16 días inventados de la prueba del troceo (como HI-Medium)."""
    carpeta = tmp_path_factory.mktemp("pantalla")
    dieciseis_dias(carpeta, conjunto="hi_medium")
    paso = cargar_paso()
    paso.CARPETA, paso.TEMPORAL = carpeta / "pantalla", carpeta / "temporal"
    lanzar(paso, carpeta, "--conjunto", "hi_medium")
    ruta = carpeta / "pantalla" / "hi_medium.sqlite"
    return ruta, base.preparar(ruta)


@pytest.fixture
def inventada(tmp_path):
    ruta = datos_inventados.crear(tmp_path / "inventado.sqlite")
    return ruta, base.preparar(ruta)


def clave(f):
    return (f["prioridad"], f["distintas"], f["importe"])


def test_el_ultimo_dia_sale_el_orden_del_paso_18(del_paso_18):
    ruta, info = del_paso_18
    with base.conectar(ruta) as db:
        filas = db.execute("""SELECT o.orden, c.orden AS paso_18, o.prioridad, o.distintas, o.importe, o.apartado,
                                     c.apartado AS apartado_18 FROM orden_dia o JOIN casos c ON c.id = o.caso
                              WHERE o.dia = ?""", (info["dias"][-1],)).fetchall()
    assert len(filas) > 50
    en_pantalla = {f["orden"]: clave(f) for f in filas}
    en_el_paso = {f["paso_18"]: clave(f) for f in filas}
    # En cada puesto, un caso con la misma clave de orden: como mucho cambian casos empatados entre sí
    assert en_pantalla == en_el_paso
    assert all(f["apartado"] == f["apartado_18"] for f in filas)


def test_cada_dia_solo_cuenta_lo_que_ha_llegado(del_paso_18):
    ruta, info = del_paso_18
    with base.conectar(ruta) as db:
        for dia in info["dias"]:
            esperado = {f["caso"]: (f["n"], f["desde"], f["hasta"]) for f in db.execute(
                "SELECT caso, count(*) AS n, min(momento) AS desde, max(momento) AS hasta FROM alertas WHERE dia <= ? "
                "GROUP BY caso", (dia,))}
            hay = {f["caso"]: (f["alertas"], f["desde"], f["hasta"]) for f in db.execute(
                "SELECT caso, alertas, desde, hasta FROM orden_dia WHERE dia = ?", (dia,))}
            assert hay == esperado
            puestos = sorted(f[0] for f in db.execute("SELECT orden FROM orden_dia WHERE dia = ?", (dia,)))
            assert puestos == list(range(1, len(puestos) + 1))


def test_la_prioridad_no_sabe_el_futuro(inventada):
    ruta, info = inventada
    cuenta = datos_inventados.G  # cadena el día 6 (prioridad baja) y contagio afinado el día 7 (alta)
    with base.conectar(ruta) as db:
        caso = db.execute("SELECT id FROM casos WHERE cuenta = ?", (cuenta,)).fetchone()[0]
        por_dia = {f["dia"]: f for f in db.execute("SELECT * FROM orden_dia WHERE caso = ?", (caso,))}
    assert "2022-09-05" not in por_dia
    assert por_dia["2022-09-06"]["regla"] == "R11 v1" and base.nivel(por_dia["2022-09-06"]["prioridad"]) == "baja"
    assert por_dia["2022-09-07"]["regla"] == "R13 v2" and base.nivel(por_dia["2022-09-07"]["prioridad"]) == "alta"
    assert json.loads(por_dia["2022-09-06"]["reglas"]) == ["R11 v1"]


def test_solo_lo_calcula_una_vez(inventada):
    ruta, info = inventada
    with sqlite3.connect(ruta) as db:
        db.execute("UPDATE orden_dia SET orden = -1 WHERE caso = 1")
    base.preparar(ruta)
    with sqlite3.connect(ruta) as db:
        assert db.execute("SELECT count(*) FROM orden_dia WHERE orden = -1").fetchone()[0] > 0
        # Si los casos se vuelven a preparar, se vuelve a calcular
        db.execute("UPDATE preparacion SET valor = '2026-11-25T00:00:00' WHERE clave = 'preparado'")
    base.preparar(ruta)
    with sqlite3.connect(ruta) as db:
        assert db.execute("SELECT count(*) FROM orden_dia WHERE orden = -1").fetchone()[0] == 0


def test_no_toca_las_tablas_del_paso_18(tmp_path):
    ruta = datos_inventados.crear(tmp_path / "inventado.sqlite")

    def huella():
        with sqlite3.connect(ruta) as db:
            return {t: hashlib.sha256(repr(db.execute(f"SELECT * FROM {t} ORDER BY 1, 2").fetchall()).encode()).hexdigest()
                    for t in base.TABLAS_DEL_PASO_18}

    antes = huella()
    base.preparar(ruta)
    assert huella() == antes
