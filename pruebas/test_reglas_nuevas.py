"""Pruebas de las reglas nuevas de la segunda ronda, con transferencias inventadas.

Las comunes son las mismas que pasan las reglas de freeze-v1 en test_reglas.py, aquí para todas
las variantes. Después, cada regla con un caso que tiene que saltar y otro, casi igual, que no.
Uso: uv run pytest
"""

import dataclasses
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pytest

import fraudguard.etiquetas as puerta
from fraudguard.reglas import COLUMNAS, REGLAS, alertas
from fraudguard.reglas.nuevas import DESDE_LO_MEDIDO, NUEVAS, TOPE
from inventados import inventar

RAIZ = Path(__file__).resolve().parent.parent
USD, EUR = "US Dollar", "Euro"

# R13 v2 parte de R01, R03 y R08 con las versiones de freeze-v1
FUENTES = {"R01": {"horas": 24, "tolerancia": 0.25}, "R03": {"horas": 6, "tolerancia": 0.25},
           "R08": {"horas": 72, "minimo": 5}}

# Formas hechas a mano para las reglas nuevas: (minuto del día 6, origen, destino, importe, moneda pagada, recibida)
FORMAS = {
    "colectora": [(10 * i, f"O{i}", "B", 500, USD, USD) for i in range(5)] + [(120, "B", "C", 2400, USD, USD)],
    "abanico de entrada": [(10 * i, f"O{i}", "B", 500, USD, USD) for i in range(6)],
    "reunión y reparto": [(5 * i, f"O{i}", "B", 1000, USD, USD) for i in range(3)]
                         + [(60 + 10 * i, "B", f"D{i}", 950, USD, USD) for i in range(3)],
    "grupo": [(0, "S1", "D1", 800, USD, USD), (30, "S1", "D2", 800, USD, USD),
              (60, "S2", "D1", 800, USD, USD), (90, "S2", "D2", 800, USD, USD)],
    "ciclo largo": [(30 * i, a, b, 1000 * 0.97 ** i, USD, USD)
                    for i, (a, b) in enumerate(zip("ABCDEF", "BCDEFA"))],
    "reparto y reunión": [(5 * i, "A", f"B{i}", 1000, USD, USD) for i in range(3)]
                         + [(60 + 10 * i, f"B{i}", "C", 950, USD, USD) for i in range(3)],
    "contagio": [(0, "X", "A", 1000, EUR, EUR), (120, "A", "B", 990, USD, USD), (240, "A", "E", 700, USD, USD)],
    "cambio de conducta": [(20 * i, "B", f"D{i}", 300, USD, USD) for i in range(6)],
}


def sembrar(datos, horas=(2, 9, 15)):
    """Añade cada forma varias veces el día 6, con cuentas nuevas para que no se mezclen."""
    filas, siguiente = [], int(datos["id"].max()) + 1
    for n, pasos in enumerate(FORMAS.values()):
        for hora in horas:
            prefijo = f"N{n}{hora}"
            for minuto, origen, destino, importe, pago, recibida in pasos:
                filas.append({
                    "id": siguiente, "fecha_hora": pd.Timestamp("2022-09-06") + pd.Timedelta(hours=hora, minutes=minuto),
                    "banco_origen": "030", "cuenta_origen": prefijo + origen,
                    "banco_destino": "030", "cuenta_destino": prefijo + destino,
                    "formato_pago": "Wire", "importe_usd": float(importe), "moneda_pago": pago, "moneda_recibida": recibida,
                })
                siguiente += 1
    return pd.concat([datos, pd.DataFrame(filas)], ignore_index=True)


def vista(con, datos):
    """Deja los datos en la vista transferencias; antes del día 6 es historia y el día 6 se mide."""
    con.register("datos", datos.assign(medir=datos["fecha_hora"] >= pd.Timestamp("2022-09-06")))
    con.execute("CREATE OR REPLACE VIEW transferencias AS SELECT * FROM datos")


def parametros(codigo, variante):
    return {**variante, "fuentes": FUENTES} if NUEVAS[codigo].fuentes else dict(variante)


def ejecutar(datos, regla, p):
    with duckdb.connect() as con:
        vista(con, datos)
        return alertas(con, regla, p)


def comparable(tabla, traducir=None):
    t = traducir or (lambda i: i)
    return {(a.momento, a.frase, tuple(a.cuentas), t(a.disparo), tuple(sorted(t(i) for i in a.justifican)))
            for a in tabla.itertuples()}


