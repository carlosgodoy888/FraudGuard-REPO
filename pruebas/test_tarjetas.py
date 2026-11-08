"""Pruebas del modelo de tarjetas y de las métricas.

Usan datos inventados: aquí no se toca ninguna etiqueta real.
Uso: uv run pytest
"""

import json
import os
import subprocess

import numpy as np
import pandas as pd
import pytest

from fraudguard import tarjetas
from fraudguard.evaluacion import (aciertos_en_k, comprobar_congelacion, diferencia,
                                   exhaustividad_en_k, intervalo, pr_auc, precision_en_k)


@pytest.fixture(scope="module")
def inventados():
    # Compras inventadas con las mismas columnas que la ULB y un 2 % de fraude
    azar = np.random.default_rng(0)
    n = 3000
    datos = pd.DataFrame(azar.normal(size=(n, 28)), columns=[f"V{i}" for i in range(1, 29)])
    datos["Amount"] = azar.exponential(50, n)
    datos["id"], datos["Time"], datos["periodo"] = np.arange(n), np.arange(n), "diseño"
    y = (datos["V1"] + datos["V2"] + azar.normal(scale=0.5, size=n) > 2.8).astype(int).to_numpy()
    return datos, y


def candidato(nombre):
    return next(c for c in tarjetas.candidatos() if c["nombre"] == nombre)


# ---------- Lo que ve el modelo ----------

def test_el_modelo_no_ve_ni_id_ni_tiempo(inventados):
    datos, _ = inventados
    X = tarjetas.preparar(datos)
    assert list(X.columns) == tarjetas.VARIABLES
    assert len(tarjetas.VARIABLES) == 29
    assert not {"id", "Time", "periodo", "es_fraude", "Class"} & set(X.columns)


def test_la_lista_de_candidatos_esta_cerrada():
    lista = tarjetas.candidatos()
    familias = pd.Series([c["familia"] for c in lista]).value_counts().to_dict()
    assert familias == {"suelo": 1, "logistica": 6, "xgboost": 6}
    assert len({c["nombre"] for c in lista}) == 13


# ---------- Entrenar, puntuar y explicar ----------

@pytest.mark.parametrize("nombre", ["logistica_C0.1_compensada", "xgboost_prof3_peso_raiz"])
def test_mismo_modelo_misma_puntuacion(inventados, nombre):
    datos, y = inventados
    X = tarjetas.preparar(datos)
    a = tarjetas.puntuar(tarjetas.entrenar(candidato(nombre), X, y), X)
    b = tarjetas.puntuar(tarjetas.entrenar(candidato(nombre), X, y), X)
    assert np.array_equal(a, b)


@pytest.mark.parametrize("nombre", ["logistica_C1_sin_compensar", "xgboost_prof6_peso_proporcion"])
def test_shap_suma_la_puntuacion(inventados, nombre):
    datos, y = inventados
    X = tarjetas.preparar(datos)
    modelos = tarjetas.entrenar(candidato(nombre), X, y)
    e = tarjetas.explicar(modelos, X.iloc[:200], X)
    assert np.allclose(e.values.sum(axis=1) + e.base_values, tarjetas.margen(modelos, X.iloc[:200]), atol=1e-4)


def test_el_suelo_no_aprende(inventados):
    datos, y = inventados
    X = tarjetas.preparar(datos)
    puntos = tarjetas.puntuar(tarjetas.entrenar(candidato("suelo"), X, y), X)
    assert len(set(puntos)) == 1
    assert pr_auc(y, puntos) == pytest.approx(y.mean())


# ---------- Métricas ----------

def test_metricas_en_un_caso_hecho_a_mano():
    y = np.array([1, 0, 1, 0, 0, 0, 0, 0, 0, 1])
    puntos = np.array([.9, .8, .7, .6, .5, .4, .3, .2, .1, .0])
    assert aciertos_en_k(y, puntos, 3) == 2
    assert precision_en_k(y, puntos, 3) == pytest.approx(2 / 3)
    assert exhaustividad_en_k(y, puntos, 3) == pytest.approx(2 / 3)
    assert pr_auc(y, y) == 1


def test_los_empates_cuentan_de_media():
    # Si todo empata, en las k primeras sale la proporción de fraude, sin depender del orden
    y = np.array([1, 0, 0, 0] * 25)
    assert precision_en_k(y, np.zeros(100), 10) == pytest.approx(0.25)


def test_el_intervalo_se_puede_repetir(inventados):
    _, y = inventados
    puntos = np.random.default_rng(1).random(len(y)) + y
    a, b = intervalo(y, puntos, pr_auc, n=200), intervalo(y, puntos, pr_auc, n=200)
    assert a == b and a[1] <= a[0] <= a[2]


def test_un_modelo_contra_si_mismo_no_saca_nada(inventados):
    _, y = inventados
    puntos = np.random.default_rng(2).random(len(y))
    assert diferencia(y, puntos, puntos, pr_auc, n=100) == (0, 0, 0)


# ---------- El cerrojo de la prueba final ----------

def git(carpeta, *orden):
    entorno = {**os.environ, "GIT_AUTHOR_NAME": "prueba", "GIT_AUTHOR_EMAIL": "prueba@ejemplo.es",
               "GIT_COMMITTER_NAME": "prueba", "GIT_COMMITTER_EMAIL": "prueba@ejemplo.es"}
    subprocess.run(["git", *orden], cwd=carpeta, env=entorno, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    # Un repositorio de mentira con una elección y un fichero de código
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "modelo.py").write_text("PROFUNDIDAD = 3\n")
    (tmp_path / "eleccion.json").write_text(json.dumps({"elegido": "x"}))
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "elijo")
    return tmp_path


def abrir(repo):
    return comprobar_congelacion(repo, "v1", "eleccion.json", ["src"], "prueba.json")


def test_sin_etiqueta_no_se_abre(repo):
    with pytest.raises(PermissionError, match="Falta la etiqueta"):
        abrir(repo)


def test_con_etiqueta_se_abre(repo):
    git(repo, "tag", "v1")
    assert len(abrir(repo)) == 40


def test_si_cambia_la_eleccion_no_se_abre(repo):
    git(repo, "tag", "v1")
    (repo / "eleccion.json").write_text(json.dumps({"elegido": "otro"}))
    with pytest.raises(PermissionError, match="no es el que se congeló"):
        abrir(repo)


@pytest.mark.parametrize("subir", [False, True])
def test_si_cambia_el_modelo_no_se_abre(repo, subir):
    git(repo, "tag", "v1")
    (repo / "src" / "modelo.py").write_text("PROFUNDIDAD = 6\n")
    if subir:
        git(repo, "commit", "-qam", "toco el modelo")
    with pytest.raises(PermissionError, match="ha cambiado"):
        abrir(repo)


def test_un_fichero_nuevo_en_el_modelo_tambien_cuenta(repo):
    git(repo, "tag", "v1")
    (repo / "src" / "otro.py").write_text("")
    with pytest.raises(PermissionError, match="ha cambiado"):
        abrir(repo)


def test_la_prueba_solo_se_abre_una_vez(repo):
    git(repo, "tag", "v1")
    (repo / "prueba.json").write_text("{}")
    with pytest.raises(PermissionError, match="ya se abrió"):
        abrir(repo)
