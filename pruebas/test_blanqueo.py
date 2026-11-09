"""Pruebas del modelo de blanqueo (H3), con transferencias inventadas.

Uso: uv run pytest
"""

import duckdb
import numpy as np
import pandas as pd

from fraudguard import blanqueo
from inventados import inventar, sembrar


def variables(datos):
    """Las variables del segundo día; el primero es historia."""
    with duckdb.connect() as con:
        con.register("datos", datos.assign(medir=datos["fecha_hora"] >= pd.Timestamp("2022-09-06")))
        con.execute("CREATE VIEW transferencias AS SELECT * FROM datos")
        return blanqueo.variables(con)


def caso(filas):
    """Transferencias hechas a mano: (horas desde el día 6, origen, destino, importe)."""
    return pd.DataFrame([{
        "id": i + 1, "fecha_hora": pd.Timestamp("2022-09-06") + pd.Timedelta(hours=hora),
        "banco_origen": "010", "cuenta_origen": origen, "banco_destino": "010", "cuenta_destino": destino,
        "importe_usd": float(importe),
    } for i, (hora, origen, destino, importe) in enumerate(filas)])


def test_las_variables_a_mano():
    tabla = variables(caso([(0, "A", "B", 1000), (2, "A", "C", 500), (3, "A", "B", 200), (3, "A", "D", 50),
                            (4, "A", "A", 10)])).set_index("id")
    assert tabla.loc[1, ["movido", "cuentas", "relacion_nueva", "horas_desde_ultima"]].tolist() == [0, 0, 1, 72]
    assert tabla.loc[3, ["movido", "cuentas", "relacion_nueva", "horas_desde_ultima"]].tolist() == [1500, 2, 0, 1]
    # Lo del mismo minuto no cuenta como pasado
    assert tabla.loc[4, ["movido", "cuentas", "relacion_nueva"]].tolist() == [1500, 2, 1]
    assert tabla.loc[5, ["autotransferencia", "movido", "cuentas"]].tolist() == [1, 1750, 3]


def test_las_variables_solo_miran_hacia_atras():
    datos, corte = inventar(), pd.Timestamp("2022-09-06 12:00")
    antes = variables(datos[datos["fecha_hora"] < corte]).set_index("id")
    todas = variables(datos).set_index("id")
    pd.testing.assert_frame_equal(todas.loc[antes.index], antes)


def test_las_variables_no_dependen_del_id_ni_del_orden():
    datos = inventar()
    nuevos = dict(zip(datos["id"], np.random.default_rng(1).permutation(len(datos)) + 10_000))
    antes = variables(datos).assign(id=lambda t: t["id"].map(nuevos)).set_index("id").sort_index()
    despues = variables(datos.assign(id=datos["id"].map(nuevos)).sample(frac=1, random_state=2)).set_index("id")
    pd.testing.assert_frame_equal(despues, antes)


def test_los_candidatos_son_los_del_plan():
    lista = blanqueo.candidatos()
    assert len({c["nombre"] for c in lista}) == len(lista) == 11
    assert [c["opcion"] for c in lista].count("a") == 1
    assert [c["opcion"] for c in lista].count("b") == 2
    assert [c["opcion"] for c in lista].count("c") == [c["opcion"] for c in lista].count("d") == 4


def test_preparar_solo_anade_las_reglas_si_se_piden():
    tabla = variables(sembrar(inventar())).assign(R01=0, R04=1)
    assert list(blanqueo.preparar(tabla).columns) == blanqueo.VARIABLES
    assert list(blanqueo.preparar(tabla, ["R01", "R04"]).columns) == blanqueo.VARIABLES + ["R01", "R04"]
    assert (blanqueo.contar(tabla, ["R01", "R04"]) == 1).all()


def test_los_modelos_puntuan_igual_si_se_repiten():
    tabla = variables(inventar())
    y = (np.random.default_rng(0).random(len(tabla)) < 0.05).astype(int)
    X = blanqueo.preparar(tabla)
    for candidato in (blanqueo.candidatos()[1], blanqueo.candidatos()[3]):
        uno = blanqueo.puntuar(blanqueo.entrenar(candidato, X, y), X)
        otro = blanqueo.puntuar(blanqueo.entrenar(candidato, X, y), X)
        assert len(uno) == len(tabla) and np.allclose(uno, otro)


def test_marcar_usa_cada_regla_con_su_memoria(tmp_path, monkeypatch):
    import fraudguard.carga as carga
    datos = sembrar(inventar())
    datos["periodo"] = np.where(datos["fecha_hora"] < pd.Timestamp("2022-09-06"), "calentamiento", "diseño")
    datos.to_parquet(tmp_path / "hi_small_limpio.parquet")
    monkeypatch.setattr(carga, "PREPARADOS", tmp_path)
    marcas = blanqueo.marcar("hi_small", "diseño", {"R07": {"horas": 24, "minimo": 5}, "R11": {"horas": 6, "tolerancia": 0.1}})
    del_diseno = set(datos.loc[datos["periodo"] == "diseño", "id"])
    assert marcas["R07"] and marcas["R11"]
    # Lo que justifica una alerta puede venir de la historia, pero cada alerta salta en diseño
    assert marcas["R11"] <= set(datos["id"]) and marcas["R11"] & del_diseno
