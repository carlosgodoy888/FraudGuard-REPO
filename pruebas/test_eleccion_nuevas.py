"""Pruebas de cómo elige y juzga el paso 8 las reglas nuevas de la segunda ronda.

Uso: uv run pytest
"""

import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

from fraudguard.reglas.nuevas import NORMAL, NUEVAS, POCO_VOLUMEN

RAIZ = Path(__file__).resolve().parent.parent
PASO = RAIZ / "pasos" / "08_medir_reglas.py"
spec = importlib.util.spec_from_file_location("paso8", PASO)
paso8 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paso8)


def variantes(*filas):
    return pd.DataFrame(filas, columns=["parametros", "marcadas", "marcadas_dia_minimo", "lift", "lift_dia_minimo"])


def primera_ronda():
    """El registro de verdad con solo las filas de la primera ronda, esté como esté ahora."""
    registro = pd.read_csv(RAIZ / "registro" / "reglas.csv")
    return registro[~paso8.de_la_segunda(registro)]


@pytest.fixture
def registro(tmp_path, monkeypatch):
    # Una copia, para no tocar el de verdad
    copia = tmp_path / "reglas.csv"
    primera_ronda().to_csv(copia, index=False)
    monkeypatch.setattr(paso8, "REGISTRO", copia)
    return copia


# ---------- La elección en diseño ----------

def test_r13_v2_solo_vale_si_marca_menos_del_1_por_ciento():
    # Con 100.000 transferencias, la de 1.500 marcas no vale aunque tenga más lift
    tabla = variantes(("grande", 1500, 600, 9.0, 8.0), ("buena", 800, 300, 6.0, 5.0), ("floja", 500, 200, 3.0, 2.0))
    elegida, estado, motivo, criterio = paso8.elegir_nueva(tabla, NUEVAS["R13"], 100_000)
    assert (elegida["parametros"], estado, criterio) == ("buena", "elegida en diseño", NORMAL)
    assert "2 de 3" in motivo


def test_r13_v2_se_descarta_si_ninguna_marca_menos_del_1_por_ciento():
    tabla = variantes(("a", 1500, 600, 9.0, 8.0), ("b", 2000, 900, 6.0, 5.0))
    _, estado, _, _ = paso8.elegir_nueva(tabla, NUEVAS["R13"], 100_000)
    assert estado == "descartada en diseño"


@pytest.mark.parametrize("codigo", ["R02", "R09"])
def test_las_que_marcan_poco_pasan_con_la_de_mas_lift_que_marca_algo(codigo):
    tabla = variantes(("nada", 0, 0, float("nan"), 0.0), ("poca", 7, 2, 150.0, 0.0), ("algo", 12, 5, 90.0, 40.0))
    elegida, estado, _, criterio = paso8.elegir_nueva(tabla, NUEVAS[codigo], 1_000_000)
    assert (elegida["parametros"], estado, criterio) == ("poca", "elegida en diseño", POCO_VOLUMEN)


def test_si_no_marcan_nada_se_descartan():
    tabla = variantes(("a", 0, 0, float("nan"), 0.0), ("b", 0, 0, float("nan"), 0.0))
    _, estado, _, _ = paso8.elegir_nueva(tabla, NUEVAS["R09"], 1_000_000)
    assert estado == "descartada en diseño"


def test_si_alguna_llega_a_20_cada_dia_se_elige_como_siempre():
    tabla = variantes(("poca", 7, 2, 150.0, 0.0), ("valida", 60, 25, 30.0, 20.0))
    elegida, estado, _, criterio = paso8.elegir_nueva(tabla, NUEVAS["R02"], 1_000_000)
    assert (elegida["parametros"], estado, criterio) == ("valida", "elegida en diseño", NORMAL)


@pytest.mark.parametrize("codigo", ["R14", "R06", "R16", "R10", "R17"])
def test_las_demas_se_eligen_como_en_la_primera_ronda(codigo):
    tabla = variantes(("inestable", 40, 38, 69.0, 0.0), ("estable", 35, 32, 67.9, 67.6), ("floja", 900, 678, 11.3, 8.9))
    elegida, estado, _, criterio = paso8.elegir_nueva(tabla, NUEVAS[codigo], 1_000_000)
    assert (elegida["parametros"], estado, criterio) == ("estable", "elegida en diseño", NORMAL)


