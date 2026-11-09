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
    return pd.DataFrame({
        "id": rng.permutation(n) + 1,
        "fecha_hora": pd.to_datetime(DIAS[rng.integers(0, 2, n)]) + pd.to_timedelta(rng.integers(0, 1440, n), unit="min"),
        "banco_origen": "010", "cuenta_origen": [f"C{i}" for i in origen],
        "banco_destino": "010", "cuenta_destino": [f"C{i}" for i in destino],
        "formato_pago": np.where(rng.random(n) < 0.2, "ACH", "Wire"),
        "importe_usd": rng.lognormal(7, 1.5, n),
    })
