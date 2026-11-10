"""Pruebas de las piezas del paso 12 (las réplicas).

Uso: uv run pytest
"""

import importlib.util
from pathlib import Path

PASOS = Path(__file__).resolve().parent.parent / "pasos"


def cargar(nombre):
    spec = importlib.util.spec_from_file_location(nombre, PASOS / f"{nombre}.py")
    paso = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(paso)
    return paso


paso11, paso12 = cargar("11_probar_blanqueo"), cargar("12_probar_replicas")


def test_los_dos_pasos_congelan_lo_mismo():
    assert paso11.CONGELADOS == paso12.CONGELADOS and paso11.ETIQUETA_GIT == paso12.ETIQUETA_GIT


def test_kendall_de_dos_ordenes():
    assert paso12.kendall([1, 2, 3, 4], [10, 20, 30, 40])["tau"] == 1.0
    assert paso12.kendall([1, 2, 3, 4], [40, 30, 20, 10])["tau"] == -1.0


def test_h1_pide_pasar_en_las_dos_replicas_y_h5_mira_ach_en_hi_small():
    li = {"R01": {"lift": 3.0, "p_holm": 0.001}, "R04": {"lift": 2.0, "p_holm": 0.01}}
    hm = {"R01": {"lift": 4.0, "p_holm": 0.001}, "R04": {"lift": 0.9, "p_holm": 0.5}}
    hi_small = {"R01": {"ach_lift": 0.8, "ach_p_holm": 0.9}, "R04": {"ach_lift": 2.0, "ach_p_holm": 0.01}}
    r = paso12.h1_y_h5([li, hm], hi_small)
    assert r["h1"] == {"reglas": ["R01"], "cumple": True}
    # R01 pasa H1 pero dentro de ACH no supera al azar: H5 no se cumple
    assert r["h5"]["cumple"] is False and r["h5"]["reglas"]["R01"]["pasa"] is False
