"""Pruebas de las reglas de blanqueo.

Las comunes se aplican a todas las reglas de REGLAS, con transferencias inventadas.
Uso: uv run pytest
"""

import duckdb
import numpy as np
import pandas as pd
import pytest

import fraudguard.carga as carga
import fraudguard.etiquetas as puerta
from fraudguard.reglas import COLUMNAS, REGLAS, alertas, marcadas
from inventados import inventar, sembrar


def vista(con, datos):
    """Deja los datos en la vista transferencias; el primer día es historia y el segundo se mide."""
    con.register("datos", datos.assign(medir=datos["fecha_hora"] >= pd.Timestamp("2022-09-06")))
    con.execute("CREATE OR REPLACE VIEW transferencias AS SELECT * FROM datos")


def fijar(datos, codigo):
    """Los parámetros de la primera variante, fijados con estos datos como se haría en diseño."""
    regla = REGLAS[codigo]
    with duckdb.connect() as con:
        vista(con, datos)
        return regla.fijar(con, regla.variantes[0]) if regla.fijar else regla.variantes[0]


def ejecutar(datos, codigo, parametros):
    with duckdb.connect() as con:
        vista(con, datos)
        return alertas(con, REGLAS[codigo], parametros)


def comparable(tabla, traducir=None):
    """Las alertas como un conjunto, con los id traducidos si hace falta."""
    t = traducir or (lambda i: i)
    return {(a.momento, a.frase, tuple(a.cuentas), t(a.disparo), tuple(sorted(t(i) for i in a.justifican)))
            for a in tabla.itertuples()}


@pytest.fixture(scope="module")
def datos():
    return sembrar(inventar())


@pytest.mark.parametrize("codigo", REGLAS)
def test_las_alertas_tienen_lo_que_deben(datos, codigo):
    tabla = ejecutar(datos, codigo, fijar(datos, codigo))
    assert list(tabla.columns) == COLUMNAS
    assert len(tabla) > 0
    for a in tabla.itertuples():
        assert a.disparo in a.justifican
        assert all(c in a.frase for c in a.cuentas)
    assert (tabla["momento"] >= pd.Timestamp("2022-09-06")).all()  # solo se dispara en el periodo medido


@pytest.mark.parametrize("codigo", REGLAS)
def test_no_depende_del_id_ni_del_orden(datos, codigo):
    nuevos = dict(zip(datos["id"], np.random.default_rng(1).permutation(len(datos)) + 10_000))
    parametros = fijar(datos, codigo)
    antes = ejecutar(datos, codigo, parametros)
    despues = ejecutar(datos.assign(id=datos["id"].map(nuevos)).sample(frac=1, random_state=2), codigo, parametros)
    assert comparable(despues) == comparable(antes, nuevos.get)


@pytest.mark.parametrize("codigo", REGLAS)
def test_solo_mira_hacia_atras(datos, codigo):
    # Añadir transferencias de después no cambia las alertas de antes
    corte, parametros = pd.Timestamp("2022-09-06 12:00"), fijar(datos, codigo)
    antes = ejecutar(datos[datos["fecha_hora"] < corte], codigo, parametros)
    todas = ejecutar(datos, codigo, parametros)
    assert comparable(todas[todas["momento"] < corte]) == comparable(antes)


@pytest.mark.parametrize("codigo", REGLAS)
def test_no_necesita_las_etiquetas(datos, codigo, tmp_path, monkeypatch):
    parametros = fijar(datos, codigo)
    antes = ejecutar(datos, codigo, parametros)
    monkeypatch.setattr(puerta, "ETIQUETAS", tmp_path / "no_existe")
    assert comparable(ejecutar(datos, codigo, parametros)) == comparable(antes)


def caso(filas):
    """Transferencias hechas a mano el día 6: (hora, origen, destino, importe, moneda pagada, recibida)."""
    return pd.DataFrame([{
        "id": i + 1, "fecha_hora": pd.Timestamp("2022-09-06") + pd.Timedelta(hours=hora),
        "banco_origen": "010", "cuenta_origen": origen, "banco_destino": "010", "cuenta_destino": destino,
        "formato_pago": "Wire", "importe_usd": float(importe), "moneda_pago": pago, "moneda_recibida": recibida,
    } for i, (hora, origen, destino, importe, pago, recibida) in enumerate(filas)])