@pytest.fixture(scope="module")
def datos():
    return sembrar(inventar())


TODAS = [(c, v) for c, regla in NUEVAS.items() for v in regla.variantes]
NOMBRE = lambda x: str(x) if isinstance(x, str) else "-".join(f"{k}{v}" for k, v in x.items())


# ---------- Lo común ----------

@pytest.mark.parametrize("codigo, variante", TODAS, ids=NOMBRE)
def test_las_alertas_tienen_lo_que_deben(datos, codigo, variante):
    tabla = ejecutar(datos, NUEVAS[codigo], parametros(codigo, variante))
    assert list(tabla.columns) == COLUMNAS
    for a in tabla.itertuples():
        assert a.disparo in a.justifican
        assert all(c in a.frase for c in a.cuentas)
    assert (tabla["momento"] >= pd.Timestamp("2022-09-06")).all()


@pytest.mark.parametrize("codigo", NUEVAS)
def test_salta_con_su_forma(datos, codigo):
    regla = NUEVAS[codigo]
    assert len(ejecutar(datos, regla, parametros(codigo, regla.variantes[0]))) > 0


@pytest.mark.parametrize("codigo", NUEVAS)
def test_no_depende_del_id_ni_del_orden(datos, codigo):
    regla = NUEVAS[codigo]
    p = parametros(codigo, regla.variantes[0])
    nuevos = dict(zip(datos["id"], np.random.default_rng(1).permutation(len(datos)) + 10_000))
    antes = ejecutar(datos, regla, p)
    despues = ejecutar(datos.assign(id=datos["id"].map(nuevos)).sample(frac=1, random_state=2), regla, p)
    assert comparable(despues) == comparable(antes, nuevos.get)


@pytest.mark.parametrize("codigo, variante", TODAS, ids=NOMBRE)
def test_solo_mira_hacia_atras(datos, codigo, variante):
    # Añadir transferencias de después no cambia las alertas de antes
    corte, p = pd.Timestamp("2022-09-06 12:00"), parametros(codigo, variante)
    antes = ejecutar(datos[datos["fecha_hora"] < corte], NUEVAS[codigo], p)
    todas = ejecutar(datos, NUEVAS[codigo], p)
    assert comparable(todas[todas["momento"] < corte]) == comparable(antes)


@pytest.mark.parametrize("codigo", NUEVAS)
def test_no_necesita_saber_que_es_blanqueo(datos, codigo, tmp_path, monkeypatch):
    regla = NUEVAS[codigo]
    p = parametros(codigo, regla.variantes[0])
    antes = ejecutar(datos, regla, p)
    monkeypatch.setattr(puerta, "ETIQUETAS", tmp_path / "no_existe")
    assert comparable(ejecutar(datos, regla, p)) == comparable(antes)


def test_las_fuentes_son_las_congeladas():
    registro = pd.read_csv(RAIZ / "registro" / "reglas.csv")
    for codigo, p in FUENTES.items():
        fila = registro[(registro["codigo"] == codigo) & (registro["estado"] == "se queda")]
        assert len(fila) == 1 and json.loads(fila.iloc[0]["parametros"]) == p


# Copiado del pre-registro: versión y variantes de cada regla nueva
PRE_REGISTRO = {
    "R14": (1, {"minimo": [3, 5], "saca": [0.8, 0.9]}),
    "R06": (2, {"horas": [24, 72], "minimo": [3, 5]}),
    "R16": (1, {"horas": [24, 72], "minimo": [3, 5]}),
    "R10": (3, {"horas": [24, 72], "minimo": [3, 5]}),
    "R17": (1, {"grupo": [2, 3], "capas": [False, True]}),
    "R02": (2, {"saltos": [8], "horas": [48, 96], "tolerancia": [0.1, 0.2]}),
    "R09": (2, {"horas": [72, 120], "minimo": [3, 5]}),
    "R13": (2, {"horas": [6, 24, 48, 72], "fuentes_minimas": [1, 2]}),
    "R18": (1, {"medida": ["destinos", "importe"], "veces": [3, 5]}),
}