# ---------- El criterio de ajuste ----------

def test_el_limite_inferior_del_ejemplo_del_pre_registro():
    # Con 5 marcas y 5 aciertos, el 48 %: unas 470 veces la proporción de blanqueo de HI-Small (1 de cada 981)
    assert paso8.limite_inferior(5, 5) == pytest.approx(0.478, abs=0.001)
    assert round(paso8.limite_inferior(5, 5) * 981, -1) == 470
    assert paso8.limite_inferior(0, 10) == 0


def test_diseno_y_ajuste_se_juntan_bien():
    # 3 marcas en diseño, las 3 blanqueo, y 4 en ajuste, 3 blanqueo; 100 y 300 de blanqueo en 100.000 cada vez
    juntos = paso8.juntar({"marcadas": 3, "aciertos": 3, "blanqueo": 100, "transferencias": 100_000},
                          {"marcadas": 4, "aciertos": 3}, 300, 100_000)
    assert (juntos["marcadas_juntas"], juntos["aciertos_juntos"]) == (7, 6)
    assert juntos["proporcion_blanqueo"] == pytest.approx(0.002)
    assert juntos["limite_inferior"] == pytest.approx(paso8.limite_inferior(6, 7))


def ajuste(*filas):
    columnas = ["criterio", "lift", "p_holm", "lift_dia_minimo", "marcadas_juntas", "limite_inferior", "proporcion_blanqueo"]
    return pd.DataFrame(filas, columns=columnas)


def test_quien_se_queda_en_ajuste():
    tabla = ajuste(
        (NORMAL, 5.0, 0.001, 3.0, 400, 0.01, 0.001),        # se queda
        (NORMAL, 5.0, 0.001, 0.0, 400, 0.01, 0.001),        # un día sin lift
        (POCO_VOLUMEN, 80.0, 0.01, 0.0, 6, 0.3, 0.001),     # se queda: aquí no se pide lift cada día
        (POCO_VOLUMEN, 80.0, 0.01, 0.0, 4, 0.3, 0.001),     # menos de 5 marcas entre diseño y ajuste
        (POCO_VOLUMEN, 80.0, 0.01, 0.0, 6, 0.005, 0.001),   # el límite inferior no llega a 10 veces
        (POCO_VOLUMEN, 80.0, 0.2, 0.0, 6, 0.3, 0.001),      # no pasa Holm
    )
    assert paso8.se_queda(tabla).tolist() == [True, False, True, False, False, False]


# ---------- El registro ----------

def test_la_version_es_la_del_pre_registro_y_la_primera_ronda_no_se_toca(registro):
    antes = pd.read_csv(registro)
    paso8.apuntar_nueva(NUEVAS["R10"], json.dumps({"horas": 24, "minimo": 3}), "elegida en diseño", "prueba")
    paso8.apuntar_nueva(NUEVAS["R02"], json.dumps({"saltos": 8, "horas": 48, "tolerancia": 0.1}), "elegida en diseño", "prueba")
    despues = pd.read_csv(registro)
    assert len(despues) == len(antes) + 2
    assert len(despues.merge(antes)) == len(antes)  # las filas de antes siguen iguales
    claves = lambda tabla: set(zip(tabla["codigo"], tabla["version"]))
    assert claves(despues) - claves(antes) == {("R10", 3), ("R02", 2)}


def test_repetir_el_diseno_sustituye_la_version_sin_medir(registro):
    paso8.apuntar_nueva(NUEVAS["R14"], json.dumps({"minimo": 3, "saca": 0.8}), "elegida en diseño", "uno")
    paso8.apuntar_nueva(NUEVAS["R14"], json.dumps({"minimo": 5, "saca": 0.9}), "elegida en diseño", "dos")
    filas = pd.read_csv(registro).query("codigo == 'R14'")
    assert len(filas) == 1 and filas.iloc[0]["motivo"] == "dos"


