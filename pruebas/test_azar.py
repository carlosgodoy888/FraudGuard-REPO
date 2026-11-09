"""Pruebas de la comparación con el azar.

Usan datos inventados: aquí no se toca ninguna etiqueta real.
Uso: uv run pytest
"""

import itertools
import math

import duckdb
import numpy as np
import pandas as pd
import pytest
from scipy.stats import hypergeom

from fraudguard.evaluacion import azar

DIAS = np.array(["2022-09-05", "2022-09-06"])


def inventar(semilla=0, cuentas=2000):
    """Transferencias inventadas con las columnas de IBM y cuentas muy desiguales en actividad."""
    rng = np.random.default_rng(semilla)
    origen = np.repeat(np.arange(cuentas), np.minimum(rng.zipf(1.8, cuentas), 300))
    n = len(origen)
    destino = np.where(rng.random(n) < 0.05, origen, rng.integers(0, cuentas, n))
    return pd.DataFrame({
        "id": rng.permutation(n) + 1,
        "fecha_hora": pd.to_datetime(DIAS[rng.integers(0, 2, n)]) + pd.to_timedelta(rng.integers(0, 1440, n), unit="min"),
        "banco_origen": "010", "cuenta_origen": [f"C{i}" for i in origen],
        "banco_destino": "010", "cuenta_destino": [f"C{i}" for i in destino],
        "formato_pago": np.where(rng.random(n) < 0.2, "ACH", "Wire"),
        "importe_usd": rng.lognormal(7, 1.5, n),
    })


@pytest.fixture
def con():
    with duckdb.connect() as conexion:
        yield conexion


def preparar(con, datos):
    con.register("transferencias", datos)
    azar.agrupar(con, "transferencias")
    return con.execute("SELECT * FROM grupos ORDER BY id").df()


def al_azar(ids, prob, semilla=1):
    """Los id que son blanqueo, con una probabilidad para cada uno."""
    ids = np.asarray(ids)
    return ids[np.random.default_rng(semilla).random(len(ids)) < prob]


# ---------- El cálculo exacto ----------

def test_un_grupo_da_lo_mismo_que_scipy():
    for aciertos in [0, 1, 3, 10, 20]:
        assert azar.p_exacta([(5000, 40, 300)], aciertos) == pytest.approx(
            hypergeom.sf(aciertos - 1, 5000, 40, 300), abs=1e-12)


def test_dos_grupos_dan_lo_mismo_que_contar_a_mano():
    grupos = [(12, 4, 5), (9, 3, 4)]

    def prob(n, positivas, marcadas, x):
        return math.comb(positivas, x) * math.comb(n - positivas, marcadas - x) / math.comb(n, marcadas)

    for aciertos in range(8):
        a_mano = sum(prob(*grupos[0], a) * prob(*grupos[1], b)
                     for a, b in itertools.product(range(5), range(4)) if a + b >= aciertos)
        assert azar.p_exacta(grupos, aciertos) == pytest.approx(a_mano, abs=1e-12)


def test_da_lo_mismo_que_sortear_senuelos():
    grupos = [(2000, 15, 120), (800, 30, 50), (5000, 5, 400)]
    rng = np.random.default_rng(0)
    sorteos = sum(rng.hypergeometric(k, n - k, m, size=400_000) for n, k, m in grupos)
    for aciertos in [3, 5, 7, 9]:
        assert azar.p_exacta(grupos, aciertos) == pytest.approx((sorteos >= aciertos).mean(), abs=0.004)


def test_al_azar_no_da_falsas_alarmas_de_mas():
    rng = np.random.default_rng(1)
    grupos = [(int(n), int(n * rng.uniform(0.001, 0.02)), int(n * rng.uniform(0.01, 0.2)))
              for n in rng.integers(200, 5000, 20)]
    sorteos = sum(rng.hypergeometric(k, n - k, m, size=2000) for n, k, m in grupos)
    p = {x: azar.p_exacta(grupos, int(x)) for x in np.unique(sorteos)}
    assert np.mean([p[x] < 0.05 for x in sorteos]) <= 0.05