@pytest.mark.parametrize("codigo", PRE_REGISTRO)
def test_versiones_y_variantes_son_las_del_pre_registro(codigo):
    import itertools
    version, rejilla = PRE_REGISTRO[codigo]
    esperadas = [dict(zip(rejilla, valores)) for valores in itertools.product(*rejilla.values())]
    assert NUEVAS[codigo].version == version
    assert sorted(map(str, NUEVAS[codigo].variantes)) == sorted(map(str, esperadas))


def test_no_cambian_las_reglas_congeladas():
    # Las reglas nuevas van aparte: REGLAS sigue con las 14 de la primera ronda
    assert sorted(REGLAS) == [f"R{i:02d}" for i in range(14)]
    assert set(NUEVAS) == {"R02", "R06", "R09", "R10", "R13", "R14", "R16", "R17", "R18"}


# ---------- Casos hechos a mano ----------

def caso(filas):
    """Transferencias hechas a mano: (hora desde el inicio del día 6, origen, destino, importe, moneda pagada, recibida)."""
    return pd.DataFrame([{
        "id": i + 1, "fecha_hora": pd.Timestamp("2022-09-06") + pd.Timedelta(hours=hora),
        "banco_origen": "010", "cuenta_origen": origen, "banco_destino": "010", "cuenta_destino": destino,
        "formato_pago": "Wire", "importe_usd": float(importe), "moneda_pago": pago, "moneda_recibida": recibida,
    } for i, (hora, origen, destino, importe, pago, recibida) in enumerate(filas)])


TRES = [(1, "O1", "B", 1000, USD, USD), (2, "O2", "B", 1000, USD, USD), (3, "O3", "B", 1000, USD, USD)]
REUNION = [(1, f"O{i}", "B", 1000, USD, USD) for i in range(3)] + [(2 + i, "B", f"D{i}", 950, USD, USD) for i in range(3)]
GRUPO = [(1, "S1", "D1", 800, USD, USD), (2, "S1", "D2", 800, USD, USD), (3, "S2", "D1", 800, USD, USD),
         (4, "S2", "D2", 800, USD, USD)]
GRUPO_3 = [(1 + i + 3 * j, f"S{j}", f"D{i}", 800, USD, USD) for j in range(3) for i in range(3)]
SEGUNDA_CAPA = [(6, "D1", "E1", 700, USD, USD), (7, "D1", "E2", 700, USD, USD), (8, "D2", "E1", 700, USD, USD),
                (9, "D2", "E2", 700, USD, USD)]
CICLO_6 = [(1 + i, a, b, 1000 * 0.97 ** i, USD, USD) for i, (a, b) in enumerate(zip("ABCDEF", "BCDEFA"))]
CONTAGIO = [(1, "X", "A", 1000, EUR, EUR), (3, "A", "B", 990, USD, USD), (5, "A", "E", 700, USD, USD)]
# A hace saltar dos fuentes con el mismo envío: devuelve a B lo que le llegó (R01) y cambia de moneda (R03)
DOS_FUENTES = [(0, "B", "A", 1000, USD, USD), (1, "X", "A", 1000, EUR, EUR), (2, "A", "B", 960, USD, USD),
               (4, "A", "E", 700, USD, USD)]
# 28 días de historia en los que B paga a 2 cuentas distintas cada día, o a 1
HABITUAL = [(-24 * d + 1, "B", f"H{d}{i}", 300, USD, USD) for d in range(1, 29) for i in range(2)]
UNA_AL_DIA = [(-24 * d + 1, "B", f"H{d}", 300, USD, USD) for d in range(1, 29)]
# D1 recibe de muchas otras cuentas: con S1 y S2 llega justo a 50 contrapartes
CENTRO = [(-5 + i / 10, f"M{i}", "D1", 50, USD, USD) for i in range(TOPE - 2)]

