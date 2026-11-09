"""Transferencias inventadas con las columnas de IBM, para las pruebas."""

import numpy as np
import pandas as pd

DIAS = np.array(["2022-09-05", "2022-09-06"])


def inventar(semilla=0, cuentas=2000):
    """Dos días de transferencias entre cuentas muy desiguales en actividad."""
    rng = np.random.default_rng(semilla)
    origen = np.repeat(np.arange(cuentas), np.minimum(rng.zipf(1.8, cuentas), 300))
    n = len(origen)
    destino = np.where(rng.random(n) < 0.05, origen, rng.integers(0, cuentas, n))
    datos = pd.DataFrame({
        "id": rng.permutation(n) + 1,
        "fecha_hora": pd.to_datetime(DIAS[rng.integers(0, 2, n)]) + pd.to_timedelta(rng.integers(0, 1440, n), unit="min"),
        "banco_origen": "010", "cuenta_origen": [f"C{i}" for i in origen],
        "banco_destino": "010", "cuenta_destino": [f"C{i}" for i in destino],
        "formato_pago": np.where(rng.random(n) < 0.2, "ACH", "Wire"),
        "importe_usd": rng.lognormal(7, 1.5, n),
    })
    # Casi todo en dólares; un 10 % paga en euros
    monedas = np.where(np.random.default_rng(semilla + 1).random(n) < 0.1, "Euro", "US Dollar")
    return datos.assign(moneda_pago=monedas, moneda_recibida=monedas)


# Formas de blanqueo hechas a mano: (minuto del día 6, origen, destino, importe, moneda pagada, recibida)
FORMAS = {
    "ida y vuelta": [(0, "A", "B", 1000, "US Dollar", "US Dollar"), (300, "B", "A", 960, "US Dollar", "US Dollar")],
    "ciclo": [(0, "A", "B", 1000, "US Dollar", "US Dollar"), (60, "B", "C", 950, "US Dollar", "US Dollar"),
              (120, "C", "D", 910, "US Dollar", "US Dollar"), (180, "D", "A", 880, "US Dollar", "US Dollar")],
    "salto de moneda": [(0, "A", "B", 1000, "Euro", "Euro"), (120, "B", "C", 990, "US Dollar", "US Dollar")],
    "paso rápido": [(0, "A", "B", 1000, "US Dollar", "US Dollar"), (60, "B", "C", 950, "US Dollar", "US Dollar")],
    "abanico de entrada": [(10 * i, f"O{i}", "B", 500, "US Dollar", "US Dollar") for i in range(6)],
    "abanico de salida": [(10 * i, "B", f"D{i}", 500, "US Dollar", "US Dollar") for i in range(6)],
    "reparto y reunión": [(5 * i, "A", f"B{i}", 1000, "US Dollar", "US Dollar") for i in range(3)]
                         + [(60 + 10 * i, f"B{i}", "C", 950, "US Dollar", "US Dollar") for i in range(3)],
    "reunión y reparto": [(5 * i, f"O{i}", "B", 1000, "US Dollar", "US Dollar") for i in range(3)]
                         + [(60 + 10 * i, "B", f"D{i}", 950, "US Dollar", "US Dollar") for i in range(3)],
    "cadena": [(0, "A", "B", 1000, "US Dollar", "US Dollar"), (60, "B", "C", 950, "US Dollar", "US Dollar"),
               (120, "C", "D", 920, "US Dollar", "US Dollar")],
    "troceo": [(60 * i, "A", "B", 9000 + 100 * i, "US Dollar", "US Dollar") for i in range(3)],
}


def sembrar(datos, horas=(2, 9, 15)):
    """Añade cada forma de blanqueo varias veces el día 6, con cuentas nuevas para que no se mezclen."""
    filas, siguiente = [], int(datos["id"].max()) + 1
    for n, (forma, pasos) in enumerate(FORMAS.items()):
        for hora in horas:
            prefijo = f"S{n}{hora}"
            for minuto, origen, destino, importe, pago, recibida in pasos:
                filas.append({
                    "id": siguiente, "fecha_hora": pd.Timestamp("2022-09-06") + pd.Timedelta(hours=hora, minutes=minuto),
                    "banco_origen": "020", "cuenta_origen": prefijo + origen,
                    "banco_destino": "020", "cuenta_destino": prefijo + destino,
                    "formato_pago": "Wire", "importe_usd": float(importe), "moneda_pago": pago, "moneda_recibida": recibida,
                })
                siguiente += 1
    return pd.concat([datos, pd.DataFrame(filas)], ignore_index=True)
