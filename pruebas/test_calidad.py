"""Pruebas de calidad de los datos preparados en el paso 2.

Comprueban que los datos son como esperamos antes de usarlos.
Se lanzan con:  uv run pytest

Las pruebas de IBM se lanzan para cada conjunto ya convertido
(LI-Small y HI-Medium se convierten al final, con --todos).
"""

from pathlib import Path

import duckdb
import pytest

RAIZ = Path(__file__).resolve().parent.parent
PREPARADOS = RAIZ / "datos" / "preparados"
ETIQUETAS = RAIZ / "datos" / "etiquetas"

MONEDAS = {
    "Australian Dollar", "Bitcoin", "Brazil Real", "Canadian Dollar", "Euro",
    "Mexican Peso", "Ruble", "Rupee", "Saudi Riyal", "Shekel", "Swiss Franc",
    "UK Pound", "US Dollar", "Yen", "Yuan",
}
FORMATOS = {"ACH", "Bitcoin", "Cash", "Cheque", "Credit Card", "Reinvestment", "Wire"}
SEGUNDOS_DOS_DIAS = 2 * 24 * 60 * 60


@pytest.fixture(scope="module")
def con():
    conexion = duckdb.connect()
    yield conexion
    conexion.close()


def ruta(carpeta, nombre):
    """Ruta del Parquet, lista para usar en una consulta. Si no existe, salta la prueba."""
    fichero = carpeta / f"{nombre}.parquet"
    if not fichero.exists():
        pytest.skip(f"falta {fichero.relative_to(RAIZ)}: ejecuta antes pasos/02_pasar_a_parquet.py")
    return f"'{fichero}'"


def valor(con, consulta):
    return con.execute(consulta).fetchone()[0]


def columnas_con_huecos(con, tabla):
    """Devuelve las columnas que tienen algún valor vacío (lo ideal: ninguna)."""
    columnas = [fila[0] for fila in con.execute(f"DESCRIBE SELECT * FROM {tabla}").fetchall()]
    vacios = con.execute(
        "SELECT " + ", ".join(f'count(*) - count("{c}")' for c in columnas) + f" FROM {tabla}"
    ).fetchone()
    return {c: n for c, n in zip(columnas, vacios) if n}


def comprobar_ids(con, datos, etiquetas):
    """Los id van de 1 a N sin huecos ni repetidos, y datos y etiquetas tienen los mismos."""
    n, minimo, maximo, distintos = con.execute(
        f"SELECT count(*), min(id), max(id), count(DISTINCT id) FROM {datos}"
    ).fetchone()
    assert (minimo, maximo, distintos) == (1, n, n)
    casan = valor(con, f"SELECT count(*) FROM {datos} JOIN {etiquetas} USING (id)")
    assert casan == n == valor(con, f"SELECT count(*) FROM {etiquetas}")


# ---------- ULB: compras con tarjeta ----------

def test_ulb_sin_huecos(con):
    assert columnas_con_huecos(con, ruta(PREPARADOS, "ulb")) == {}


def test_ulb_importes_no_negativos(con):
    assert valor(con, f"SELECT count(*) FROM {ruta(PREPARADOS, 'ulb')} WHERE Amount < 0") == 0


def test_ulb_tiempo_dentro_de_dos_dias(con):
    minimo, maximo = con.execute(f"SELECT min(Time), max(Time) FROM {ruta(PREPARADOS, 'ulb')}").fetchone()
    assert 0 <= minimo and maximo <= SEGUNDOS_DOS_DIAS


def test_ulb_ids_y_etiquetas(con):
    comprobar_ids(con, ruta(PREPARADOS, "ulb"), ruta(ETIQUETAS, "ulb_etiquetas"))


def test_ulb_etiqueta_solo_0_o_1(con):
    valores = {f[0] for f in con.execute(f"SELECT DISTINCT es_fraude FROM {ruta(ETIQUETAS, 'ulb_etiquetas')}").fetchall()}
    assert valores <= {0, 1}


# ---------- IBM: transferencias (cada prueba, para cada conjunto convertido) ----------

CONVERTIDOS = [c for c in ("hi_small", "li_small", "hi_medium") if (PREPARADOS / f"{c}.parquet").exists()]
CONJUNTOS_IBM = pytest.mark.parametrize("conjunto", CONVERTIDOS)