# ---------- Con transferencias inventadas ----------

def test_reglas_al_azar_salen_al_nivel_del_azar(con):
    datos = inventar()
    preparar(con, datos)
    blanqueo = al_azar(datos["id"], 0.03)
    rng = np.random.default_rng(2)
    resultados = [azar.comparar(con, datos["id"][rng.random(len(datos)) < 0.05], blanqueo) for _ in range(40)]
    assert 0.85 <= np.median([r["lift"] for r in resultados]) <= 1.15
    assert sum(r["p"] < 0.05 for r in resultados) <= 4


@pytest.mark.parametrize("trampa", ["actividad", "dia"])
def test_una_trampa_del_simulador_desaparece(con, trampa):
    # El blanqueo se concentra en las cuentas de actividad media o en un día.
    # Una regla que solo mira eso parece buena sin señuelos y saca 1 con ellos.
    grupos = preparar(con, inventar())
    en_trampa = grupos["actividad"].between(3, 5) if trampa == "actividad" else grupos["dia"] == grupos["dia"].min()
    blanqueo = grupos["id"][np.random.default_rng(3).random(len(grupos)) < np.where(en_trampa, 0.10, 0.02)]
    assert azar.comparar(con, grupos["id"][en_trampa], blanqueo, agrupacion="ninguna")["lift"] > 1.5
    assert azar.comparar(con, grupos["id"][en_trampa], blanqueo)["lift"] == pytest.approx(1)


def test_una_senal_de_verdad_se_mantiene(con):
    datos = inventar()
    preparar(con, datos)
    grande = datos["importe_usd"] > datos["importe_usd"].quantile(0.8)
    blanqueo = datos["id"][np.random.default_rng(4).random(len(datos)) < np.where(grande, 0.12, 0.02)]
    r = azar.comparar(con, datos["id"][grande], blanqueo)
    assert r["lift"] > 2 and r["p"] < 1e-6


def test_los_grupos_de_actividad(con):
    # 995 cuentas que envían de 1 a 5 transferencias y 5 que envían 100 (el 0,5 % más activo)
    envios = np.repeat([1, 2, 3, 4, 5], 199).tolist() + [100] * 5
    origen = np.repeat(np.arange(len(envios)), envios)
    grupos = preparar(con, pd.DataFrame({
        "id": np.arange(len(origen)) + 1, "fecha_hora": pd.Timestamp("2022-09-05 10:00"),
        "banco_origen": "010", "cuenta_origen": [f"C{i}" for i in origen],
        "banco_destino": "020", "cuenta_destino": "D", "formato_pago": "Wire",
    }))
    cuentas = grupos.groupby("origen").agg(envios=("envios", "first"), actividad=("actividad", "first"),
                                           distintos=("actividad", "nunique"))
    assert (cuentas["distintos"] == 1).all()
    assert (cuentas.groupby("envios")["actividad"].nunique() == 1).all()  # los empates van juntos
    assert cuentas.sort_values("envios")["actividad"].is_monotonic_increasing
    ultimo = cuentas.index[cuentas["actividad"] == cuentas["actividad"].max()]
    assert set(ultimo) == {f"010/C{i}" for i in range(995, 1000)}


def test_por_dia_cuadra_con_el_total(con):
    datos = inventar()
    preparar(con, datos)
    r = azar.comparar(con, datos["id"][::7], al_azar(datos["id"], 0.03))
    assert len(r["por_dia"]) == 2
    assert sum(d["marcadas"] for d in r["por_dia"]) == r["marcadas"]
    assert sum(d["aciertos"] for d in r["por_dia"]) == r["aciertos"]