def test_lo_medido_en_ajuste_no_se_vuelve_a_disenar(registro):
    paso8.apuntar_nueva(NUEVAS["R14"], json.dumps({"minimo": 3, "saca": 0.8}), "se queda", "medida")
    with pytest.raises(SystemExit):
        paso8.comprobar_diseno_nueva(NUEVAS["R14"])
    with pytest.raises(SystemExit):
        paso8.pendiente_nueva(NUEVAS["R14"])


def test_r13_v2_lleva_las_fuentes_de_freeze_v1(registro, monkeypatch):
    # Aunque una de sus fuentes tuviera una versión nueva que se quedara, R13 v2 usa la de la primera ronda
    from dataclasses import replace
    falsa = replace(NUEVAS["R14"], codigo="R03", version=2)
    monkeypatch.setitem(paso8.NUEVAS, "R03", falsa)
    paso8.apuntar_nueva(falsa, json.dumps({"horas": 72, "tolerancia": 0.5}), "se queda", "prueba")
    fuentes = paso8.variantes_nueva(NUEVAS["R13"])[0]["fuentes"]
    assert fuentes == {"R01": {"horas": 24, "tolerancia": 0.25}, "R03": {"horas": 6, "tolerancia": 0.25},
                       "R08": {"horas": 72, "minimo": 5}}


# ---------- Se para antes de pedir nada ----------

@pytest.mark.parametrize("orden", [["--nueva", "R18", "--periodo", "diseño"],       # R18 no se diseña
                                   ["--nueva", "R14", "--periodo", "ajuste"],       # nada pendiente de ajuste
                                   ["--regla", "R01", "--nueva", "R14", "--periodo", "diseño"]])
def test_se_para_sin_pedir_nada(registro, monkeypatch, orden):
    def no_se_pide(*args, **kwargs):
        raise AssertionError("no debía pedir nada")
    monkeypatch.setattr(paso8, "etiquetas", no_se_pide)
    monkeypatch.setattr(paso8, "patrones", no_se_pide)
    monkeypatch.setattr(sys, "argv", ["08_medir_reglas.py", *orden])
    with pytest.raises(SystemExit):
        paso8.main()


# ---------- De punta a punta, con un HI-Small inventado ----------

def hi_small_inventado(carpeta, horas=(1, 4, 7, 10, 13, 16, 19, 22)):
    """Del 3 al 8 de septiembre: historia el 3 y el 4, diseño el 5 y el 6 y ajuste el 7 y el 8. Cada día
    lleva las formas sembradas a esas horas, con cuentas distintas para que cada día sean nuevas, y
    eso es el blanqueo."""
    import fraudguard.etiquetas as puerta
    from inventados import inventar
    from test_reglas_nuevas import sembrar

    partes = []
    for dias in range(-3, 3):
        copia = sembrar(inventar(semilla=dias + 3), horas)
        copia = copia[copia["fecha_hora"] >= pd.Timestamp("2022-09-06")].copy()
        sembradas = copia["banco_origen"] == "030"
        for lado in ("cuenta_origen", "cuenta_destino"):
            copia.loc[sembradas, lado] = copia.loc[sembradas, lado] + f"_{dias}"
        partes.append(copia.assign(fecha_hora=copia["fecha_hora"] + pd.Timedelta(days=dias)))
    datos = pd.concat(partes, ignore_index=True)
    datos["id"] = range(1, len(datos) + 1)
    datos["periodo"] = pd.cut(datos["fecha_hora"], pd.to_datetime(["2022-09-01", "2022-09-05", "2022-09-07", "2022-09-09"]),
                              right=False, labels=["calentamiento", "diseño", "ajuste"]).astype(str)
    datos["importe_pagado"] = datos["importe_recibido"] = datos["importe_usd"]
    datos.to_parquet(carpeta / "hi_small_limpio.parquet")
    pd.DataFrame({"id": datos["id"], "es_blanqueo": (datos["banco_origen"] == "030").astype(int)}).to_parquet(
        carpeta / "hi_small_etiquetas.parquet")
    datos[datos["banco_origen"] == "030"].assign(intento=1, tipologia="FAN-IN")[["intento", "tipologia", *puerta.CAMPOS]].to_parquet(
        carpeta / "hi_small_patrones.parquet")


