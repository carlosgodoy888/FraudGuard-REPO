"""Paso 7: comprobar la comparación con el azar en los días de diseño, antes de medir ninguna regla.

- Ensayo: con las etiquetas barajadas 20 veces, marcar al azar, los importes más altos o lo que
  va por ACH tiene que dar un lift de casi 1.
- Control: con las etiquetas reales, ACH tiene que seguir muy por encima del azar. Así se ve que
  los señuelos no se comen una señal de verdad.

Resultados en experimentos/azar/comprobacion.csv.

Uso: uv run python pasos/07_comprobar_azar.py
"""

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from fraudguard.carga import cargar
from fraudguard.etiquetas import etiquetas
from fraudguard.evaluacion import azar

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "experimentos" / "azar"
VECES = 20


def marcar(datos):
    """Tres formas de marcar transferencias que no miran el blanqueo."""
    sorteo = np.random.default_rng(1000).random(len(datos)) < 0.05
    grandes = datos["importe_usd"] >= datos["importe_usd"].quantile(0.9)
    return {
        "al azar (5 %)": datos.loc[sorteo, "id"],
        "10 % más alto": datos.loc[grandes, "id"],
        "ACH": datos.loc[datos["formato_pago"] == "ACH", "id"],
    }


def fila(prueba, marcador, agrupacion, semilla, r):
    return {"prueba": prueba, "marcador": marcador, "agrupacion": agrupacion, "semilla": semilla,
            "marcadas": r["marcadas"], "aciertos": r["aciertos"], "esperados": round(r["esperados"], 1),
            "lift": round(r["lift"], 3), "p": r["p"],
            "lift_por_dia": " ".join(f"{d['lift']:.2f}" for d in r["por_dia"])}


def main():
    datos = cargar("hi_small", "diseño")
    marcas = etiquetas("hi_small", "diseño", motivo="comprobar la comparación con el azar (ensayo barajado y control con ACH)")
    assert (datos["id"].to_numpy() == marcas["id"].to_numpy()).all()
    ids, y = datos["id"].to_numpy(), marcas["es_blanqueo"].to_numpy()
    print(f"diseño: {len(ids):,} transferencias, {y.sum()} de blanqueo")

    filas = []
    with duckdb.connect() as con:
        con.register("transferencias", datos)
        cortes, tope = azar.agrupar(con, "transferencias")
        print(f"actividad: cortes {cortes} y aparte las cuentas con más de {tope} envíos")

        marcadores = marcar(datos)
        for nombre, marcadas in marcadores.items():
            for semilla in range(VECES):
                barajado = ids[np.random.default_rng(semilla).permutation(y) == 1]
                filas.append(fila("ensayo", nombre, "completa", semilla, azar.comparar(con, marcadas, barajado)))
        for agrupacion in azar.AGRUPACIONES:
            r = azar.comparar(con, marcadores["ACH"], ids[y == 1], agrupacion)
            filas.append(fila("control", "ACH", agrupacion, None, r))

    tabla = pd.DataFrame(filas)
    SALIDA.mkdir(parents=True, exist_ok=True)
    tabla.to_csv(SALIDA / "comprobacion.csv", index=False)

    ensayo = tabla[tabla["prueba"] == "ensayo"].groupby("marcador", sort=False).agg(
        lift=("lift", "median"), falsas=("p", lambda p: (p < 0.05).sum()))
    print(f"\nEnsayo, barajado {VECES} veces (lift mediano y veces con p < 0,05):")
    for nombre, f in ensayo.iterrows():
        print(f"  {nombre:15} {f['lift']:.2f}   {int(f['falsas'])} de {VECES}")
    bien = ensayo["lift"].between(0.85, 1.15).all() and (ensayo["falsas"] <= 3).all()
    print("  sale al nivel del azar" if bien else "  REVISAR: tenía que salir al nivel del azar")

    print("\nControl con el blanqueo real: ACH (lift, lift de cada día y p):")
    for _, f in tabla[tabla["prueba"] == "control"].iterrows():
        print(f"  señuelos {f['agrupacion']:9} {f['lift']:.2f}   {f['lift_por_dia']}   p {f['p']:.2g}")
    alto = tabla.query("prueba == 'control' and agrupacion == 'completa'")["lift"].iloc[0] > 2
    print("  sigue muy por encima del azar" if alto else "  REVISAR: tenía que seguir muy por encima del azar")
    print(f"\nResultados en {(SALIDA / 'comprobacion.csv').relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