USD, EUR = "US Dollar", "Euro"
CASOS = [
    # regla, parámetros, lo que tiene que saltar y lo que, casi igual, no
    ("R01", {"horas": 24, "tolerancia": 0.1},
     [(1, "A", "B", 1000, USD, USD), (11, "B", "A", 950, USD, USD)],
     [(1, "A", "B", 1000, USD, USD), (30, "B", "A", 950, USD, USD)]),        # vuelve fuera de plazo
    ("R02", {"saltos": 5, "horas": 48, "tolerancia": 0.1},
     [(1, "A", "B", 1000, USD, USD), (2, "B", "C", 950, USD, USD), (3, "C", "A", 900, USD, USD)],
     [(1, "A", "B", 1000, USD, USD), (3, "B", "C", 950, USD, USD), (2, "C", "A", 900, USD, USD)]),  # un salto hacia atrás
    ("R03", {"horas": 6, "tolerancia": None},
     [(1, "X", "B", 1000, EUR, EUR), (3, "B", "C", 980, USD, USD)],
     [(1, "X", "B", 1000, EUR, EUR), (3, "B", "C", 980, EUR, EUR)]),        # la moneda no cambia
    ("R04", {"horas": 6, "reenvio": 0.9},
     [(1, "A", "B", 1000, USD, USD), (2, "B", "C", 950, USD, USD)],
     [(1, "A", "B", 1000, USD, USD), (2, "B", "C", 500, USD, USD)]),        # solo reenvía la mitad
    ("R05", {"horas": 24, "minimo": 5},
     [(h, f"O{h}", "B", 500, USD, USD) for h in range(1, 6)],
     [(h, f"O{h}", "B", 500, USD, USD) for h in range(1, 5)]),             # solo 4 orígenes
    ("R06", {"horas": 24, "minimo": 5},
     [(h, f"O{h}", "B", 500, USD, USD) for h in range(1, 6)],
     [(h, f"O{h}", "B", 500, USD, USD) for h in range(1, 4)]
     + [(59 + h, f"O{h}", "B", 500, USD, USD) for h in range(1, 6)]),     # 3 de los 5 ya le habían enviado
    ("R07", {"horas": 24, "minimo": 5},
     [(h, "B", f"D{h}", 500, USD, USD) for h in range(1, 6)],
     [(h, "B", f"D{h}", 500, USD, USD) for h in range(1, 5)]),             # solo 4 destinos
    ("R08", {"horas": 24, "minimo": 5},
     [(h, "B", f"D{h}", 500, USD, USD) for h in range(1, 6)],
     [(h, "B", f"D{h}", 500, USD, USD) for h in range(1, 4)]
     + [(59 + h, "B", f"D{h}", 500, USD, USD) for h in range(1, 6)]),     # 3 de los 5 ya eran destinos
    ("R09", {"horas": 72, "minimo": 3},
     [(1, "A", f"B{i}", 1000, USD, USD) for i in range(3)] + [(2 + i, f"B{i}", "C", 950, USD, USD) for i in range(3)],
     [(1, "A", f"B{i}", 1000, USD, USD) for i in range(2)] + [(2 + i, f"B{i}", "C", 950, USD, USD) for i in range(2)]),
    ("R10", {"horas": 24, "minimo": 3},
     [(1, f"O{i}", "B", 1000, USD, USD) for i in range(3)] + [(2 + i, "B", f"D{i}", 950, USD, USD) for i in range(3)],
     [(1, f"O{i}", "B", 1000, USD, USD) for i in range(3)] + [(2 + i, "B", f"D{i}", 950, USD, USD) for i in range(2)]),
    ("R11", {"horas": 6, "tolerancia": 0.1},
     [(1, "A", "B", 1000, USD, USD), (2, "B", "C", 950, USD, USD), (3, "C", "D", 920, USD, USD)],
     [(1, "A", "B", 1000, USD, USD), (2, "B", "C", 950, USD, USD), (10, "C", "D", 920, USD, USD)]),  # tarda demasiado
    ("R12", {"horas": 24, "veces": 3},
     [(1, "A", "B", 9000, USD, USD), (2, "A", "B", 9100, USD, USD), (3, "A", "B", 9200, USD, USD)],
     [(1, "A", "B", 9000, USD, USD), (2, "A", "B", 12000, USD, USD), (3, "A", "B", 9200, USD, USD)]),  # una pasa de 10.000 $
]


@pytest.mark.parametrize("codigo, parametros, salta, no_salta", CASOS)
def test_casos_hechos_a_mano(codigo, parametros, salta, no_salta):
    assert len(ejecutar(caso(salta), codigo, parametros)) == 1
    assert len(ejecutar(caso(no_salta), codigo, parametros)) == 0


@pytest.mark.parametrize("base, contexto", [("R05", "R06"), ("R07", "R08")])
def test_el_contexto_solo_quita_alertas(datos, base, contexto):
    # Para H2, las alertas con contexto tienen que ser siempre una parte de las de la regla base
    for parametros in REGLAS[base].variantes:
        assert set(ejecutar(datos, contexto, parametros)["disparo"]) <= set(ejecutar(datos, base, parametros)["disparo"])


def test_marcadas_cuenta_cada_transferencia_una_vez():
    tabla = pd.DataFrame({"disparo": [3, 5], "justifican": [[1, 3], [3, 5, 7]]})
    assert marcadas(tabla) == [1, 3, 5, 7]


def test_abrir_trae_la_historia_y_respeta_el_sello(tmp_path, monkeypatch):
    dias = pd.to_datetime(["2022-09-03", "2022-09-04", "2022-09-05", "2022-09-06", "2022-09-07"])
    pd.DataFrame({
        "id": range(1, 6), "fecha_hora": dias,
        "periodo": ["calentamiento", "calentamiento", "diseño", "diseño", "ajuste"],
    }).to_parquet(tmp_path / "hi_small_limpio.parquet")
    monkeypatch.setattr(carga, "PREPARADOS", tmp_path)
    with duckdb.connect() as con:
        carga.abrir(con, "hi_small", "diseño", memoria=1)
        filas = con.execute("SELECT id, medir FROM transferencias ORDER BY id").fetchall()
        assert filas == [(2, False), (3, True), (4, True)]
        with pytest.raises(PermissionError):
            carga.abrir(con, "hi_small", "prueba")
