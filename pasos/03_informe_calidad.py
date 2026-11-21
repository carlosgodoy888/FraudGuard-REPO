"""Paso 3: informe de calidad de los datos preparados.

Aquí no se comprueba nada, eso lo hacen las pruebas: solo se cuenta y se deja escrito en
documentacion/calidad_datos.md. No se miran las etiquetas.

Uso: uv run python pasos/03_informe_calidad.py
"""

from datetime import date
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parent.parent
PREPARADOS = RAIZ / "datos" / "preparados"
SALIDA = RAIZ / "documentacion" / "calidad_datos.md"
CONJUNTOS_IBM = {"hi_small": "HI-Small", "li_small": "LI-Small", "hi_medium": "HI-Medium",
                 "li_medium": "LI-Medium", "hi_large": "HI-Large", "li_large": "LI-Large"}


def n(numero, decimales=0):
    # Punto para los miles y coma para los decimales
    texto = f"{numero:,.{decimales}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def tabla(cabecera, filas):
    lineas = ["| " + " | ".join(cabecera) + " |", "|" + " --- |" * len(cabecera)]
    lineas += ["| " + " | ".join(str(celda) for celda in fila) + " |" for fila in filas]
    return "\n".join(lineas)


def informe_ulb(con):
    ulb = f"'{PREPARADOS / 'ulb.parquet'}'"
    filas, tiempo_max, importe_max, ceros = con.execute(
        f"SELECT count(*), max(Time), max(Amount), sum(CAST(Amount = 0 AS INT)) FROM {ulb}").fetchone()
    distintas = con.execute(f"SELECT count(*) FROM (SELECT DISTINCT * EXCLUDE (id) FROM {ulb})").fetchone()[0]

    return [
        "## ULB: compras con tarjeta",
        "",
        tabla(["Qué", "Valor"], [
            ["Operaciones", n(filas)],
            ["Tiempo cubierto", f"{n(tiempo_max / 3600, 1)} horas (Time va de 0 a {n(tiempo_max)} segundos)"],
            ["Importe máximo", n(importe_max, 2)],
            ["Compras de importe 0", n(ceros)],
            ["Filas repetidas exactas", n(filas - distintas)],
            ["Valores vacíos", "ninguno (comprobado en las pruebas)"],
        ]),
        "",
        "Las filas repetidas se quitan antes de repartir los datos (paso 4), para que una copia "
        "no caiga en entrenamiento y otra en prueba.",
    ]


def informe_ibm(con, tabla_ibm, nombre):
    t = f"'{PREPARADOS / f'{tabla_ibm}.parquet'}'"
    cuentas_t = f"'{PREPARADOS / f'{tabla_ibm}_cuentas.parquet'}'"
    consulta = lambda sql: con.execute(sql).fetchall()

    filas, desde, hasta, minimo, maximo = consulta(
        f"SELECT count(*), min(fecha_hora), max(fecha_hora), min(importe_pagado), max(importe_pagado) FROM {t}")[0]
    por_dia = consulta(f"SELECT CAST(fecha_hora AS DATE), count(*) FROM {t} GROUP BY 1 ORDER BY 1")
    # Dos filas repetidas tienen la misma fecha, así que se buscan día a día: con los Large,
    # buscarlas en todo el conjunto de golpe no cabe en memoria
    distintas = sum(consulta(f"""SELECT count(*) FROM (SELECT DISTINCT * EXCLUDE (id) FROM {t}
        WHERE fecha_hora >= TIMESTAMP '{dia}' AND fecha_hora < TIMESTAMP '{dia}' + INTERVAL 1 DAY)""")[0][0]
        for dia, _ in por_dia)
    a_si_misma, reinversion, cambio_moneda = consulta(f"""SELECT
        sum(CAST(banco_origen = banco_destino AND cuenta_origen = cuenta_destino AS INT)),
        sum(CAST(formato_pago = 'Reinvestment' AS INT)),
        sum(CAST(moneda_pago <> moneda_recibida AS INT)) FROM {t}""")[0]
    cuentas, numeros = consulta(f"SELECT count(*), count(DISTINCT cuenta) FROM {cuentas_t}")[0]
    formatos = consulta(f"SELECT formato_pago, count(*) FROM {t} GROUP BY 1 ORDER BY 2 DESC")
    monedas = consulta(f"SELECT moneda_pago, count(*) FROM {t} GROUP BY 1 ORDER BY 2 DESC")

    return [
        f"## {nombre}: transferencias de IBM AMLworld",
        "",
        tabla(["Qué", "Valor"], [
            ["Transferencias", n(filas)],
            ["Desde", desde.strftime("%d/%m/%Y %H:%M")],
            ["Hasta", hasta.strftime("%d/%m/%Y %H:%M")],
            ["Importe pagado mínimo y máximo", f"{n(minimo, 6)} y {n(maximo)}"],
            ["Filas repetidas exactas", n(filas - distintas)],
            ["De una cuenta a sí misma", f"{n(a_si_misma)}, de ellas {n(reinversion)} marcadas como Reinvestment"],
            ["Con cambio de moneda", n(cambio_moneda)],
            ["Cuentas en el fichero de cuentas", n(cuentas)],
            ["Números de cuenta repetidos en bancos distintos", n(cuentas - numeros)],
            ["Valores vacíos", "ninguno (comprobado en las pruebas)"],
        ]),
        "",
        "Una cuenta se identifica por la pareja banco y número: hay números que se repiten en bancos distintos.",
        "",
        "### Transferencias por día",
        "",
        tabla(["Día", "Transferencias"], [[d.strftime("%d/%m/%Y"), n(k)] for d, k in por_dia]),
        "",
        "### Formato de pago",
        "",
        tabla(["Formato", "Transferencias", "%"], [[f, n(k), n(100 * k / filas, 1)] for f, k in formatos]),
        "",
        "### Moneda en la que se paga",
        "",
        tabla(["Moneda", "Transferencias"], [[m, n(k)] for m, k in monedas]),
    ]


def main():
    con = duckdb.connect()
    partes = [
        "# Calidad de los datos",
        "",
        f"Generado por \"pasos/03_informe_calidad.py\" el {date.today().strftime('%d/%m/%Y')}. "
        "No se edita a mano: si cambian los datos, se vuelve a generar.",
        "",
    ]
    partes += informe_ulb(con) + [""]
    for tabla_ibm, nombre in CONJUNTOS_IBM.items():
        if (PREPARADOS / f"{tabla_ibm}.parquet").exists():
            partes += informe_ibm(con, tabla_ibm, nombre) + [""]
    con.close()

    SALIDA.write_text("\n".join(partes), encoding="utf-8")
    print("Informe guardado en documentacion/calidad_datos.md")


if __name__ == "__main__":
    main()