def test_solo_ach_y_quitar(con):
    datos = inventar()
    preparar(con, datos)
    blanqueo = set(al_azar(datos["id"], 0.05))
    marcadas = set(datos["id"][::3])
    ach = set(datos["id"][datos["formato_pago"] == "ACH"])
    fuera = set(sorted(blanqueo)[::2])

    r = azar.comparar(con, marcadas, blanqueo, solo_ach=True)
    assert (r["marcadas"], r["aciertos"]) == (len(marcadas & ach), len(marcadas & ach & blanqueo))
    r = azar.comparar(con, marcadas, blanqueo, quitar=fuera)
    assert (r["marcadas"], r["aciertos"]) == (len(marcadas - fuera), len((marcadas & blanqueo) - fuera))


def test_cuentas_distintas(con):
    preparar(con, pd.DataFrame({
        "id": [1, 2, 3, 4], "fecha_hora": pd.Timestamp("2022-09-05 10:00"),
        "banco_origen": "010", "cuenta_origen": ["A", "A", "B", "C"],
        "banco_destino": "010", "cuenta_destino": ["B", "C", "A", "D"], "formato_pago": "Wire",
    }))
    assert azar.comparar(con, [1, 2, 3], [1])["cuentas"] == 3  # A, B y C


# ---------- Casos límite ----------

def test_sin_nada_marcado(con):
    datos = inventar()
    preparar(con, datos)
    r = azar.comparar(con, [], al_azar(datos["id"], 0.03))
    assert (r["marcadas"], r["aciertos"], r["p"]) == (0, 0, 1.0) and math.isnan(r["lift"])


def test_sin_blanqueo(con):
    datos = inventar()
    preparar(con, datos)
    r = azar.comparar(con, datos["id"][::5], [])
    assert (r["aciertos"], r["esperados"], r["p"]) == (0, 0.0, 1.0) and math.isnan(r["lift"])


def test_todo_marcado(con):
    datos = inventar()
    preparar(con, datos)
    r = azar.comparar(con, datos["id"], al_azar(datos["id"], 0.03))
    assert r["lift"] == pytest.approx(1) and r["p"] == pytest.approx(1)


def test_repetidas_y_de_fuera_del_periodo_no_cuentan(con):
    datos = inventar()
    preparar(con, datos)
    blanqueo = al_azar(datos["id"], 0.03)
    marcadas = datos["id"][::4].to_numpy()
    limpio = azar.comparar(con, marcadas, blanqueo)
    sucio = azar.comparar(con, np.concatenate([marcadas, marcadas[:50], [-5, 10**9]]), blanqueo)
    for clave in ["marcadas", "aciertos", "esperados", "lift", "p"]:
        assert sucio[clave] == limpio[clave]


def test_no_depende_del_id_ni_del_orden(con):
    datos = inventar()
    blanqueo = set(al_azar(datos["id"], 0.03))
    marcadas = set(datos["id"][datos["importe_usd"] > 3000])
    preparar(con, datos)
    antes = azar.comparar(con, marcadas, blanqueo)

    nuevos = dict(zip(datos["id"], np.random.default_rng(5).permutation(len(datos)) + 10_000))
    with duckdb.connect() as otra:
        preparar(otra, datos.assign(id=datos["id"].map(nuevos)).sample(frac=1, random_state=6))
        despues = azar.comparar(otra, [nuevos[i] for i in marcadas], [nuevos[i] for i in blanqueo])
    for clave in ["marcadas", "aciertos", "cuentas", "por_dia"]:
        assert despues[clave] == antes[clave]
    assert despues["p"] == pytest.approx(antes["p"])


# ---------- Holm ----------

def test_holm_con_un_ejemplo_de_libro():
    # Ordenadas: 0,005 × 4 = 0,02; 0,01 × 3 = 0,03; 0,03 × 2 = 0,06; 0,04 × 1 = 0,04, que sube a 0,06
    assert azar.holm([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.03, 0.06, 0.06, 0.02])


def test_holm_nunca_baja_ni_pasa_de_uno():
    ps = np.random.default_rng(7).random(30) ** 3
    corregidas = azar.holm(ps)
    assert (corregidas >= ps).all() and (corregidas <= 1).all()
    assert azar.holm([0.02]) == pytest.approx([0.02])
