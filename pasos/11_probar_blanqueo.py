"""Paso 11: abrir la prueba final de blanqueo en HI-Small, una sola vez.

Antes comprueba que todo sigue como se congeló en la etiqueta de git freeze-v1 y que la prueba no se
ha abierto ya. Después, por este orden:

1. Sin mirar etiquetas, saca las alertas de cada regla y las variables de H3. Si algo falla aquí,
   todavía no se ha visto nada y se puede repetir.
2. Pide las etiquetas y los patrones, y mide cada regla (Holm entre las congeladas), H2, H3, H5, H6,
   la robustez con señuelos solo del mismo día y qué tipologías toca cada regla.
3. Escribe experimentos/prueba/hi_small.json. Con ese fichero la prueba ya no se puede repetir.

Uso: uv run python pasos/11_probar_blanqueo.py
     uv run python pasos/11_probar_blanqueo.py --ensayo
     (el ensayo no abre la prueba: mide en ajuste, entrena con diseño y baraja las etiquetas)
"""

import json
import sys
from datetime import datetime
from pathlib import Path

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import xgboost
from scipy.stats import fisher_exact
from sklearn.metrics import precision_recall_curve

from fraudguard import blanqueo
from fraudguard.carga import abrir
from fraudguard.etiquetas import etiquetas, patrones
from fraudguard.evaluacion import azar, comprobar_congelacion, pr_auc, remuestreos, roc_auc
from fraudguard.reglas import REGLAS, alertas, marcadas

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = "experimentos/prueba"
REGISTRO = RAIZ / "registro" / "reglas.csv"
ELECCION = RAIZ / "experimentos" / "blanqueo" / "eleccion.json"
ETIQUETA_GIT = "freeze-v1"
# Lo que no puede haber cambiado desde la congelación
CONGELADOS = ["src", "pasos/08_medir_reglas.py", "pasos/09_elegir_modelo_blanqueo.py", "pasos/11_probar_blanqueo.py",
              "pasos/12_probar_replicas.py", "experimentos/blanqueo/eleccion.json", "documentacion/plan_evaluacion.md",
              "pyproject.toml", "uv.lock"]
# Se miden aparte, sin entrar en Holm: R00 para comparar y R05-R06 para la pareja de H2
REFERENCIAS = ["R00", "R05", "R06"]
PAREJAS = [("R05", "R06"), ("R07", "R08")]
# Cada medida de una regla: los señuelos de siempre, solo del mismo día, solo ACH (H5) y sin el blanqueo con patrón (H6)
MEDIDAS = {"": {}, "mismo_dia_": {"agrupacion": "dia"}, "ach_": {"solo_ach": True}, "sin_patron_": {}}


def reglas_de_la_prueba():
    """Las reglas congeladas (las que se quedaron en ajuste) y las de referencia, {código: parámetros}."""
    registro = pd.read_csv(REGISTRO).sort_values(["codigo", "version"])
    ultima = registro.groupby("codigo").tail(1).set_index("codigo")
    congeladas = {c: json.loads(f["parametros"]) for c, f in ultima.iterrows() if f["estado"] == "se queda"}
    referencias = {c: json.loads(ultima.loc[c, "parametros"]) for c in REFERENCIAS}
    return congeladas, referencias


def alertas_de(periodo, reglas, abrir_prueba):
    """Las alertas de cada regla en el periodo, cada una con su propia memoria."""
    tablas = {}
    for codigo, parametros in reglas.items():
        with duckdb.connect() as con:
            abrir(con, "hi_small", periodo, REGLAS[codigo].memoria, abrir_prueba)
            tablas[codigo] = alertas(con, REGLAS[codigo], parametros)
        print(f"  {codigo}: {len(tablas[codigo]):,} alertas", flush=True)
    return tablas


