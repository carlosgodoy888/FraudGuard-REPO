"""Las reglas de blanqueo.

Cada regla es una consulta en DuckDB sobre la vista transferencias (el periodo medido y su
historia) que devuelve alertas. Las reglas solo miran hacia atrás y no usan el id, la forma de
pago, la moneda concreta, el día ni la hora. Nunca ven las etiquetas: lo vigila import-linter.

Una alerta tiene la transferencia que la dispara, el momento, las cuentas implicadas, las
transferencias que la justifican y una frase con los hechos.
"""

from dataclasses import dataclass, field
from typing import Callable

COLUMNAS = ["disparo", "momento", "cuentas", "justifican", "frase"]


@dataclass(frozen=True)
class Regla:
    codigo: str
    nombre: str
    patron: str
    indicador: str
    memoria: int                  # días de historia que necesita
    consulta: Callable            # parámetros -> SQL que devuelve las columnas de COLUMNAS
    variantes: list = field(default_factory=list)  # parámetros que se prueban en diseño
    fijar: Callable = None        # (con, parámetros) -> parámetros con los valores que salen de diseño


def alertas(con, regla, parametros):
    """Las alertas de una regla que se disparan en el periodo medido (no en la historia)."""
    return con.execute(f"""
        SELECT a.* FROM ({regla.consulta(parametros)}) a
        JOIN transferencias t ON a.disparo = t.id
        WHERE t.medir
        ORDER BY a.momento, a.frase
    """).df()


def marcadas(tabla):
    """Las transferencias que marca una regla: las que disparan y las que justifican, una vez cada una."""
    if tabla.empty:
        return []
    return sorted(set(tabla["disparo"]) | {i for lista in tabla["justifican"] for i in lista})


# ---------- R00: referencia ingenua ----------

def _r00(p):
    return f"""
        SELECT id AS disparo, fecha_hora AS momento,
               [banco_origen || '/' || cuenta_origen, banco_destino || '/' || cuenta_destino] AS cuentas,
               [id] AS justifican,
               format('{{}} envió {{}} $ a {{}}, entre el 10 % de importes más altos',
                      banco_origen || '/' || cuenta_origen,
                      replace(format('{{:,.0f}}', importe_usd), ',', '.'),
                      banco_destino || '/' || cuenta_destino) AS frase
        FROM transferencias
        WHERE importe_usd >= {p['corte_usd']}
    """


def _fijar_r00(con, p):
    # El corte sale de los importes de diseño, sin mirar etiquetas
    corte = con.execute(f"SELECT quantile_disc(importe_usd, {p['percentil']}) FROM transferencias WHERE medir").fetchall()[0][0]
    return {**p, "corte_usd": round(float(corte), 2)}


REGLAS = {
    "R00": Regla(
        codigo="R00", nombre="Referencia ingenua", patron="Ninguno", indicador="Solo para comparar",
        memoria=0, consulta=_r00, variantes=[{"percentil": 0.9}], fijar=_fijar_r00,
    ),
}
