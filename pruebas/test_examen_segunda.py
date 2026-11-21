"""Pruebas del paso 14, el examen de la segunda ronda, con datos inventados.

Uso: uv run pytest
"""

import importlib.util
import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

import fraudguard.carga as carga
import fraudguard.etiquetas as puerta
from test_eleccion_nuevas import hi_small_inventado, primera_ronda
from test_trozos import dieciseis_dias

RAIZ = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("paso14", RAIZ / "pasos" / "14_examinar_segunda_ronda.py")
paso14 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paso14)

ANTIGUAS = {"R01 v1", "R03 v1", "R04 v1", "R07 v1", "R08 v1", "R10 v2", "R11 v1", "R13 v1"}
R18 = {"R18 destinos x3", "R18 destinos x5", "R18 importe x3", "R18 importe x5"}


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    """Un registro de prueba con R14 que se queda y R13 v2 elegida en diseño, y todo lo que escribe el
    paso en una carpeta temporal."""
    registro = primera_ronda()
    nuevas = pd.DataFrame([
        {**registro.iloc[0].to_dict(), "codigo": "R14", "version": 1, "estado": "se queda",
         "parametros": json.dumps({"minimo": 3, "saca": 0.8})},
        {**registro.iloc[0].to_dict(), "codigo": "R13", "version": 2, "estado": "elegida en diseño",
         "parametros": json.dumps({"horas": 6, "fuentes_minimas": 1, "fuentes": {
             "R01": {"horas": 24, "tolerancia": 0.25}, "R03": {"horas": 6, "tolerancia": 0.25}, "R08": {"horas": 72, "minimo": 5}}})},
    ])
    pd.concat([registro, nuevas]).to_csv(tmp_path / "reglas.csv", index=False)
    for modulo, nombre, valor in [(paso14, "REGISTRO", tmp_path / "reglas.csv"), (paso14, "RAIZ", tmp_path),
                                  (paso14, "TEMPORAL", tmp_path / "temporal"), (paso14, "MARCAS", tmp_path / "marcas"),
                                  (paso14, "APARTE", False), (carga, "PREPARADOS", tmp_path),
                                  (paso14, "PREPARADOS", tmp_path), (puerta, "PREPARADOS", tmp_path),
                                  (puerta, "ETIQUETAS", tmp_path), (puerta, "ACCESOS", tmp_path / "accesos.csv")]:
        monkeypatch.setattr(modulo, nombre, valor)
    return tmp_path


def test_que_se_examina(entorno):
    li_medium = paso14.reglas_del_examen("li_medium")
    assert {n for n, (_, _, g) in li_medium.items() if g == "antiguas"} == ANTIGUAS
    assert {n for n, (_, _, g) in li_medium.items() if g == "nuevas"} == {"R14 v1"}
    assert set(paso14.reglas_del_examen("hi_large")) == ANTIGUAS | {"R14 v1"} | R18
    # Antes del ajuste, para comprobar el troceo, entran también las elegidas en diseño
    assert set(paso14.reglas_del_examen("hi_medium", pendientes=True)) == ANTIGUAS | {"R14 v1", "R13 v2"} | R18
    # Las antiguas llevan los parámetros de freeze-v1
    assert li_medium["R10 v2"][1] == {"horas": 72, "minimo": 5}


def test_h9_con_sus_escalones():
    fila = lambda regla, alertas, marcadas, lift: {"regla": regla, "alertas": alertas, "marcadas": marcadas,
                                                   "media_por_alerta": marcadas / alertas, "mediana_por_alerta": 10.0,
                                                   "lift": lift, "aciertos": 5, "marcadas_por_acierto": 10.0,
                                                   "alertas_por_dia": 3.0}
    tabla = pd.DataFrame([fila("R10 v2", 100, 150_000, 2.0), fila("R10 v3", 100, 1_500, 2.5),
                          fila("R13 v1", 50, 100_000, 2.0), fila("R13 v2", 50, 40_000, 2.5)])
    r = paso14.h9(tabla, 1_000_000, comparar_con_meta=True)
    # R10 v3: 15 por alerta y más lift que R10 v2. R13 v2: 4 % del tráfico (no cumple) pero menos de la mitad y más lift
    assert (r["R10 v3"]["escalon"], r["R13 v2"]["escalon"]) == ("cumple", "mejora clara")
    tabla.loc[tabla["regla"] == "R10 v3", ["marcadas", "media_por_alerta"]] = [3_000, 30.0]
    assert paso14.h9(tabla, 1_000_000, True)["R10 v3"]["escalon"] == "mejora clara"
    tabla.loc[tabla["regla"] == "R10 v3", "lift"] = 1.5
    assert paso14.h9(tabla, 1_000_000, True)["R10 v3"]["escalon"] == "no mejora"
    assert paso14.h9(tabla[tabla["regla"] != "R13 v2"], 1_000_000, True)["R13 v2"]["escalon"] == "sin evaluar"


