"""La puerta de entrada a los datos limpios.

Todo el proyecto pide aquí los datos. La prueba final está sellada:
solo se entrega con abrir_prueba=True, y eso no se hace hasta la congelación.
"""

from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parents[3]
PREPARADOS = RAIZ / "datos" / "preparados"
PERIODOS = {"diseño", "ajuste", "prueba", "cola"}


def cargar(conjunto, periodos, abrir_prueba=False):
    """Devuelve las filas de un conjunto (ulb, hi_small...) en uno o varios periodos."""
    if isinstance(periodos, str):
        periodos = [periodos]

    desconocidos = set(periodos) - PERIODOS
    if desconocidos:
        raise ValueError(f"periodos desconocidos: {desconocidos}")
    if "prueba" in periodos and not abrir_prueba:
        raise PermissionError("La prueba final está sellada hasta la congelación")

    fichero = PREPARADOS / f"{conjunto}_limpio.parquet"
    lista = ", ".join(f"'{p}'" for p in periodos)
    return duckdb.sql(f"SELECT * FROM '{fichero}' WHERE periodo IN ({lista}) ORDER BY id").df()
