"""Paso 12: pasar las reglas congeladas por una réplica (LI-Small o HI-Medium), una sola vez cada una.

Antes comprueba la congelación, igual que el paso 11, y el orden del plan: primero la prueba de
HI-Small, después LI-Small y al final HI-Medium. Después:

1. Sin mirar etiquetas, cada regla corre en un proceso aparte y guarda lo que marca en datos/marcas/.
   Si una falla (por ejemplo, por memoria), todavía no se ha visto nada: se vuelve a lanzar y solo
   corren las que faltan.
2. Pide las etiquetas y mide cada regla con sus señuelos, con Holm entre las congeladas. Calcula el
   Kendall entre el orden de las reglas aquí y en la prueba de HI-Small (H4). Con HI-Medium, que es
   la última, cierra también H1 y H5.
3. Escribe experimentos/prueba/<conjunto>.json. Con ese fichero la réplica ya no se puede repetir.

Uso: uv run python pasos/12_probar_replicas.py --conjunto li_small
     uv run python pasos/12_probar_replicas.py --conjunto hi_medium
     uv run python pasos/12_probar_replicas.py --ensayo
     (el ensayo no abre ninguna réplica: usa el ajuste de HI-Small, baraja las etiquetas y compara
     con el ensayo del paso 11)
"""

import argparse
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import kendalltau

from fraudguard.carga import abrir
from fraudguard.etiquetas import etiquetas
from fraudguard.evaluacion import azar, comprobar_congelacion
from fraudguard.reglas import REGLAS, alertas, marcadas

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = "experimentos/prueba"
REGISTRO = RAIZ / "registro" / "reglas.csv"
MARCAS = RAIZ / "datos" / "marcas"
TEMPORAL = RAIZ / "datos" / "temporal"  # donde DuckDB deja lo que no le cabe en memoria
ETIQUETA_GIT = "freeze-v1"
# Lo mismo que en el paso 11
CONGELADOS = ["src", "pasos/08_medir_reglas.py", "pasos/09_elegir_modelo_blanqueo.py", "pasos/11_probar_blanqueo.py",
              "pasos/12_probar_replicas.py", "experimentos/blanqueo/eleccion.json", "documentacion/plan_evaluacion.md",
              "pyproject.toml", "uv.lock"]
ANTES = {"li_small": "hi_small", "hi_medium": "li_small"}  # qué tiene que estar hecho antes
MEDIDAS = {"": {}, "mismo_dia_": {"agrupacion": "dia"}}


def congeladas():
    registro = pd.read_csv(REGISTRO).sort_values(["codigo", "version"])
    ultima = registro.groupby("codigo").tail(1)
    return {f["codigo"]: json.loads(f["parametros"]) for _, f in ultima.iterrows() if f["estado"] == "se queda"}


def marcar_una(conjunto, periodo, codigo, abrir_prueba, destino):
    """Lo que hace cada proceso: corre una regla y guarda las transferencias que marca."""
    if abrir_prueba:
        comprobar_congelacion(RAIZ, ETIQUETA_GIT, "registro/reglas.csv", CONGELADOS, f"{CARPETA}/{conjunto}.json")
    TEMPORAL.mkdir(parents=True, exist_ok=True)
    destino.parent.mkdir(parents=True, exist_ok=True)
    inicio = time.perf_counter()
    with duckdb.connect(config={"temp_directory": str(TEMPORAL)}) as con:
        abrir(con, conjunto, periodo, REGLAS[codigo].memoria, abrir_prueba)
        tabla = alertas(con, REGLAS[codigo], congeladas()[codigo])
    # Se escribe con otro nombre y se renombra al final, para que un fallo no deje un fichero a medias
    parcial = destino.with_suffix(".parcial")
    pd.DataFrame({"id": marcadas(tabla)}, dtype="int64").to_parquet(parcial, index=False)
    destino.with_suffix(".json").write_text(json.dumps({"alertas": len(tabla), "segundos": round(time.perf_counter() - inicio, 1)}))
    parcial.rename(destino)