def test_h11_suben_las_de_cuentas_senaladas_por_una_fuente():
    t = lambda h: pd.Timestamp("2022-09-05") + pd.Timedelta(hours=h)
    alertas = {
        "R03 v1": pd.DataFrame({"disparo": [1], "momento": [t(0)], "justifican": [[1]]}),
        # La 2 es de la misma cuenta, 5 h después: sube. La 3, 30 h después: ya no. La 4 es de otra cuenta
        "R07 v1": pd.DataFrame({"disparo": [2, 3, 4], "momento": [t(5), t(30), t(5)], "justifican": [[2], [3], [4]]}),
        "R13 v1": pd.DataFrame({"disparo": [5], "momento": [t(6)], "justifican": [[5]]}),  # R13 no cuenta
    }
    origenes = {1: "A", 2: "A", 3: "A", 4: "B", 5: "A"}
    r = paso14.h11(alertas, origenes, positivos=[2], horas=24)
    # Suben: la 2 (acierta). No suben: la 1, la 3 y la 4 (no aciertan)
    assert r["tabla"] == [[1, 0], [0, 3]]
    assert r["aciertan_las_que_suben"] == 1.0 and r["aciertan_las_demas"] == 0.0


def test_lift_por_semana():
    por_dia = [{"dia": f"2022-08-{29 + i}" if i < 3 else f"2022-09-0{i - 2}", "aciertos": 2, "esperados": 1.0} for i in range(9)]
    assert paso14.lift_por_semana(por_dia, date(2022, 8, 29)) == "2.00 2.00"


@pytest.mark.parametrize("nombre", ["R08 v1", "R13 v1", "R14 v1", "R13 v2", "R18 destinos x3"])
def test_la_comprobacion_del_troceo(entorno, nombre):
    dieciseis_dias(entorno)
    r = paso14.troceo_una(nombre)
    assert r["alertas"] > 0 and r["igual_por_semanas"] and r["igual_por_dias"]
    assert json.loads((entorno / paso14.CARPETA / "troceo" / f"{paso14.fichero(nombre)}.json").read_text()) == r


def test_la_escala_solo_mide_tiempo_y_memoria(entorno, monkeypatch):
    dieciseis_dias(entorno)
    monkeypatch.setattr(paso14, "SEMANA_DE_ESCALA", (date(2022, 9, 2), date(2022, 9, 5)))
    monkeypatch.setattr(paso14, "reglas_del_examen", lambda conjunto, pendientes=False, original=paso14.reglas_del_examen: {
        n: r for n, r in original(conjunto, pendientes).items() if n in ("R08 v1", "R14 v1")})
    r = paso14.escala("hi_medium")
    assert [f["regla"] for f in r["reglas"]] == ["R08 v1", "R14 v1"]
    assert all(set(f) == {"regla", "segundos", "memoria_gb"} for f in r["reglas"])
    assert r["transferencias_de_la_semana_mas_cargada"] > 0 and r["cabe_en_el_mac"]


def test_el_ensayo_sale_al_nivel_del_azar(entorno, monkeypatch):
    hi_small_inventado(entorno)
    prueba = entorno / "prueba_hi_small.json"
    prueba.write_text(json.dumps({"reglas": [{"regla": c.split(" ")[0], "lift": 10 - i, "congelada": True}
                                             for i, c in enumerate(sorted(ANTIGUAS))]}))
    monkeypatch.setattr(paso14, "PRUEBA_HI_SMALL", prueba)
    r = paso14.examinar(None, ensayo=True)
    assert set(r) >= {"h7_h8", "h9", "h10", "h11", "reglas"}
    assert {f["regla"] for f in r["reglas"]} == ANTIGUAS | {"R14 v1"} | R18
    # Con el blanqueo barajado, nada puede pasar después de Holm
    assert r["h7_h8"]["pasan"] == [] and r["h10"]["pasan"] == []
    accesos = pd.read_csv(entorno / "accesos.csv")
    assert set(accesos["motivo"]) == {"ensayo del paso 14, barajado"}


def test_el_examen_va_en_orden_y_congelado(entorno):
    with pytest.raises(SystemExit):
        paso14.examinar("hi_large")  # antes va LI-Medium
    with pytest.raises(PermissionError):
        paso14.examinar("li_medium")  # sin freeze-v2 no se abre nada
    assert not (entorno / "accesos.csv").exists()
