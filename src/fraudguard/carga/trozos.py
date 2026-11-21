"""Abrir un periodo por trozos de pocos días, para los conjuntos que no caben de una vez (los Large).

Cada trozo deja en la vista transferencias lo mismo que abrir() con todo el periodo, pero solo sus
días y la historia que hace falta para calcularlos: el doble de la memoria de la regla y un día más,
que cubre lo más largo que mira una regla hacia atrás, también a través de una alerta anterior.
Para que lo que es nuevo para una cuenta salga igual que sin trocear, el trozo lleva además la
primera transferencia de cada pareja de cuentas desde el principio de la historia. La columna medir
dice qué filas son del trozo. El paso 14 comprueba con HI-Medium que trocear da lo mismo.
"""

from datetime import timedelta

import fraudguard.carga as carga
from fraudguard.carga import comprobar_periodos

PAREJA = "banco_origen, cuenta_origen, banco_destino, cuenta_destino"


def historia(memoria):
    """Días de historia que lleva cada trozo."""
    return 2 * int(memoria) + 1


def _inicio(con, fichero, periodo):
    return con.execute(f"SELECT CAST(min(fecha_hora) AS DATE) FROM '{fichero}' WHERE periodo = '{periodo}'").fetchall()[0][0]


def _completo(fichero, periodo, inicio, memoria):
    # Lo que abriría abrir() de una vez: el periodo y sus días de historia
    return f"""SELECT * FROM '{fichero}' WHERE periodo = '{periodo}'
               OR (fecha_hora >= DATE '{inicio}' - INTERVAL {int(memoria)} DAY AND fecha_hora < DATE '{inicio}')"""


def trozos(con, conjunto, periodo, dias=7, abrir_prueba=False):
    """Los trozos del periodo, de dias en dias: [(desde, hasta), ...], sin incluir hasta."""
    comprobar_periodos(periodo, abrir_prueba)
    fichero = carga.PREPARADOS / f"{conjunto}_limpio.parquet"
    inicio = _inicio(con, fichero, periodo)
    fin = con.execute(f"SELECT CAST(max(fecha_hora) AS DATE) FROM '{fichero}' WHERE periodo = '{periodo}'").fetchall()[0][0]
    limites, desde = [], inicio
    while desde <= fin:
        limites.append((desde, desde + timedelta(days=dias)))
        desde += timedelta(days=dias)
    return limites


def primeras(con, conjunto, periodo, memoria, destino, abrir_prueba=False):
    """Guarda en destino la primera transferencia de cada pareja de cuentas, entre lo que abriría
    abrir() de una vez. Se hace una sola vez por conjunto, periodo y memoria."""
    comprobar_periodos(periodo, abrir_prueba)
    if destino.exists():
        return destino
    fichero = carga.PREPARADOS / f"{conjunto}_limpio.parquet"
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix(".parcial")
    con.execute(f"""
        COPY (SELECT * FROM ({_completo(fichero, periodo, _inicio(con, fichero, periodo), memoria)})
              QUALIFY row_number() OVER (PARTITION BY {PAREJA} ORDER BY fecha_hora, id) = 1)
        TO '{parcial}' (FORMAT parquet)
    """)
    parcial.rename(destino)
    return destino


def abrir_trozo(con, conjunto, periodo, desde, hasta, memoria, fichero_primeras, abrir_prueba=False):
    """Deja en la vista transferencias el trozo [desde, hasta) del periodo con su historia."""
    comprobar_periodos(periodo, abrir_prueba)
    fichero = carga.PREPARADOS / f"{conjunto}_limpio.parquet"
    inicio = _inicio(con, fichero, periodo)
    comienzo = max(inicio - timedelta(days=int(memoria)), desde - timedelta(days=historia(memoria)))
    con.execute(f"""
        CREATE OR REPLACE VIEW transferencias AS
        SELECT *, periodo = '{periodo}' AND fecha_hora >= TIMESTAMP '{desde}' AND fecha_hora < TIMESTAMP '{hasta}' AS medir
        FROM ({_completo(fichero, periodo, inicio, memoria)})
        WHERE fecha_hora >= TIMESTAMP '{comienzo}' AND fecha_hora < TIMESTAMP '{hasta}'
        UNION ALL BY NAME
        SELECT *, false AS medir FROM '{fichero_primeras}' WHERE fecha_hora < TIMESTAMP '{comienzo}'
    """)