CASOS = [
    # regla, parámetros, lo que tiene que saltar y lo que, casi igual, no
    ("R14", {"minimo": 3, "saca": 0.8},
     TRES + [(5, "B", "C", 2900, USD, USD)],
     TRES + [(5, "B", "C", 1500, USD, USD)]),                                        # solo saca la mitad
    ("R14", {"minimo": 3, "saca": 0.8},
     TRES + [(5, "B", "C", 1450, USD, USD), (6, "B", "D", 1450, USD, USD)],
     TRES + [(5, "B", "C", 1000, USD, USD), (6, "B", "D", 1000, USD, USD), (6, "B", "E", 900, USD, USD)]),  # repartido entre tres
    ("R14", {"minimo": 3, "saca": 0.8},
     TRES + [(4, "B", "X", 100, USD, USD), (4.5, "B", "Y", 100, USD, USD), (5, "B", "C", 2700, USD, USD)],  # dos pagos pequeños no la tapan
     TRES + [(4, "B", "X", 100, USD, USD), (4.5, "B", "Y", 100, USD, USD), (5, "B", "C", 2000, USD, USD)]),
    ("R14", {"minimo": 3, "saca": 0.8},
     TRES + [(5, "B", "C", 2900, USD, USD)],
     [(-60, "O1", "B", 10, USD, USD), (-61, "O2", "B", 10, USD, USD)] + TRES + [(5, "B", "C", 2900, USD, USD)]),  # 2 de 3 ya le enviaban
    ("R14", {"minimo": 3, "saca": 0.8},
     TRES + [(5, "B", "C", 2900, USD, USD)],
     TRES + [(5, "B", "C", 4000, USD, USD)]),                                        # saca más de lo que recibió
    ("R14", {"minimo": 3, "saca": 0.8},
     TRES + [(4, "B", "C", 1500, USD, USD), (8, "B", "C", 1450, USD, USD)],         # lo saca en 4 h
     TRES + [(4, "B", "C", 1500, USD, USD), (20, "B", "C", 1450, USD, USD)]),       # tarda 16 h
    ("R06", {"horas": 24, "minimo": 3},
     TRES,
     [(-60, "O1", "B", 10, USD, USD), (-61, "O2", "B", 10, USD, USD)] + TRES),       # 2 de 3 ya le enviaban
    ("R16", {"horas": 24, "minimo": 3},
     TRES,
     [(-10, "O1", "X", 10, USD, USD), (-20, "O2", "Y", 10, USD, USD)] + TRES),       # 2 de 3 también envían a otros
    ("R16", {"horas": 24, "minimo": 3},
     [(-150, "O1", "X", 10, USD, USD), (-160, "O2", "Y", 10, USD, USD)] + TRES,     # eso fue hace más de 6 días
     [(-100, "O1", "X", 10, USD, USD), (-110, "O2", "Y", 10, USD, USD)] + TRES),    # 4 días antes sí cuenta
    ("R10", {"horas": 24, "minimo": 3},
     REUNION,
     REUNION[:5]),                                                                     # solo paga a 2
    ("R10", {"horas": 24, "minimo": 3},
     REUNION,
     [(h - 30, o.replace("O", "P"), d.replace("D", "Q"), i, a, b) for h, o, d, i, a, b in REUNION] + REUNION),  # ya lo hacía el día antes
    ("R10", {"horas": 24, "minimo": 3},
     REUNION + [(0.5, f"M{i}", "B", 10, USD, USD) for i in range(TOPE - 6)],
     REUNION + [(0.5, f"M{i}", "B", 10, USD, USD) for i in range(TOPE - 5)]),        # 51 contrapartes: centro de pagos
    ("R17", {"grupo": 2, "capas": False},
     GRUPO,
     [(-50, "S1", "S2", 100, USD, USD)] + GRUPO),                                    # S1 y S2 ya se conocían
    ("R17", {"grupo": 2, "capas": False},
     GRUPO,
     [(-50, "S1", "D1", 100, USD, USD)] + GRUPO),                                    # D1 no era nuevo para S1
    ("R17", {"grupo": 2, "capas": False},
     GRUPO,
     GRUPO[:3] + [(30, "S2", "D2", 800, USD, USD)]),                                 # tardan más de 24 h
    ("R17", {"grupo": 2, "capas": False},
     CENTRO + GRUPO,
     [(-5.5, "M_extra", "D1", 50, USD, USD)] + CENTRO + GRUPO),                       # D1 pasa de 50: centro de pagos
    ("R17", {"grupo": 3, "capas": False},
     GRUPO_3,
     GRUPO_3[:-1]),                                                                    # falta una de las 9
    ("R17", {"grupo": 2, "capas": True},
     GRUPO + SEGUNDA_CAPA,
     GRUPO + [(h + 50, o, d, i, a, b) for h, o, d, i, a, b in SEGUNDA_CAPA]),         # la segunda capa llega tarde
    ("R02", {"saltos": 8, "horas": 48, "tolerancia": 0.1},
     CICLO_6,
     CICLO_6[:2] + [(10, *CICLO_6[2][1:])] + CICLO_6[3:]),                            # un salto hacia atrás
    ("R09", {"horas": 72, "minimo": 3},
     [(1, "A", f"B{i}", 1000, USD, USD) for i in range(3)] + [(2 + i, f"B{i}", "C", 950, USD, USD) for i in range(3)],
     [(1, "A", f"B{i}", 1000, USD, USD) for i in range(2)] + [(2 + i, f"B{i}", "C", 950, USD, USD) for i in range(2)]),
    ("R13", {"horas": 6, "fuentes_minimas": 1, "fuentes": FUENTES},
     CONTAGIO,
     [(-30, "A", "E", 50, USD, USD)] + CONTAGIO),                                    # a E ya le había pagado
    ("R13", {"horas": 6, "fuentes_minimas": 1, "fuentes": FUENTES},
     CONTAGIO,
     CONTAGIO[:2] + [(10, "A", "E", 700, USD, USD)]),                                # pasado el plazo
    ("R13", {"horas": 6, "fuentes_minimas": 2, "fuentes": FUENTES},
     DOS_FUENTES,
     DOS_FUENTES[1:]),                                                                 # solo salta R03
    ("R18", {"medida": "destinos", "veces": 3},
     [(1 + i, "B", f"D{i}", 300, USD, USD) for i in range(5)],
     [(1 + i, "B", f"D{i}", 300, USD, USD) for i in range(4)]),                        # 4 cuentas, por debajo del mínimo
    ("R18", {"medida": "destinos", "veces": 3},
     [(1 + i, "B", f"D{i}", 300, USD, USD) for i in range(6)],
     HABITUAL + [(1 + i, "B", f"D{i}", 300, USD, USD) for i in range(5)]),             # solía pagar a 2 al día: hacen falta 6
    ("R18", {"medida": "destinos", "veces": 3},
     UNA_AL_DIA + [(1 + i, "B", f"D{i}", 300, USD, USD) for i in range(7)],          # el ejemplo del pre-registro
     UNA_AL_DIA + [(1 + i, "B", f"D{i}", 300, USD, USD) for i in range(4)]),
    ("R18", {"medida": "importe", "veces": 3},
     [(1 + i, "B", "D", 3000, USD, USD) for i in range(4)],
     [(1 + i, "B", "D", 3000, USD, USD) for i in range(3)]),                           # 9.000 $, por debajo del mínimo
]


