"""Pruebas de cómo elige el paso 8 la variante que pasa a ajuste.

Uso: uv run pytest
"""

import importlib.util
from pathlib import Path

import pandas as pd

PASO = Path(__file__).resolve().parent.parent / "pasos" / "08_medir_reglas.py"
spec = importlib.util.spec_from_file_location("paso8", PASO)
paso8 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paso8)


def variantes(*filas):
    return pd.DataFrame(filas, columns=["parametros", "marcadas", "marcadas_dia_minimo", "lift", "lift_dia_minimo"])


def test_prefiere_la_que_supera_1_cada_dia():
    # Lo que le pasó a R10: la de más lift tenía un día con lift 0
    tabla = variantes(("inestable", 40, 38, 69.0, 0.0), ("estable", 35, 32, 67.9, 67.6), ("floja", 900, 678, 11.3, 8.9))
    elegida, estado, _ = paso8.elegir(tabla)
    assert (elegida["parametros"], estado) == ("estable", "elegida en diseño")


def test_si_ninguna_supera_1_cada_dia_pasa_la_de_mas_lift():
    # Así R00, R06 y R12 llegan a ajuste y H2 se puede comparar
    tabla = variantes(("a", 300, 250, 0.7, 0.4), ("b", 300, 250, 1.7, 0.9))
    elegida, estado, _ = paso8.elegir(tabla)
    assert (elegida["parametros"], estado) == ("b", "elegida en diseño")


def test_sin_volumen_se_descarta_en_diseno():
    tabla = variantes(("a", 7, 5, 206.0, 147.0), ("b", 9, 6, 290.0, 195.0))
    _, estado, _ = paso8.elegir(tabla)
    assert estado == "descartada en diseño"


def test_un_dia_sin_nada_que_comparar_cuenta_como_0():
    dias = [{"lift": 5.0, "marcadas": 30}, {"lift": float("nan"), "marcadas": 0}]
    assert paso8.peor(dias, "lift") == 0
    assert paso8.peor(dias, "marcadas") == 0
