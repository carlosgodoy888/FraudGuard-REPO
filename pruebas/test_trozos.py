"""Pruebas del examen por trozos: abrir por trozos de pocos días da las mismas alertas que de una vez.

Con transferencias inventadas de 16 días y trozos de 1 día y de 7, los del examen, para que haya historia que no
cabe en el trozo, y con las reglas del examen: las 8 de freeze-v1 y las nuevas.
Uso: uv run pytest
"""

import json
from pathlib import Path

import duckdb
import pandas as pd
import pytest

import fraudguard.carga as carga
from fraudguard.carga import trozos as t
from fraudguard.reglas import REGLAS, alertas
from fraudguard.reglas.nuevas import NUEVAS
from inventados import inventar, sembrar as sembrar_antiguas
from test_reglas_nuevas import FUENTES, sembrar as sembrar_nuevas

RAIZ = Path(__file__).resolve().parent.parent
DIAS = pd.date_range("2022-09-01", "2022-09-16")


def congeladas():
    """Las 8 reglas de freeze-v1 con sus parámetros, del registro."""
    registro = pd.read_csv(RAIZ / "registro" / "reglas.csv").sort_values(["codigo", "version"])
    quedan = registro[registro["estado"] == "se queda"].groupby("codigo").head(1)
    return {f["codigo"]: json.loads(f["parametros"]) for _, f in quedan.iterrows()}


REGLAS_DEL_EXAMEN = [(REGLAS[c], p) for c, p in congeladas().items()] + [
    (regla, {**v, "fuentes": FUENTES} if regla.fuentes else v)
    for regla in NUEVAS.values() for v in regla.variantes[:1]] + [(NUEVAS["R18"], {"medida": "importe", "veces": 3})]


def dieciseis_dias(carpeta, conjunto="hi_medium"):
    """16 días: los 4 primeros de historia y los demás, la réplica. Cada día con las formas sembradas
    de las dos rondas, con cuentas propias de ese día, y el ruido de siempre."""
    partes = []
    for n, dia in enumerate(DIAS):
        copia = sembrar_nuevas(sembrar_antiguas(inventar(semilla=n, cuentas=1000)))
        copia = copia[copia["fecha_hora"] >= pd.Timestamp("2022-09-06")].copy()
        sembradas = copia["banco_origen"] != "010"
        for lado in ("cuenta_origen", "cuenta_destino"):
            copia.loc[sembradas, lado] = copia.loc[sembradas, lado] + f"_{n}"
        partes.append(copia.assign(fecha_hora=copia["fecha_hora"] + (dia - pd.Timestamp("2022-09-06"))))
    # Una cuenta que paga a las mismas 6 cuentas el día 1 y el día 15: el día 15 no son nuevas, aunque
    # el día 1 quede fuera de la historia de un trozo
    viejos = pd.DataFrame([{
        "fecha_hora": dia + pd.Timedelta(hours=10, minutes=i), "banco_origen": "040", "cuenta_origen": "B",
        "banco_destino": "040", "cuenta_destino": f"D{i}", "formato_pago": "Wire", "importe_usd": 500.0,
        "moneda_pago": "US Dollar", "moneda_recibida": "US Dollar",
    } for dia in (DIAS[0], DIAS[14]) for i in range(6)])
    # Y otra que pagó a 6 cuentas el 28 de agosto, antes de la historia que mira R08 sin trocear, y otra
    # vez el 6 de septiembre: sin trocear, ese día son nuevas, y por trozos tienen que seguir siéndolo
    antiguos = viejos[viejos["fecha_hora"] < DIAS[1]].assign(cuenta_origen="A")
    viejos = pd.concat([viejos,
                        antiguos.assign(fecha_hora=antiguos["fecha_hora"] - pd.Timedelta(days=4)),   # 28/8
                        antiguos.assign(fecha_hora=antiguos["fecha_hora"] + pd.Timedelta(days=5))],  # 6/9
                       ignore_index=True)
    datos = pd.concat([*partes, viejos], ignore_index=True).sort_values("fecha_hora", kind="stable")
    datos["id"] = range(1, len(datos) + 1)
    datos["periodo"] = ["calentamiento" if f < pd.Timestamp("2022-09-05") else "réplica" for f in datos["fecha_hora"]]
    datos.to_parquet(carpeta / f"{conjunto}_limpio.parquet")
    return datos


@pytest.fixture(scope="module")
def carpeta(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("trozos")
    dieciseis_dias(carpeta)
    return carpeta


def comparable(tabla):
    return {(a.momento, a.frase, a.disparo, tuple(sorted(a.justifican))) for a in tabla.itertuples()}


@pytest.mark.parametrize("regla, p", REGLAS_DEL_EXAMEN, ids=lambda x: getattr(x, "codigo", None))
@pytest.mark.parametrize("dias", [1, 7])
def test_por_trozos_sale_lo_mismo(carpeta, monkeypatch, regla, p, dias):
    monkeypatch.setattr(carga, "PREPARADOS", carpeta)
    with duckdb.connect() as con:
        carga.abrir(con, "hi_medium", "réplica", regla.memoria, abrir_prueba=True)
        entera = alertas(con, regla, p)
        primeras = t.primeras(con, "hi_medium", "réplica", regla.memoria, carpeta / f"primeras_{regla.memoria}.parquet",
                              abrir_prueba=True)
        partes = []
        for desde, hasta in t.trozos(con, "hi_medium", "réplica", dias, abrir_prueba=True):
            t.abrir_trozo(con, "hi_medium", "réplica", desde, hasta, regla.memoria, primeras, abrir_prueba=True)
            partes.append(alertas(con, regla, p))
    assert len(entera) > 0
    assert comparable(pd.concat(partes)) == comparable(entera)


def test_sin_las_primeras_de_cada_pareja_no_saldria_lo_mismo(carpeta, monkeypatch, tmp_path):
    # Lo que es nuevo para una cuenta depende de toda la historia: sin esas filas, R08 cambia
    monkeypatch.setattr(carga, "PREPARADOS", carpeta)
    regla, p = REGLAS["R08"], congeladas()["R08"]
    vacio = tmp_path / "vacio.parquet"
    with duckdb.connect() as con:
        carga.abrir(con, "hi_medium", "réplica", regla.memoria, abrir_prueba=True)
        entera = alertas(con, regla, p)
        con.execute(f"COPY (SELECT * FROM '{carpeta / 'hi_medium_limpio.parquet'}' LIMIT 0) TO '{vacio}' (FORMAT parquet)")
        partes = []
        for desde, hasta in t.trozos(con, "hi_medium", "réplica", 1, abrir_prueba=True):
            t.abrir_trozo(con, "hi_medium", "réplica", desde, hasta, regla.memoria, vacio, abrir_prueba=True)
            partes.append(alertas(con, regla, p))
    assert comparable(pd.concat(partes)) != comparable(entera)


def test_los_trozos_respetan_el_sello(carpeta, monkeypatch):
    monkeypatch.setattr(carga, "PREPARADOS", carpeta)
    with duckdb.connect() as con, pytest.raises(PermissionError):
        t.trozos(con, "hi_medium", "réplica", 7)