@pytest.mark.parametrize("codigo, p, salta, no_salta", CASOS, ids=lambda x: x if isinstance(x, str) else None)
def test_casos_hechos_a_mano(codigo, p, salta, no_salta):
    assert len(ejecutar(caso(salta), NUEVAS[codigo], p)) == 1
    assert len(ejecutar(caso(no_salta), NUEVAS[codigo], p)) == 0


# ---------- Lo propio de cada una ----------

@pytest.mark.parametrize("variante", NUEVAS["R06"].variantes, ids=NOMBRE)
def test_r06_v2_queda_entre_r05_y_r06(datos, variante):
    # Un solo filtro: quita alertas a R05, pero menos que R06 con sus dos filtros
    disparos = lambda regla: set(ejecutar(datos, regla, variante)["disparo"])
    r05, r06, r06_v2 = disparos(REGLAS["R05"]), disparos(REGLAS["R06"]), disparos(NUEVAS["R06"])
    assert r06 <= r06_v2 <= r05


@pytest.mark.parametrize("variante", NUEVAS["R16"].variantes, ids=NOMBRE)
def test_r16_solo_quita_alertas_a_r05(datos, variante):
    assert set(ejecutar(datos, NUEVAS["R16"], variante)["disparo"]) <= set(ejecutar(datos, REGLAS["R05"], variante)["disparo"])


def test_r10_v3_marca_la_primera_con_cada_cuenta():
    # O0 le envía dos veces: solo cuenta la primera
    tabla = ejecutar(caso(REUNION + [(1.5, "O0", "B", 1000, USD, USD)]), NUEVAS["R10"], {"horas": 24, "minimo": 3})
    assert len(tabla) == 1 and len(tabla.iloc[0]["justifican"]) == 6


@pytest.mark.parametrize("variante", NUEVAS["R10"].variantes, ids=NOMBRE)
def test_r10_v3_nunca_pasa_del_tope(datos, variante):
    for a in ejecutar(datos, NUEVAS["R10"], variante).itertuples():
        assert len(a.cuentas) - 1 <= TOPE
        assert len(a.justifican) <= 2 * (len(a.cuentas) - 1) + 1