@CONJUNTOS_IBM
def test_ibm_sin_huecos(con, conjunto):
    assert columnas_con_huecos(con, ruta(PREPARADOS, conjunto)) == {}
    assert columnas_con_huecos(con, ruta(PREPARADOS, f"{conjunto}_cuentas")) == {}


@CONJUNTOS_IBM
def test_ibm_importes_positivos(con, conjunto):
    t = ruta(PREPARADOS, conjunto)
    assert valor(con, f"SELECT count(*) FROM {t} WHERE importe_pagado <= 0 OR importe_recibido <= 0") == 0


@CONJUNTOS_IBM
def test_ibm_monedas_conocidas(con, conjunto):
    t = ruta(PREPARADOS, conjunto)
    monedas = {f[0] for f in con.execute(
        f"SELECT moneda_pago FROM {t} UNION SELECT moneda_recibida FROM {t}").fetchall()}
    assert monedas <= MONEDAS, f"monedas desconocidas: {monedas - MONEDAS}"


@CONJUNTOS_IBM
def test_ibm_formatos_conocidos(con, conjunto):
    formatos = {f[0] for f in con.execute(
        f"SELECT DISTINCT formato_pago FROM {ruta(PREPARADOS, conjunto)}").fetchall()}
    assert formatos <= FORMATOS, f"formatos desconocidos: {formatos - FORMATOS}"


@CONJUNTOS_IBM
def test_ibm_fechas_en_septiembre_2022(con, conjunto):
    fuera = valor(con, f"""SELECT count(*) FROM {ruta(PREPARADOS, conjunto)}
        WHERE fecha_hora < TIMESTAMP '2022-09-01' OR fecha_hora >= TIMESTAMP '2022-10-01'""")
    assert fuera == 0


@CONJUNTOS_IBM
def test_ibm_misma_moneda_mismo_importe(con, conjunto):
    """Si se paga y se recibe en la misma moneda, el importe tiene que ser el mismo."""
    distintos = valor(con, f"""SELECT count(*) FROM {ruta(PREPARADOS, conjunto)}
        WHERE moneda_pago = moneda_recibida AND importe_pagado <> importe_recibido""")
    assert distintos == 0


@CONJUNTOS_IBM
def test_ibm_ids_y_etiquetas(con, conjunto):
    comprobar_ids(con, ruta(PREPARADOS, conjunto), ruta(ETIQUETAS, f"{conjunto}_etiquetas"))


@CONJUNTOS_IBM
def test_ibm_etiqueta_solo_0_o_1(con, conjunto):
    valores = {f[0] for f in con.execute(
        f"SELECT DISTINCT es_blanqueo FROM {ruta(ETIQUETAS, f'{conjunto}_etiquetas')}").fetchall()}
    assert valores <= {0, 1}


@CONJUNTOS_IBM
def test_ibm_todas_las_cuentas_tienen_ficha(con, conjunto):
    """Cada cuenta (banco + número) de las transferencias está en el fichero de cuentas.
    El código de banco se compara como número: en un fichero lleva ceros delante y en el otro no."""
    t, cuentas = ruta(PREPARADOS, conjunto), ruta(PREPARADOS, f"{conjunto}_cuentas")
    sin_ficha = valor(con, f"""
        SELECT count(*) FROM (
            SELECT banco_origen AS banco, cuenta_origen AS cuenta FROM {t}
            UNION SELECT banco_destino, cuenta_destino FROM {t}
        ) usadas
        ANTI JOIN {cuentas} c
          ON c.cuenta = usadas.cuenta AND CAST(c.id_banco AS BIGINT) = CAST(usadas.banco AS BIGINT)
    """)
    assert sin_ficha == 0


@CONJUNTOS_IBM
def test_ibm_patrones_estan_en_los_datos(con, conjunto):
    """Todas las transferencias del fichero de patrones existen en los datos."""
    patrones, t = ruta(ETIQUETAS, f"{conjunto}_patrones"), ruta(PREPARADOS, conjunto)
    total = valor(con, f"SELECT count(*) FROM {patrones}")
    encontradas = valor(con, f"""SELECT count(*) FROM {patrones} SEMI JOIN {t} USING
        (fecha_hora, banco_origen, cuenta_origen, banco_destino, cuenta_destino, importe_pagado, moneda_pago)""")
    assert encontradas == total
