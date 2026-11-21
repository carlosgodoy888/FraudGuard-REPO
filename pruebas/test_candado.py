"""Pruebas del candado de las etiquetas.

Uso: uv run pytest
"""

import ast
from pathlib import Path

import duckdb
import pytest
from importlinter.cli import lint_imports

import fraudguard.etiquetas as puerta
from fraudguard.carga import cargar

RAIZ = Path(__file__).resolve().parent.parent
PREPARADOS = RAIZ / "datos" / "preparados"

COLUMNAS_DE_ETIQUETA = {"es_fraude", "es_blanqueo", "Class", "Is Laundering", "intento", "tipologia"}

# Qué ficheros pueden nombrar cada cosa
PERMITIDOS = {
    "etiquetas": {"src/fraudguard/etiquetas/__init__.py", "pasos/02_pasar_a_parquet.py"},
    "patrones": {"src/fraudguard/etiquetas/__init__.py", "pasos/02_pasar_a_parquet.py"},
    "originales": {"pasos/01_registrar_datos.py", "pasos/02_pasar_a_parquet.py"},
}


@pytest.fixture(autouse=True)
def accesos_aparte(tmp_path, monkeypatch):
    # Las pruebas apuntan sus accesos en un fichero temporal, no en el registro de verdad
    monkeypatch.setattr(puerta, "ACCESOS", tmp_path / "accesos.csv")


def ruta(nombre):
    fichero = PREPARADOS / f"{nombre}.parquet"
    if not fichero.exists():
        pytest.skip(f"falta {fichero.relative_to(RAIZ)}: ejecuta antes los pasos 2 y 4")
    return f"'{fichero}'"


def textos(fichero):
    """Los textos que aparecen en el código, sin contar los docstrings."""
    arbol = ast.parse(fichero.read_text(encoding="utf-8"))
    docstrings = {
        id(nodo.body[0].value) for nodo in ast.walk(arbol)
        if isinstance(nodo, (ast.Module, ast.FunctionDef, ast.ClassDef)) and ast.get_docstring(nodo)
    }
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) and id(nodo) not in docstrings:
            yield nodo.value


# ---------- El código ----------

def test_las_reglas_no_importan_las_etiquetas():
    assert lint_imports(no_cache=True) == 0


@pytest.mark.parametrize("palabra", PERMITIDOS)
def test_solo_quien_debe_nombra_cada_carpeta(palabra):
    ficheros = [*(RAIZ / "src").rglob("*.py"), *(RAIZ / "pasos").glob("*.py")]
    culpables = {
        str(f.relative_to(RAIZ)) for f in ficheros
        if any(palabra in texto for texto in textos(f))
    }
    assert culpables <= PERMITIDOS[palabra]


# ---------- Los datos ----------

@pytest.mark.parametrize("fichero", [
    "ulb", "ulb_limpio",
    *(f"{c}{parte}" for c in ("hi_small", "li_small", "hi_medium", "li_medium", "hi_large", "li_large")
      for parte in ("", "_limpio", "_cuentas")),
])
def test_preparados_sin_etiqueta(fichero):
    columnas = {c for c, *_ in duckdb.sql(f"DESCRIBE SELECT * FROM {ruta(fichero)}").fetchall()}
    assert not columnas & COLUMNAS_DE_ETIQUETA


# Los Large salen del mismo código y, con 180 millones de filas, esta prueba tardaría demasiado
@pytest.mark.parametrize("fichero, tiempo", [
    ("ulb", "Time"), ("hi_small", "fecha_hora"), ("li_small", "fecha_hora"), ("hi_medium", "fecha_hora"),
    ("li_medium", "fecha_hora"),
])
def test_el_id_no_sigue_el_orden_del_fichero(fichero, tiempo):
    # El id tiene que salir de ordenar por tiempo y, en los empates, por la huella de la fila
    t = ruta(fichero)
    columnas = [c for c, *_ in duckdb.sql(f"DESCRIBE SELECT * FROM {t}").fetchall() if c != "id"]
    huella = "md5(concat_ws('|', " + ", ".join(f'"{c}"' for c in columnas) + "))"
    with duckdb.connect() as con:
        mal = con.execute(f"""
            SELECT count(*) FROM (
                SELECT id, row_number() OVER (ORDER BY "{tiempo}", {huella}, id) AS esperado FROM {t}
            ) WHERE id <> esperado
        """).fetchone()[0]
    assert mal == 0


# ---------- La puerta ----------

@pytest.mark.parametrize("pedir", [puerta.etiquetas, puerta.patrones])
def test_la_prueba_sigue_sellada(pedir):
    with pytest.raises(PermissionError):
        pedir("hi_small", ["diseño", "prueba"], motivo="comprobar el sello")


@pytest.mark.parametrize("pedir", [puerta.etiquetas, puerta.patrones])
@pytest.mark.parametrize("conjunto", ["li_small", "hi_medium", "li_medium", "hi_large", "li_large"])
def test_las_replicas_siguen_selladas(pedir, conjunto):
    with pytest.raises(PermissionError):
        pedir(conjunto, "réplica", motivo="comprobar el sello")


def test_hay_que_dar_un_motivo():
    with pytest.raises(ValueError):
        puerta.etiquetas("ulb", "diseño", motivo=" ")


def test_cada_acceso_queda_apuntado():
    ruta("ulb_limpio")
    puerta.etiquetas("ulb", "diseño", motivo="probar el registro")
    puerta.etiquetas("ulb", ["diseño", "ajuste"], motivo="otra vez")
    lineas = puerta.ACCESOS.read_text(encoding="utf-8").splitlines()
    assert lineas[0] == "fecha,conjunto,que,periodos,motivo"
    assert lineas[1].endswith("ulb,etiquetas,diseño,probar el registro")
    assert lineas[2].endswith("ulb,etiquetas,diseño+ajuste,otra vez")


@pytest.mark.parametrize("conjunto", ["ulb", "hi_small"])
def test_solo_da_las_etiquetas_del_periodo_pedido(conjunto):
    ruta(f"{conjunto}_limpio")
    datos = cargar(conjunto, "ajuste")
    etiquetas = puerta.etiquetas(conjunto, "ajuste", motivo="comprobar que casan")
    assert etiquetas["id"].tolist() == datos["id"].tolist()


def test_los_patrones_solo_del_periodo_pedido():
    ruta("hi_small_limpio")
    patrones = puerta.patrones("hi_small", "diseño", motivo="comprobar los patrones")
    ids = set(cargar("hi_small", "diseño")["id"])
    assert len(patrones) > 0 and set(patrones["id"]) <= ids