def test_r02_v2_ve_ciclos_que_r02_no_veia():
    p = {"horas": 48, "tolerancia": 0.1}
    assert len(ejecutar(caso(CICLO_6), REGLAS["R02"], {**p, "saltos": 5})) == 0
    assert len(ejecutar(caso(CICLO_6), NUEVAS["R02"], {**p, "saltos": 8})) == 1


@pytest.mark.parametrize("variante", NUEVAS["R13"].variantes, ids=NOMBRE)
def test_r13_v2_solo_marca_envios_a_destinos_nuevos(datos, variante):
    primera = datos.groupby(["banco_origen", "cuenta_origen", "banco_destino", "cuenta_destino"])["fecha_hora"].transform("min")
    nuevos = set(datos.loc[datos["fecha_hora"] == primera, "id"])
    tabla = ejecutar(datos, NUEVAS["R13"], parametros("R13", variante))
    assert all(list(a.justifican) == [a.disparo] and a.disparo in nuevos for a in tabla.itertuples())


@pytest.mark.parametrize("variante", NUEVAS["R18"].variantes, ids=NOMBRE)
def test_r18_marca_los_envios_de_ese_dia_hasta_que_salta(datos, variante):
    por_id = datos.set_index("id")
    for a in ejecutar(datos, NUEVAS["R18"], variante).itertuples():
        filas = por_id.loc[list(a.justifican)]
        assert filas["cuenta_origen"].nunique() == 1
        assert (filas["fecha_hora"].dt.date == a.momento.date()).all() and (filas["fecha_hora"] <= a.momento).all()


# ---------- R14 solo calcula lo que puede tocar lo medido ----------

SIN_RECORTE = dataclasses.replace(
    NUEVAS["R14"], consulta=lambda p: NUEVAS["R14"].consulta(p).replace(f"AND {DESDE_LO_MEDIDO}", ""))


def ejecutar_desde(datos, regla, p, desde):
    with duckdb.connect() as con:
        con.register("datos", datos.assign(medir=datos["fecha_hora"] >= pd.Timestamp(desde)))
        con.execute("CREATE OR REPLACE VIEW transferencias AS SELECT * FROM datos")
        return alertas(con, regla, p)


def test_el_recorte_de_r14_esta_en_su_consulta():
    p = NUEVAS["R14"].variantes[0]
    assert DESDE_LO_MEDIDO in NUEVAS["R14"].consulta(p) and DESDE_LO_MEDIDO not in SIN_RECORTE.consulta(p)


@pytest.mark.parametrize("desde", ["2022-09-06 00:00", "2022-09-06 12:00", "2022-09-06 18:00"])
@pytest.mark.parametrize("variante", NUEVAS["R14"].variantes, ids=NOMBRE)
def test_r14_da_lo_mismo_sin_el_recorte(datos, variante, desde):
    assert comparable(ejecutar_desde(datos, NUEVAS["R14"], variante, desde)) == \
        comparable(ejecutar_desde(datos, SIN_RECORTE, variante, desde))


def colectora_dos_veces(horas_entre):
    """La forma colectora dos veces con la misma cuenta B. La segunda paga 1 h después de que empiece lo medido."""
    filas = []
    for vez, pago in enumerate([1 - horas_entre, 1]):
        filas += [(pago - 2 + i / 6, f"O{vez}{i}", "B", 500, USD, USD) for i in range(5)] + [(pago, "B", "C", 2400, USD, USD)]
    return caso(filas)


@pytest.mark.parametrize("horas_entre, salta", [(29, False), (30, False), (31, True), (32, True)])
def test_r14_con_el_recorte_en_el_limite_de_las_30_h(horas_entre, salta):
    # La primera vez, que no se mide, impide la segunda si van a 30 h o menos. Con 31 y 32 h la
    # primera queda fuera del recorte, y la segunda salta igual que sin él
    p = {"minimo": 3, "saca": 0.8}
    con_recorte = ejecutar(colectora_dos_veces(horas_entre), NUEVAS["R14"], p)
    assert comparable(con_recorte) == comparable(ejecutar(colectora_dos_veces(horas_entre), SIN_RECORTE, p))
    assert len(con_recorte) == (1 if salta else 0)

