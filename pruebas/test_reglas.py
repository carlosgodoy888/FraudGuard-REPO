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
    """Deja los datos en la vista transferencias; el primer día es historia y el segundo se mide.
    La entidad de cada cuenta es su nombre sin el último carácter (C120 a C129 son de C12)."""
    con.register("datos", datos.assign(medir=datos["fecha_hora"] >= pd.Timestamp("2022-09-06")))
    con.execute("CREATE OR REPLACE VIEW transferencias AS SELECT * FROM datos")
    con.execute("""
        CREATE OR REPLACE VIEW entidades AS
        SELECT DISTINCT banco || '/' || cuenta AS cuenta, banco || '/' || left(cuenta, -1) AS entidad
        FROM (SELECT banco_origen AS banco, cuenta_origen AS cuenta FROM datos
              UNION SELECT banco_destino, cuenta_destino FROM datos)
    """)


def fijar(datos, codigo):
    """Los parámetros de la primera variante, fijados con estos datos como se haría en diseño.
    Una regla con fuentes lleva los de la primera variante de cada fuente."""
    regla = REGLAS[codigo]
    with duckdb.connect() as con:
        vista(con, datos)
        parametros = regla.fijar(con, regla.variantes[0]) if regla.fijar else regla.variantes[0]
    if regla.fuentes:
        parametros = {**parametros, "fuentes": {c: fijar(datos, c) for c in regla.fuentes}}
    return parametros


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
    # R13 con R07 de fuente: X1 abre un abanico de salida en la hora 5 y después vuelve a enviar
    ("R13", {"alcance": "cuenta", "horas": 24, "fuentes": {"R07": {"horas": 24, "minimo": 5}}},
     [(h, "X1", f"D{h}", 500, USD, USD) for h in range(1, 6)] + [(8, "X1", "E", 700, USD, USD)],
     [(h, "X1", f"D{h}", 500, USD, USD) for h in range(1, 6)] + [(30, "X1", "E", 700, USD, USD)]),  # pasado el plazo
    ("R13", {"alcance": "cuenta", "horas": 24, "fuentes": {"R07": {"horas": 24, "minimo": 5}}},
     [(h, "X1", f"D{h}", 500, USD, USD) for h in range(1, 6)] + [(8, "X1", "E", 700, USD, USD)],
     [(h, "X1", f"D{h}", 500, USD, USD) for h in range(1, 5)] + [(8, "X1", "E", 700, USD, USD)]),  # ese envío es el que hace saltar a R07
    ("R13", {"alcance": "entidad", "horas": 24, "fuentes": {"R07": {"horas": 24, "minimo": 5}}},
     [(h, "X1", f"D{h}", 500, USD, USD) for h in range(1, 6)] + [(8, "X2", "E", 700, USD, USD)],
     [(h, "X1", f"D{h}", 500, USD, USD) for h in range(1, 6)] + [(8, "Y2", "E", 700, USD, USD)]),  # otra entidad
]


@pytest.mark.parametrize("codigo, parametros, salta, no_salta", CASOS)
def test_casos_hechos_a_mano(codigo, parametros, salta, no_salta):
    assert len(ejecutar(caso(salta), codigo, parametros)) == 1
    assert len(ejecutar(caso(no_salta), codigo, parametros)) == 0


def test_el_contagio_por_cuenta_no_ve_las_otras_cuentas_de_la_entidad():
    filas = [(h, "X1", f"D{h}", 500, USD, USD) for h in range(1, 6)] + [(8, "X2", "E", 700, USD, USD)]
    parametros = {"alcance": "cuenta", "horas": 24, "fuentes": {"R07": {"horas": 24, "minimo": 5}}}
    assert ejecutar(caso(filas), "R13", parametros).empty


def test_el_contagio_solo_marca_el_envio(datos):
    # Lo que justificó la alerta de la fuente ya lo cuenta la fuente
    tabla = ejecutar(datos, "R13", fijar(datos, "R13"))
    assert all(list(a.justifican) == [a.disparo] for a in tabla.itertuples())


@pytest.mark.parametrize("base, contexto", [("R05", "R06"), ("R07", "R08")])
def test_el_contexto_solo_quita_alertas(datos, base, contexto):
    # Para H2, las alertas con contexto tienen que ser siempre una parte de las de la regla base
    for parametros in REGLAS[base].variantes:
        assert set(ejecutar(datos, contexto, parametros)["disparo"]) <= set(ejecutar(datos, base, parametros)["disparo"])


def test_marcadas_cuenta_cada_transferencia_una_vez():
    tabla = pd.DataFrame({"disparo": [3, 5], "justifican": [[1, 3], [3, 5, 7]]})
    assert marcadas(tabla) == [1, 3, 5, 7]


def test_abrir_cruza_las_entidades_con_el_banco_como_numero(tmp_path, monkeypatch):
    pd.DataFrame({
        "id": [1], "fecha_hora": pd.to_datetime(["2022-09-05"]), "periodo": ["diseño"],
        "banco_origen": ["010"], "cuenta_origen": ["A"], "banco_destino": ["0020"], "cuenta_destino": ["B"],
    }).to_parquet(tmp_path / "hi_small_limpio.parquet")
    pd.DataFrame({"id_banco": ["10", "20"], "cuenta": ["A", "B"], "id_entidad": ["E1", "E2"]}).to_parquet(
        tmp_path / "hi_small_cuentas.parquet")
    monkeypatch.setattr(carga, "PREPARADOS", tmp_path)
    with duckdb.connect() as con:
        carga.abrir(con, "hi_small", "diseño")
        assert con.execute("SELECT * FROM entidades ORDER BY cuenta").fetchall() == [("0020/B", "E2"), ("010/A", "E1")]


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