def variables(periodo, reglas, abrir_prueba=False, marcas=None):
    """Las variables de H3 en el periodo, con una columna por regla congelada."""
    with duckdb.connect() as con:
        abrir(con, "hi_small", periodo, blanqueo.HORAS // 24, abrir_prueba)
        tabla = blanqueo.variables(con)
    marcas = marcas or blanqueo.marcar("hi_small", periodo, reglas, abrir_prueba)
    for codigo in reglas:
        tabla[codigo] = tabla["id"].isin(marcas[codigo]).astype(int)
    return tabla


def leer_y(tabla, periodo, motivo, ensayo, abrir_prueba=False):
    marcas = etiquetas("hi_small", periodo, motivo=motivo, abrir_prueba=abrir_prueba)
    assert (tabla["id"].to_numpy() == marcas["id"].to_numpy()).all()
    y = marcas["es_blanqueo"].to_numpy()
    return np.random.default_rng(0).permutation(y) if ensayo else y


def medir_reglas(con, tablas, positivos, con_patron, congeladas):
    """Una fila por regla con cada medida. Holm solo entre las congeladas."""
    filas = []
    for codigo, tabla in tablas.items():
        ids = marcadas(tabla)
        fila = {"regla": codigo, "congelada": codigo in congeladas, "alertas": len(tabla)}
        for prefijo, opciones in MEDIDAS.items():
            quitar = con_patron if prefijo == "sin_patron_" else ()
            r = azar.comparar(con, ids, positivos, quitar=quitar, **opciones)
            fila |= {f"{prefijo}marcadas": r["marcadas"], f"{prefijo}aciertos": r["aciertos"],
                     f"{prefijo}esperados": round(r["esperados"], 1), f"{prefijo}lift": round(r["lift"], 3),
                     f"{prefijo}p": r["p"]}
            if prefijo == "":
                fila |= {"lift_por_dia": " ".join(f"{d['lift']:.2f}" for d in r["por_dia"]),
                         "marcadas_por_acierto": round(r["por_acierto"], 1), "cuentas": r["cuentas"]}
        filas.append(fila)
    tabla = pd.DataFrame(filas)
    for prefijo in MEDIDAS:
        tabla[f"{prefijo}p_holm"] = np.nan
        tabla.loc[tabla["congelada"], f"{prefijo}p_holm"] = azar.holm(tabla.loc[tabla["congelada"], f"{prefijo}p"])
    return tabla


def h2(base, contexto, positivos):
    """Dentro de las alertas de la regla base, las que conserva el contexto frente a las que descarta.

    Una alerta acierta si alguna de las transferencias que la justifican es blanqueo. Fisher de una
    cola: ¿aciertan más las conservadas? También cuenta el blanqueo que se pierde al poner el contexto.
    """
    positivos = set(positivos)
    conservada = base["disparo"].isin(set(contexto["disparo"]))
    acierta = base["justifican"].map(lambda ids: any(i in positivos for i in ids))
    tabla = [[int((conservada & acierta).sum()), int((conservada & ~acierta).sum())],
             [int((~conservada & acierta).sum()), int((~conservada & ~acierta).sum())]]
    p = float(fisher_exact(tabla, alternative="greater")[1])
    encontrado = set(marcadas(base)) & positivos
    return {"conservadas": {"aciertan": tabla[0][0], "no_aciertan": tabla[0][1]},
            "descartadas": {"aciertan": tabla[1][0], "no_aciertan": tabla[1][1]}, "p": p,
            "blanqueo_base": len(encontrado), "blanqueo_perdido": len(encontrado - set(marcadas(contexto)))}


def importancia(modelos, X):
    """Cuánto pesa cada variable: la media del valor SHAP sin signo, promediada entre los modelos."""
    matriz = xgboost.DMatrix(X)
    valores = np.mean([np.abs(m.get_booster().predict(matriz, pred_contribs=True)[:, :-1]).mean(axis=0)
                       for m in modelos], axis=0)
    return {c: round(float(v), 4) for c, v in sorted(zip(X.columns, valores), key=lambda cv: -cv[1])}


def tipologias(tablas, con_patron):
    """Cuántos intentos de cada tipología toca cada regla (al menos una transferencia marcada)."""
    totales = con_patron.groupby("tipologia")["intento"].nunique()
    tocados = {}
    for codigo, tabla in tablas.items():
        dentro = con_patron[con_patron["id"].isin(set(marcadas(tabla)))]
        tocados[codigo] = dentro.groupby("tipologia")["intento"].nunique().reindex(totales.index, fill_value=0).astype(int).to_dict()
    return {"intentos": totales.astype(int).to_dict(), "tocados": tocados}


def intervalos(y, puntos, n=1000):
    """La PR-AUC de cada opción y las diferencias (d) - (a) y (d) - (c), con su intervalo del 95 %.

    Usa los mismos remuestreos que evaluacion.intervalo y evaluacion.diferencia y da lo mismo que
    ellas, pero calcula cada PR-AUC una sola vez por remuestreo.
    """
    muestras = {o: [] for o in puntos}
    for i in remuestreos(y, n):
        for o, s in puntos.items():
            muestras[o].append(pr_auc(y[i], s[i]))

    def resumen(valor, valores):
        return {"valor": round(valor, 4), "inf": round(float(np.percentile(valores, 2.5)), 4),
                "sup": round(float(np.percentile(valores, 97.5)), 4)}

    salida = {o: resumen(pr_auc(y, puntos[o]), muestras[o]) for o in puntos}
    for a, b in [("d", "a"), ("d", "c")]:
        salida[f"{a}_menos_{b}"] = resumen(pr_auc(y, puntos[a]) - pr_auc(y, puntos[b]),
                                           np.subtract(muestras[a], muestras[b]))
    return salida


def main():
    ensayo = "--ensayo" in sys.argv
    carpeta = RAIZ / CARPETA / ("ensayo" if ensayo else "")
    if ensayo:
        commit, periodo, abrir_prueba, entreno = "ensayo", "ajuste", False, ["diseño"]
    else:
        commit = comprobar_congelacion(RAIZ, ETIQUETA_GIT, "registro/reglas.csv", CONGELADOS, f"{CARPETA}/hi_small.json")
        periodo, abrir_prueba, entreno = "prueba", True, ["diseño", "ajuste"]
    congeladas, referencias = reglas_de_la_prueba()
    eleccion = json.loads(ELECCION.read_text(encoding="utf-8"))
    assert list(eleccion["reglas"]) == list(congeladas), "la elección de H3 no usa las reglas congeladas"

    # 1. Sin etiquetas
    print(f"Alertas en {periodo}:")
    tablas = alertas_de(periodo, {**congeladas, **referencias}, abrir_prueba)
    print("Variables de H3")
    prueba = variables(periodo, congeladas, abrir_prueba, {c: set(marcadas(tablas[c])) for c in congeladas})
    entrenos = [variables(p, congeladas) for p in entreno]

    # 2. Con etiquetas
    motivo = "probar el paso 11 (ensayo, barajado)" if ensayo else f"prueba final {ETIQUETA_GIT}"
    y = leer_y(prueba, periodo, motivo, ensayo, abrir_prueba)
    y_entreno = np.concatenate([leer_y(t, p, motivo if ensayo else "reentrenar H3 para la prueba final", ensayo)
                                for t, p in zip(entrenos, entreno)])
    entreno_tabla = pd.concat(entrenos, ignore_index=True)
    positivos = prueba.loc[y == 1, "id"].to_numpy()
    intentos = patrones("hi_small", periodo, motivo=motivo, abrir_prueba=abrir_prueba)
    con_patron = intentos["id"].unique()

    with duckdb.connect() as con:
        abrir(con, "hi_small", periodo, 0, abrir_prueba)
        azar.agrupar(con, "(SELECT * FROM transferencias WHERE medir)")
        reglas = medir_reglas(con, tablas, positivos, con_patron, congeladas)

    resultado = {
        "etiqueta_git": ETIQUETA_GIT, "commit": commit, "fecha": datetime.now().isoformat(timespec="seconds"),
        "periodo": periodo, "transferencias": int(len(y)), "blanqueo": int(y.sum()),
        "blanqueo_con_patron": int(len(set(con_patron) & set(positivos))),
        "reglas_congeladas": list(congeladas),
    }

    # H2: las dos parejas, con Holm entre ellas
    resultado["h2"] = {f"{b}-{c}": h2(tablas[b], tablas[c], positivos) for b, c in PAREJAS}
    for (pareja, r), p_holm in zip(resultado["h2"].items(), azar.holm([r["p"] for r in resultado["h2"].values()])):
        b, c = pareja.split("-")
        lift = reglas.set_index("regla")["lift"]
        r |= {"p_holm": float(p_holm), "lift_base": float(lift[b]), "lift_contexto": float(lift[c]),
              "cumple": bool(p_holm < 0.05 and lift[c] > lift[b])}

    # H3: las cuatro opciones, reentrenadas con todo lo anterior a la prueba
    print("H3: entrenando y midiendo")
    puntos, h3 = {}, {"opciones": {}}
    for opcion, elegida in eleccion["opciones"].items():
        candidato = elegida["candidato"]
        if candidato["familia"] == "reglas":
            puntos[opcion] = blanqueo.contar(prueba, congeladas)
        else:
            columnas = congeladas if opcion == "d" else ()
            X_entreno, X = blanqueo.preparar(entreno_tabla, columnas), blanqueo.preparar(prueba, columnas)
            modelos = blanqueo.entrenar(candidato, X_entreno, y_entreno)
            puntos[opcion] = blanqueo.puntuar(modelos, X)
            if candidato["familia"] == "xgboost":
                h3.setdefault("importancia", {})[opcion] = importancia(modelos, X)
        h3["opciones"][opcion] = {"candidato": candidato["nombre"], "roc_auc": round(roc_auc(y, puntos[opcion]), 4)}
        print(f"  {opcion}: PR-AUC {pr_auc(y, puntos[opcion]):.4f}", flush=True)
    print("H3: intervalos con 1.000 remuestreos")
    rangos = intervalos(y, puntos)
    for opcion in puntos:
        h3["opciones"][opcion]["pr_auc"] = rangos[opcion]
    h3["d_menos_a"], h3["d_menos_c"] = rangos["d_menos_a"], rangos["d_menos_c"]
    h3["suelo"] = round(float(y.mean()), 5)
    h3["cumple"] = h3["d_menos_a"]["inf"] > 0
    resultado["h3"] = h3

    # H6: al menos una regla congelada supera al azar sin el blanqueo con patrón
    sin_patron = reglas[reglas["congelada"]]
    resultado["h6_cumple"] = bool(((sin_patron["sin_patron_lift"] > 1) & (sin_patron["sin_patron_p_holm"] < 0.05)).any())
    resultado["tipologias"] = tipologias(tablas, intentos)
    resultado["reglas"] = reglas.astype(object).where(reglas.notna(), None).to_dict(orient="records")

    # La curva de precisión y exhaustividad de las cuatro opciones
    (carpeta / "figuras").mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7, 5))
    for opcion in puntos:
        precision, exhaustividad, _ = precision_recall_curve(y, puntos[opcion])
        ax.plot(exhaustividad, precision, label=f"({opcion}) {h3['opciones'][opcion]['candidato']} "
                                                f"(PR-AUC {h3['opciones'][opcion]['pr_auc']['valor']:.3f})")
    ax.axhline(y.mean(), color="grey", ls="--", label=f"azar ({y.mean():.4f})")
    ax.set(xlabel="Exhaustividad (blanqueo encontrado)", ylabel="Precisión (alertas que son blanqueo)",
           title="Prueba final de HI-Small: H3")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(carpeta / "figuras" / "h3_pr.png", dpi=150)
    plt.close(fig)

    # El resultado se escribe al final: su existencia es lo que impide repetir la prueba
    reglas.to_csv(carpeta / "hi_small_reglas.csv", index=False)
    destino = carpeta / "hi_small.json"
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=2, default=float) + "\n", encoding="utf-8")
    columnas = ["regla", "alertas", "lift", "p_holm", "mismo_dia_lift", "ach_lift", "ach_p_holm", "sin_patron_lift", "sin_patron_p_holm"]
    print(reglas[columnas].to_string(index=False))
    print(json.dumps({k: resultado[k] for k in ("h2", "h3", "h6_cumple")}, ensure_ascii=False, indent=2, default=float))
    print(f"Resultados en {destino.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