def kendall(a, b):
    """El Kendall entre dos órdenes de las mismas reglas, por su lift."""
    tau, p = kendalltau(a, b)
    return {"tau": round(float(tau), 3), "p": float(p)}


def h1_y_h5(replicas, hi_small):
    """H1: reglas que pasan en las dos réplicas. H5: cada una de ellas sigue pasando solo con ACH en HI-Small."""
    pasa = lambda lift, p_holm: (lift or 0) > 1 and p_holm is not None and p_holm < 0.05
    en_todas = [c for c in replicas[0] if all(pasa(r[c]["lift"], r[c]["p_holm"]) for r in replicas)]
    ach = {c: {"ach_lift": hi_small[c]["ach_lift"], "ach_p_holm": hi_small[c]["ach_p_holm"],
               "pasa": pasa(hi_small[c]["ach_lift"], hi_small[c]["ach_p_holm"])} for c in en_todas}
    return {"h1": {"reglas": en_todas, "cumple": bool(en_todas)},
            "h5": {"reglas": ach, "cumple": bool(en_todas) and all(r["pasa"] for r in ach.values())}}


def main():
    argumentos = argparse.ArgumentParser()
    argumentos.add_argument("--conjunto", choices=["li_small", "hi_medium"])
    argumentos.add_argument("--ensayo", action="store_true")
    argumentos.add_argument("--marcar", help="solo lo usa el propio paso para lanzar cada regla aparte")
    argumentos.add_argument("--periodo", default="réplica")
    args = argumentos.parse_args()

    if args.ensayo:
        conjunto, periodo, abrir_prueba, nombre = "hi_small", "ajuste", False, "replica"
        carpeta = RAIZ / CARPETA / "ensayo"
    elif args.conjunto:
        conjunto, periodo, abrir_prueba, nombre = args.conjunto, "réplica", True, args.conjunto
        carpeta = RAIZ / CARPETA
    else:
        argumentos.error("hace falta --conjunto o --ensayo")
    marcas = MARCAS / ("ensayo" if args.ensayo else conjunto)

    if args.marcar:
        marcar_una(conjunto, periodo, args.marcar, abrir_prueba, marcas / f"{args.marcar}.parquet")
        return

    referencia = carpeta / "hi_small.json"
    if not args.ensayo:
        anterior = carpeta / f"{ANTES[conjunto]}.json"
        if not anterior.exists():
            raise SystemExit(f"Primero hay que hacer {anterior.relative_to(RAIZ)}: el orden es HI-Small, LI-Small y HI-Medium")
        commit = comprobar_congelacion(RAIZ, ETIQUETA_GIT, "registro/reglas.csv", CONGELADOS, f"{CARPETA}/{conjunto}.json")
    else:
        commit = "ensayo"
        if not referencia.exists():
            raise SystemExit("Primero hay que hacer el ensayo del paso 11")
    reglas = congeladas()

    # 1. Sin etiquetas: cada regla en su proceso; las que ya están guardadas no se repiten (en el ensayo, sí)
    if args.ensayo:
        shutil.rmtree(marcas, ignore_errors=True)
    marcas.mkdir(parents=True, exist_ok=True)
    for codigo in reglas:
        fichero = marcas / f"{codigo}.parquet"
        if not fichero.exists():
            orden = [sys.executable, __file__, "--marcar", codigo, "--periodo", periodo]
            orden += ["--ensayo"] if args.ensayo else ["--conjunto", conjunto]
            if subprocess.run(orden).returncode != 0:
                raise SystemExit(f"{codigo} ha fallado. No se ha pedido ninguna etiqueta: se puede volver a lanzar "
                                 "y solo correrán las reglas que faltan.")
        print(f"  {codigo}: {json.loads(fichero.with_suffix('.json').read_text())}", flush=True)

    # 2. Con etiquetas
    motivo = "probar el paso 12 (ensayo, barajado)" if args.ensayo else f"réplica final {ETIQUETA_GIT}"
    marcas_y = etiquetas(conjunto, periodo, motivo=motivo, abrir_prueba=abrir_prueba)
    y = marcas_y["es_blanqueo"].to_numpy()
    if args.ensayo:
        y = np.random.default_rng(0).permutation(y)
    positivos = marcas_y.loc[y == 1, "id"].to_numpy()

    filas = []
    with duckdb.connect(config={"temp_directory": str(TEMPORAL)}) as con:
        abrir(con, conjunto, periodo, 0, abrir_prueba)
        azar.agrupar(con, "(SELECT * FROM transferencias WHERE medir)")
        for codigo in reglas:
            ids = pd.read_parquet(marcas / f"{codigo}.parquet")["id"].to_numpy()
            fila = {"regla": codigo, **json.loads((marcas / f"{codigo}.json").read_text())}
            for prefijo, opciones in MEDIDAS.items():
                r = azar.comparar(con, ids, positivos, **opciones)
                fila |= {f"{prefijo}marcadas": r["marcadas"], f"{prefijo}aciertos": r["aciertos"],
                         f"{prefijo}esperados": round(r["esperados"], 1), f"{prefijo}lift": round(r["lift"], 3),
                         f"{prefijo}p": r["p"]}
                if prefijo == "":
                    fila |= {"lift_por_dia": " ".join(f"{d['lift']:.2f}" for d in r["por_dia"]),
                             "marcadas_por_acierto": round(r["por_acierto"], 1), "cuentas": r["cuentas"]}
            filas.append(fila)
    tabla = pd.DataFrame(filas)
    for prefijo in MEDIDAS:
        tabla[f"{prefijo}p_holm"] = azar.holm(tabla[f"{prefijo}p"])
    tabla = tabla.fillna({"lift": 0, "mismo_dia_lift": 0})

    hi_small = {f["regla"]: f for f in json.loads(referencia.read_text(encoding="utf-8"))["reglas"] if f["congelada"]}
    resultado = {
        "etiqueta_git": ETIQUETA_GIT, "commit": commit, "fecha": datetime.now().isoformat(timespec="seconds"),
        "conjunto": conjunto, "periodo": periodo, "transferencias": int(len(y)), "blanqueo": int(y.sum()),
        "pasan": [f["regla"] for _, f in tabla.iterrows() if f["lift"] > 1 and f["p_holm"] < 0.05],
        "h4": {**kendall([hi_small[c]["lift"] or 0 for c in reglas], tabla["lift"].tolist()), "minimo": 0.6},
        "reglas": tabla.to_dict(orient="records"),
    }
    resultado["h4"]["cumple"] = resultado["h4"]["tau"] >= 0.6

    # La última réplica cierra H1, H4 y H5
    if conjunto == "hi_medium":
        li_small = json.loads((carpeta / "li_small.json").read_text(encoding="utf-8"))
        replicas = [{f["regla"]: f for f in r["reglas"]} for r in (li_small, resultado)]
        resultado |= h1_y_h5(replicas, hi_small)
        resultado["h4_cumple"] = bool(li_small["h4"]["cumple"] and resultado["h4"]["cumple"])

    carpeta.mkdir(parents=True, exist_ok=True)
    tabla.to_csv(carpeta / f"{nombre}_reglas.csv", index=False)
    destino = carpeta / f"{nombre}.json"
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=2, default=float) + "\n", encoding="utf-8")
    print(tabla[["regla", "alertas", "lift", "lift_por_dia", "p_holm", "mismo_dia_lift"]].to_string(index=False))
    print(json.dumps({k: v for k, v in resultado.items() if k != "reglas"}, ensure_ascii=False, indent=2, default=float))
    print(f"Resultados en {destino.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