@pytest.fixture
def ronda(tmp_path, monkeypatch, registro):
    import fraudguard.carga as carga
    import fraudguard.etiquetas as puerta
    hi_small_inventado(tmp_path)
    for modulo, nombre, valor in [(carga, "PREPARADOS", tmp_path), (puerta, "PREPARADOS", tmp_path),
                                  (puerta, "ETIQUETAS", tmp_path), (puerta, "ACCESOS", tmp_path / "accesos.csv"),
                                  (paso8, "SALIDA", tmp_path / "reglas"), (paso8, "SEGUNDA", tmp_path / "reglas" / "segunda")]:
        monkeypatch.setattr(modulo, nombre, valor)

    def lanzar(*orden):
        monkeypatch.setattr(sys, "argv", ["08_medir_reglas.py", *orden])
        paso8.main()
    return tmp_path, lanzar


def test_diseno_y_ajuste_de_una_regla_nueva(ronda):
    carpeta, lanzar = ronda
    lanzar("--nueva", "R14", "--periodo", "diseño")
    diseno = pd.read_csv(carpeta / "reglas" / "segunda" / "diseño.csv")
    assert len(diseno) == 4 and diseno["elegida"].sum() == 1 and (diseno["version"] == 1).all()
    fila = pd.read_csv(paso8.REGISTRO).query("codigo == 'R14'")
    assert len(fila) == 1 and fila.iloc[0]["estado"] == "elegida en diseño"

    lanzar("--nueva", "R14", "--periodo", "ajuste")
    ajuste = pd.read_csv(carpeta / "reglas" / "segunda" / "ajuste.csv")
    assert ajuste[["regla", "version", "criterio"]].values.tolist() == [["R14", 1, NORMAL]]
    assert pd.read_csv(paso8.REGISTRO).query("codigo == 'R14'").iloc[0]["estado"] in ("se queda", "descartada")
    # Cada petición queda apuntada, con la regla, la versión y la ronda
    accesos = pd.read_csv(carpeta / "accesos.csv")
    assert accesos["motivo"].tolist() == ["medir R14 v1 en diseño, segunda ronda"] * 2 + ["medir R14 v1 en ajuste, segunda ronda"] * 2

    # Una versión ya medida en ajuste no se repite, ni en ajuste ni en diseño
    for periodo in ("ajuste", "diseño"):
        with pytest.raises(SystemExit):
            lanzar("--nueva", "R14", "--periodo", periodo)
    assert len(pd.read_csv(carpeta / "accesos.csv")) == 4


def test_las_que_marcan_poco_se_juzgan_con_diseno_y_ajuste_juntos(ronda):
    carpeta, lanzar = ronda
    hi_small_inventado(carpeta, horas=(2,))  # un ciclo al día: no llega a 20 marcas
    lanzar("--nueva", "R02", "--periodo", "diseño")
    fila = pd.read_csv(paso8.REGISTRO).query("codigo == 'R02'")
    # La de la primera ronda sigue ahí y la nueva es la versión 2
    assert fila["version"].tolist() == [1, 2] and fila.iloc[1]["estado"] == "elegida en diseño"
    lanzar("--nueva", "R02", "--periodo", "ajuste")
    ajuste = pd.read_csv(carpeta / "reglas" / "segunda" / "ajuste.csv").iloc[0]
    assert ajuste["criterio"] == POCO_VOLUMEN
    assert ajuste["marcadas_juntas"] > ajuste["marcadas"] and 0 < ajuste["limite_inferior"] <= 1


def test_r13_v2_mide_con_sus_fuentes(ronda):
    carpeta, lanzar = ronda
    lanzar("--nueva", "R13", "--periodo", "diseño")
    diseno = pd.read_csv(carpeta / "reglas" / "segunda" / "diseño.csv")
    assert len(diseno) == 8
    assert all(set(json.loads(p)["fuentes"]) == {"R01", "R03", "R08"} for p in diseno["parametros"])
