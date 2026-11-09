"""La puerta de entrada a los datos limpios.

Todo el proyecto pide aquí los datos. La prueba final y las réplicas están selladas:
solo se entregan con abrir_prueba=True, y eso no se hace hasta la congelación.
"""

from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parents[3]
PREPARADOS = RAIZ / "datos" / "preparados"
PERIODOS = {"calentamiento", "diseño", "ajuste", "prueba", "réplica", "cola"}
SELLADOS = {"prueba", "réplica"}


def comprobar_periodos(periodos, abrir_prueba=False):
    """Devuelve los periodos como lista, o falla si alguno no existe o está sellado."""
    if isinstance(periodos, str):
        periodos = [periodos]

    desconocidos = set(periodos) - PERIODOS
    if desconocidos:
        raise ValueError(f"periodos desconocidos: {desconocidos}")
    sellados = set(periodos) & SELLADOS
    if sellados and not abrir_prueba:
        raise PermissionError(f"{', '.join(sorted(sellados))}: sellado hasta la congelación")
    return list(periodos)


def como_lista(periodos):
    return ", ".join(f"'{p}'" for p in periodos)


def cargar(conjunto, periodos, abrir_prueba=False):
    """Devuelve las filas de un conjunto (ulb, hi_small...) en uno o varios periodos."""
    periodos = comprobar_periodos(periodos, abrir_prueba)
    fichero = PREPARADOS / f"{conjunto}_limpio.parquet"
    return duckdb.sql(f"SELECT * FROM '{fichero}' WHERE periodo IN ({como_lista(periodos)}) ORDER BY id").df()


def abrir(con, conjunto, periodo, memoria=0, abrir_prueba=False):
    """Deja en la vista transferencias el periodo pedido y los días de historia anteriores (memoria).

    Los días anteriores solo sirven de historia: la columna medir dice qué filas son del periodo.
    Si el conjunto trae fichero de cuentas, deja también la vista entidades (cuenta, entidad).
    No se carga nada en memoria, así que vale también para HI-Medium.
    """
    comprobar_periodos(periodo, abrir_prueba)
    fichero = PREPARADOS / f"{conjunto}_limpio.parquet"
    inicio = con.execute(f"SELECT CAST(min(fecha_hora) AS DATE) FROM '{fichero}' WHERE periodo = '{periodo}'").fetchall()[0][0]
    con.execute(f"""
        CREATE OR REPLACE VIEW transferencias AS
        SELECT *, periodo = '{periodo}' AS medir FROM '{fichero}'
        WHERE periodo = '{periodo}'
           OR (fecha_hora >= DATE '{inicio}' - INTERVAL {int(memoria)} DAY AND fecha_hora < DATE '{inicio}')
    """)
    cuentas = PREPARADOS / f"{conjunto}_cuentas.parquet"
    if cuentas.exists():
        # El banco se cruza como número: en un fichero lleva ceros delante y en el otro no
        con.execute(f"""
            CREATE OR REPLACE VIEW entidades AS
            SELECT DISTINCT t.banco || '/' || t.cuenta AS cuenta, c.id_entidad AS entidad
            FROM (SELECT banco_origen AS banco, cuenta_origen AS cuenta FROM transferencias
                  UNION SELECT banco_destino, cuenta_destino FROM transferencias) t
            JOIN '{cuentas}' c ON CAST(c.id_banco AS BIGINT) = CAST(t.banco AS BIGINT) AND c.cuenta = t.cuenta
        """)
