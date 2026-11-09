"""La única puerta a las etiquetas.

Solo la pueden usar los pasos. Ningún módulo del código (las reglas, la carga, los modelos de tarjetas
y de blanqueo ni la evaluación) puede llegar a ella: lo vigila import-linter (uv run lint-imports).
Cada acceso queda apuntado, con su motivo, en registro/accesos_etiquetas.csv.
"""

import csv
from datetime import datetime

import duckdb

from fraudguard.carga import PREPARADOS, RAIZ, comprobar_periodos, como_lista

ETIQUETAS = RAIZ / "datos" / "etiquetas"
ACCESOS = RAIZ / "registro" / "accesos_etiquetas.csv"

# Campos con los que se reconoce una transferencia del fichero de patrones
CAMPOS = [
    "fecha_hora", "banco_origen", "cuenta_origen", "banco_destino", "cuenta_destino",
    "importe_recibido", "moneda_recibida", "importe_pagado", "moneda_pago", "formato_pago",
]


def apuntar(conjunto, que, periodos, motivo):
    if not motivo or not motivo.strip():
        raise ValueError("Hay que decir para qué se piden las etiquetas")

    nuevo = not ACCESOS.exists()
    with open(ACCESOS, "a", newline="", encoding="utf-8") as f:
        escritor = csv.writer(f)
        if nuevo:
            escritor.writerow(["fecha", "conjunto", "que", "periodos", "motivo"])
        escritor.writerow([datetime.now().isoformat(timespec="seconds"), conjunto, que,
                           "+".join(periodos), motivo.strip()])


def etiquetas(conjunto, periodos, motivo, abrir_prueba=False):
    """Devuelve el id y la etiqueta de las filas limpias de esos periodos."""
    periodos = comprobar_periodos(periodos, abrir_prueba)
    apuntar(conjunto, "etiquetas", periodos, motivo)
    return duckdb.sql(f"""
        SELECT * FROM '{ETIQUETAS / f"{conjunto}_etiquetas.parquet"}'
        WHERE id IN (SELECT id FROM '{PREPARADOS / f"{conjunto}_limpio.parquet"}'
                     WHERE periodo IN ({como_lista(periodos)}))
        ORDER BY id
    """).df()


def patrones(conjunto, periodos, motivo, abrir_prueba=False):
    """Devuelve los intentos de blanqueo conocidos (id, intento, tipología) de esos periodos."""
    periodos = comprobar_periodos(periodos, abrir_prueba)
    apuntar(conjunto, "patrones", periodos, motivo)
    return duckdb.sql(f"""
        SELECT DISTINCT l.id, p.intento, p.tipologia
        FROM '{ETIQUETAS / f"{conjunto}_patrones.parquet"}' p
        JOIN '{PREPARADOS / f"{conjunto}_limpio.parquet"}' l USING ({", ".join(CAMPOS)})
        WHERE l.periodo IN ({como_lista(periodos)})
        ORDER BY p.intento, l.id
    """).df()
