"""La puerta de entrada a los datos limpios.

Todo el proyecto pide aquí los datos. La prueba final está sellada:
solo se entrega con abrir_prueba=True, y eso no se hace hasta la congelación.
"""

from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parents[3]
PREPARADOS = RAIZ / "datos" / "preparados"
PERIODOS = {"diseño", "ajuste", "prueba", "cola"}


def comprobar_periodos(periodos, abrir_prueba=False):
    """Devuelve los periodos como lista, o falla si alguno no existe o está sellado."""
    if isinstance(periodos, str):
        periodos = [periodos]

    desconocidos = set(periodos) - PERIODOS
    if desconocidos:
        raise ValueError(f"periodos desconocidos: {desconocidos}")
    if "prueba" in periodos and not abrir_prueba:
        raise PermissionError("La prueba final está sellada hasta la congelación")
    return list(periodos)


def como_lista(periodos):
    return ", ".join(f"'{p}'" for p in periodos)


def cargar(conjunto, periodos, abrir_prueba=False):
    """Devuelve las filas de un conjunto (ulb, hi_small...) en uno o varios periodos."""
    periodos = comprobar_periodos(periodos, abrir_prueba)
    fichero = PREPARADOS / f"{conjunto}_limpio.parquet"
    return duckdb.sql(f"SELECT * FROM '{fichero}' WHERE periodo IN ({como_lista(periodos)}) ORDER BY id").df()
