"""Pruebas de calidad de los datos preparados en el paso 2.

uv run pytest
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
    fichero = carpeta / f"{nombre}.parquet"
    if not fichero.exists():
        pytest.skip(f"falta {fichero.relative_to(RAIZ)}: ejecuta antes pasos/02_pasar_a_parquet.py")
    return f"'{fichero}'"


def valor(con, consulta):
    return con.execute(consulta).fetchone()[0]


def columnas_con_huecos(con, tabla):
    columnas = [fila[0] for fila in con.execute(f"DESCRIBE SELECT * FROM {tabla}").fetchall()]
    vacios = con.execute(
        "SELECT " + ", ".join(f'count(*) - count("{c}")' for c in columnas) + f" FROM {tabla}"
    ).fetchone()
    return {c: n for c, n in zip(columnas, vacios) if n}


def comprobar_ids(con, datos, etiquetas):
    # Los id van de 1 a N sin huecos, y datos y etiquetas tienen los mismos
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


# ---------- IBM: transferencias ----------

# Solo los conjuntos que ya estén convertidos
CONVERTIDOS = [c for c in ("hi_small", "li_small", "hi_medium", "li_medium", "hi_large", "li_large")
               if (PREPARADOS / f"{c}.parquet").exists()]
# Fechas que puede tener cada conjunto, con su cola: los Large van del 1 de agosto al 12 de enero de 2023
FECHAS = {"hi_large": ("2022-08-01", "2023-02-01"), "li_large": ("2022-08-01", "2023-02-01")}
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
def test_ibm_fechas_dentro_de_su_periodo(con, conjunto):
    desde, hasta = FECHAS.get(conjunto, ("2022-09-01", "2022-10-01"))
    fuera = valor(con, f"""SELECT count(*) FROM {ruta(PREPARADOS, conjunto)}
        WHERE fecha_hora < TIMESTAMP '{desde}' OR fecha_hora >= TIMESTAMP '{hasta}'""")
    assert fuera == 0


@CONJUNTOS_IBM
def test_ibm_misma_moneda_mismo_importe(con, conjunto):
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
    # El banco se compara como número: en un fichero lleva ceros delante y en el otro no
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
    patrones, t = ruta(ETIQUETAS, f"{conjunto}_patrones"), ruta(PREPARADOS, conjunto)
    total = valor(con, f"SELECT count(*) FROM {patrones}")
    encontradas = valor(con, f"""SELECT count(*) FROM {patrones} SEMI JOIN {t} USING
        (fecha_hora, banco_origen, cuenta_origen, banco_destino, cuenta_destino, importe_pagado, moneda_pago)""")
    assert encontradas == total
