"""Paso 14: el examen de la segunda ronda (documentacion/plan_evaluacion_v2.md).

Antes de congelar, sin pedir nada:
- --troceo: en la réplica de HI-Medium, cada regla del examen tiene que dar exactamente lo mismo
  por trozos (de 7 días, y de 1 día los dos últimos) que de una vez. La que no, no se trocea.
- --escala: cuánto tarda y cuánta memoria usa cada regla con una semana de HI-Large. Es la última
  semana de su historia (del 22 al 28/8), para no tocar el examen, y se calcula lo que tardaría la
  semana más cargada del examen. Si pasa de una hora o se queda sin memoria, se va a Codespaces.
- --ensayo: todo el examen con el ajuste de HI-Small y el blanqueo barajado: tiene que salir al
  nivel del azar.

El examen (--conjunto), con freeze-v2 puesto y una sola vez, en orden: LI-Medium, HI-Large y
LI-Large. Como el paso 12, primero cada regla marca en un proceso aparte, sin ver nada, y guarda
lo que marca en datos/marcas/segunda/ (los Large, por semanas); si algo falla, se relanza y solo
corre lo que falta. Después se pide el blanqueo por la puerta y se mide todo: lift, p y Holm de las
nuevas que se quedan (con R18 en los Large) y de las 8 de freeze-v1, H9, H10 y H11, el lift por
semana en los Large y lo mismo con señuelos solo del mismo día.

Uso: uv run python pasos/14_examinar_segunda_ronda.py --troceo
     uv run python pasos/14_examinar_segunda_ronda.py --escala
     uv run python pasos/14_examinar_segunda_ronda.py --ensayo
     uv run python pasos/14_examinar_segunda_ronda.py --conjunto li_medium
"""

import argparse
import json
import resource
import shutil
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import fisher_exact, kendalltau

from fraudguard.carga import PREPARADOS, abrir
from fraudguard.carga import trozos
from fraudguard.etiquetas import etiquetas, patrones
from fraudguard.evaluacion import azar, comprobar_congelacion
from fraudguard.reglas import REGLAS, alertas, marcadas
from fraudguard.reglas.nuevas import NUEVAS

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = "experimentos/segunda"
REGISTRO = RAIZ / "registro" / "reglas.csv"
MARCAS = RAIZ / "datos" / "marcas" / "segunda"
TEMPORAL = RAIZ / "datos" / "temporal"  # donde DuckDB deja lo que no le cabe en memoria
PRUEBA_HI_SMALL = RAIZ / "experimentos" / "prueba" / "hi_small.json"
ETIQUETA_GIT = "freeze-v2"
CONGELADOS = ["src", "pasos/08_medir_reglas.py", "pasos/14_examinar_segunda_ronda.py", "documentacion/plan_evaluacion.md",
              "documentacion/plan_evaluacion_v2.md", "pyproject.toml", "uv.lock"]
ORDEN = ["li_medium", "hi_large", "li_large"]
LARGE = {"hi_large", "li_large"}
DIAS = 7  # cada trozo de los Large
SEMANA_DE_ESCALA = (date(2022, 8, 22), date(2022, 8, 29))
UNA_HORA = 3600
MEDIDAS = {"": {}, "mismo_dia_": {"agrupacion": "dia"}}
FUENTES_H11 = ("R01", "R03", "R08")
APARTE = True  # cada regla en su proceso; las pruebas lo apagan


# ---------- Qué se examina ----------

def de_la_segunda(codigo, version):
    return codigo in NUEVAS and version == NUEVAS[codigo].version


def reglas_del_examen(conjunto, pendientes=False):
    """{nombre: (regla, parámetros, grupo)}. Las 8 de freeze-v1 con sus versiones de entonces, las
    nuevas que se quedaron en ajuste y, en los Large, las cuatro variantes de R18. Con pendientes
    (para comprobar el troceo antes del ajuste) entran también las elegidas en diseño, y R18."""
    registro = pd.read_csv(REGISTRO).sort_values(["codigo", "version"])
    segunda = pd.Series([de_la_segunda(c, v) for c, v in zip(registro["codigo"], registro["version"])], index=registro.index)
    examen = {}
    for _, f in registro[~segunda & (registro["estado"] == "se queda")].iterrows():
        examen[f"{f['codigo']} v{f['version']}"] = (REGLAS[f["codigo"]], json.loads(f["parametros"]), "antiguas")
    estados = ["se queda", "elegida en diseño"] if pendientes else ["se queda"]
    for _, f in registro[segunda & registro["estado"].isin(estados)].iterrows():
        examen[f"{f['codigo']} v{f['version']}"] = (NUEVAS[f["codigo"]], json.loads(f["parametros"]), "nuevas")
    if conjunto in LARGE or pendientes:
        for v in NUEVAS["R18"].variantes:
            examen[f"R18 {v['medida']} x{v['veces']}"] = (NUEVAS["R18"], v, "nuevas")
    return examen


def fichero(nombre):
    return nombre.replace(" ", "_")


def conectar():
    TEMPORAL.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(config={"temp_directory": str(TEMPORAL)})


def comparable(tabla):
    return {(a.momento, a.frase, a.disparo, tuple(sorted(a.justifican))) for a in tabla.itertuples()}


def por_trozos(con, conjunto, periodo, regla, p, dias, abrir_prueba, cuales=slice(None)):
    """Las alertas de la regla trozo a trozo, con la historia que necesita cada uno."""
    primeras = trozos.primeras(con, conjunto, periodo, regla.memoria,
                               TEMPORAL / f"{conjunto}_{periodo}_primeras_{regla.memoria}.parquet", abrir_prueba)
    partes = []
    for desde, hasta in trozos.trozos(con, conjunto, periodo, dias, abrir_prueba)[cuales]:
        trozos.abrir_trozo(con, conjunto, periodo, desde, hasta, regla.memoria, primeras, abrir_prueba)
        partes.append(alertas(con, regla, p))
    return pd.concat(partes, ignore_index=True)


def lanzar(orden):
    """Corre una parte en su propio proceso, para que la memoria se libere entre una regla y otra."""
    if not APARTE:
        return None
    return subprocess.run([sys.executable, __file__, *orden]).returncode


# ---------- Antes de congelar: el troceo ----------

def troceo_una(nombre, conjunto="hi_medium", salida=None):
    regla, p, _ = reglas_del_examen(conjunto, pendientes=True)[nombre]
    inicio = time.perf_counter()
    with conectar() as con:
        abrir(con, conjunto, "réplica", regla.memoria, abrir_prueba=True)
        entera = alertas(con, regla, p)
        semanas = por_trozos(con, conjunto, "réplica", regla, p, DIAS, True)
        # De 1 día solo los dos últimos, que son los que más historia dejan fuera del trozo
        dias = por_trozos(con, conjunto, "réplica", regla, p, 1, True, slice(-2, None))
        desde = pd.Timestamp(trozos.trozos(con, conjunto, "réplica", 1, True)[-2][0])
    resultado = {"regla": nombre, "alertas": len(entera), "marcadas": len(marcadas(entera)),
                 "igual_por_semanas": comparable(semanas) == comparable(entera),
                 "igual_por_dias": comparable(dias) == comparable(entera[entera["momento"] >= desde]),
                 "segundos": round(time.perf_counter() - inicio, 1)}
    destino = salida or RAIZ / CARPETA / "troceo" / f"{fichero(nombre)}.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(resultado, ensure_ascii=False))
    return resultado


def troceo(conjunto="hi_medium"):
    carpeta = RAIZ / CARPETA / "troceo"
    filas = []
    for nombre in reglas_del_examen(conjunto, pendientes=True):
        destino = carpeta / f"{fichero(nombre)}.json"
        if not destino.exists() and lanzar(["--troceo-una", nombre]) is None:
            troceo_una(nombre, conjunto)
        if not destino.exists():
            raise SystemExit(f"{nombre} ha fallado. Se puede volver a lanzar y solo correrán las que faltan.")
        filas.append(json.loads(destino.read_text()))
        f = filas[-1]
        print(f"  {nombre:22} por semanas {'igual' if f['igual_por_semanas'] else 'DISTINTA'}, "
              f"por días {'igual' if f['igual_por_dias'] else 'DISTINTA'}  ({f['segundos']} s)", flush=True)
    resumen = {"conjunto": conjunto, "fecha": datetime.now().isoformat(timespec="seconds"),
               "todas_iguales": all(f["igual_por_semanas"] and f["igual_por_dias"] for f in filas),
               "distintas": [f["regla"] for f in filas if not (f["igual_por_semanas"] and f["igual_por_dias"])],
               "reglas": filas}
    destino = RAIZ / CARPETA / f"troceo_{conjunto}.json"
    destino.write_text(json.dumps(resumen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Todas dan lo mismo por trozos." if resumen["todas_iguales"] else f"No dan lo mismo: {', '.join(resumen['distintas'])}")
    print(f"Resultado en {destino.relative_to(RAIZ)}")
    return resumen


# ---------- Antes de congelar: la escala ----------

def memoria_usada():
    """Lo máximo que ha ocupado este proceso, en GB (en macOS viene en bytes y en Linux en KB)."""
    pico = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(pico / (1024 ** 3 if sys.platform == "darwin" else 1024 ** 2), 2)


def escala_una(nombre, conjunto="hi_large", semana=SEMANA_DE_ESCALA):
    regla, p, _ = reglas_del_examen(conjunto, pendientes=True)[nombre]
    with conectar() as con:
        primeras = trozos.primeras(con, conjunto, "calentamiento", regla.memoria,
                                   TEMPORAL / f"{conjunto}_calentamiento_primeras_{regla.memoria}.parquet")
        inicio = time.perf_counter()
        trozos.abrir_trozo(con, conjunto, "calentamiento", *semana, regla.memoria, primeras)
        alertas(con, regla, p)  # solo cuenta el tiempo: lo que marca no se mira
        segundos = time.perf_counter() - inicio
    resultado = {"regla": nombre, "segundos": round(segundos, 1), "memoria_gb": memoria_usada()}
    print(json.dumps(resultado, ensure_ascii=False), flush=True)
    return resultado


def filas_por_semana(con, conjunto):
    """Cuántas transferencias tiene la semana de la escala y la semana más cargada del examen."""
    fichero_datos = PREPARADOS / f"{conjunto}_limpio.parquet"
    desde, hasta = SEMANA_DE_ESCALA
    medida = con.execute(f"SELECT count(*) FROM '{fichero_datos}' WHERE fecha_hora >= DATE '{desde}' "
                         f"AND fecha_hora < DATE '{hasta}'").fetchall()[0][0]
    semanas = trozos.trozos(con, conjunto, "réplica", DIAS, abrir_prueba=True)
    cuentas = [con.execute(f"SELECT count(*) FROM '{fichero_datos}' WHERE periodo = 'réplica' AND fecha_hora >= DATE '{a}' "
                           f"AND fecha_hora < DATE '{b}'").fetchall()[0][0] for a, b in semanas]
    return medida, max(cuentas)


def escala(conjunto="hi_large"):
    filas = []
    nombres = list(reglas_del_examen(conjunto, pendientes=True))
    for nombre in nombres:
        if APARTE:
            r = subprocess.run([sys.executable, __file__, "--escala-una", nombre], capture_output=True, text=True)
            linea = [l for l in r.stdout.splitlines() if l.startswith("{")]
            if r.returncode != 0 or not linea:
                filas.append({"regla": nombre, "segundos": None, "memoria_gb": None, "fallo": (r.stderr or "")[-400:]})
                print(f"  {nombre:22} HA FALLADO", flush=True)
                continue
            filas.append(json.loads(linea[-1]))
        else:
            filas.append(escala_una(nombre, conjunto))
        print(f"  {nombre:22} {filas[-1]['segundos']:>8} s  {filas[-1]['memoria_gb']} GB", flush=True)
    with conectar() as con:
        medida, mas_cargada = filas_por_semana(con, conjunto)
    total = sum(f["segundos"] or 0 for f in filas)
    factor = mas_cargada / medida if medida else float("nan")
    resumen = {
        "conjunto": conjunto, "semana": [str(d) for d in SEMANA_DE_ESCALA], "fecha": datetime.now().isoformat(timespec="seconds"),
        "transferencias_de_la_semana": medida, "transferencias_de_la_semana_mas_cargada": mas_cargada,
        "segundos": round(total, 1), "segundos_semana_mas_cargada": round(total * factor, 1),
        "fallos": [f["regla"] for f in filas if f.get("fallo")], "reglas": filas,
    }
    resumen["cabe_en_el_mac"] = not resumen["fallos"] and resumen["segundos_semana_mas_cargada"] <= UNA_HORA
    destino = RAIZ / CARPETA / f"escala_{conjunto}.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(resumen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Una semana: {total / 60:.1f} min; la más cargada del examen ({factor:.2f} veces más transferencias): "
          f"{total * factor / 60:.1f} min. {'Cabe en el Mac.' if resumen['cabe_en_el_mac'] else 'No cabe: el examen va a Codespaces.'}")
    print(f"Resultado en {destino.relative_to(RAIZ)}")
    return resumen


# ---------- El examen ----------

def marcar_una(conjunto, periodo, nombre, abrir_prueba, destino, trocear):
    """Lo que hace cada proceso: corre una regla y guarda lo que marca y sus alertas."""
    if abrir_prueba:
        comprobar_congelacion(RAIZ, ETIQUETA_GIT, "registro/reglas.csv", CONGELADOS, f"{CARPETA}/{conjunto}.json")
    regla, p, _ = reglas_del_examen(conjunto)[nombre]
    destino.parent.mkdir(parents=True, exist_ok=True)
    inicio = time.perf_counter()
    with conectar() as con:
        if trocear:
            tabla = por_trozos(con, conjunto, periodo, regla, p, DIAS, abrir_prueba)
        else:
            abrir(con, conjunto, periodo, regla.memoria, abrir_prueba)
            tabla = alertas(con, regla, p)
    # Se escribe con otro nombre y se renombra al final, para que un fallo no deje un fichero a medias
    tabla[["disparo", "momento", "justifican"]].to_parquet(destino.with_name(destino.stem + "_alertas.parquet"), index=False)
    destino.with_suffix(".json").write_text(json.dumps({"alertas": len(tabla), "segundos": round(time.perf_counter() - inicio, 1)}))
    parcial = destino.with_suffix(".parcial")
    pd.DataFrame({"id": marcadas(tabla)}, dtype="int64").to_parquet(parcial, index=False)
    parcial.rename(destino)


def kendall(a, b):
    tau, p = kendalltau(a, b)
    return {"tau": round(float(tau), 3), "p": float(p)}


def h9(tabla, transferencias, comparar_con_meta):
    """R10 v3 frente a R10 v2 y R13 v2 frente a R13, con los escalones del pre-registro."""
    filas = tabla.set_index("regla")
    resultado = {}
    for nueva, antigua in (("R10 v3", "R10 v2"), ("R13 v2", "R13 v1")):
        if nueva not in filas.index:
            resultado[nueva] = {"escalon": "sin evaluar", "motivo": "no pasó el ajuste"}
            continue
        n, a = filas.loc[nueva], filas.loc[antigua]
        datos = {c: {"media_por_alerta": f["media_por_alerta"], "mediana_por_alerta": f["mediana_por_alerta"],
                     "lift": f["lift"], "aciertos": f["aciertos"], "marcadas_por_acierto": f["marcadas_por_acierto"],
                     "alertas_por_dia": f["alertas_por_dia"], "parte_del_trafico": f["marcadas"] / transferencias}
                 for c, f in ((nueva, n), (antigua, a))}
        if nueva == "R10 v3":
            cumple = n["media_por_alerta"] < 20 and n["lift"] >= a["lift"]
            clara = n["media_por_alerta"] < 50 and n["lift"] >= a["lift"]
        else:
            cumple = n["marcadas"] < 0.01 * transferencias and n["lift"] >= 3
            clara = n["marcadas"] < 0.5 * a["marcadas"] and n["lift"] > a["lift"]
        escalon = "cumple" if cumple else "mejora clara" if clara else "no mejora"
        resultado[nueva] = {**datos, "escalon": escalon if comparar_con_meta else "réplica, sin escalón"}
    return resultado


def h11(alertas_por_regla, origenes, positivos, horas):
    """Las alertas de todas las reglas menos R13 y R13 v2: sube la que su cuenta, la que envía la
    transferencia que la dispara, hizo saltar R01, R03 o R08 en las horas anteriores. Acierta si
    alguna de sus marcas es blanqueo. Fisher de una cola: las que suben aciertan más."""
    todas = []
    for nombre, tabla in alertas_por_regla.items():
        if nombre.startswith("R13"):
            continue
        todas.append(tabla.assign(regla=nombre))
    todas = pd.concat(todas, ignore_index=True)
    todas["cuenta"] = todas["disparo"].map(origenes)
    marcas = todas["justifican"].explode()
    todas["acierta"] = marcas.isin(set(int(i) for i in positivos)).groupby(level=0).any().reindex(todas.index, fill_value=False)
    fuentes = todas.loc[todas["regla"].str.split(" ").str[0].isin(FUENTES_H11), ["cuenta", "momento"]]
    fuentes = fuentes.rename(columns={"momento": "fuente"}).sort_values("fuente")
    # La última alerta de una fuente sobre la misma cuenta, estrictamente antes
    cruce = pd.merge_asof(todas.reset_index().sort_values("momento"), fuentes, left_on="momento", right_on="fuente",
                          by="cuenta", allow_exact_matches=False, direction="backward").set_index("index").sort_index()
    todas["sube"] = (cruce["momento"] - cruce["fuente"] <= pd.Timedelta(hours=horas)).fillna(False).astype(bool)
    tabla = [[int((todas["sube"] & todas["acierta"]).sum()), int((todas["sube"] & ~todas["acierta"]).sum())],
             [int((~todas["sube"] & todas["acierta"]).sum()), int((~todas["sube"] & ~todas["acierta"]).sum())]]
    _, p = fisher_exact(tabla, alternative="greater")
    proporcion = lambda fila: fila[0] / sum(fila) if sum(fila) else None
    return {"horas": horas, "tabla": tabla, "aciertan_las_que_suben": proporcion(tabla[0]),
            "aciertan_las_demas": proporcion(tabla[1]), "p": float(p), "cumple": bool(p < 0.05)}


def lift_por_semana(por_dia, inicio):
    """El lift de cada semana del examen, sumando los aciertos y los esperados de sus días."""
    semanas = {}
    for d in por_dia:
        semana = (date.fromisoformat(d["dia"]) - inicio).days // DIAS
        a, e = semanas.get(semana, (0, 0.0))
        semanas[semana] = (a + d["aciertos"], e + d["esperados"])
    return " ".join(f"{a / e:.2f}" if e else "nan" for _, (a, e) in sorted(semanas.items()))


def examinar(conjunto, ensayo=False):
    if ensayo:
        datos, periodo, abrir_prueba, nombre = "hi_small", "ajuste", False, "ensayo"
        carpeta, marcas, commit = RAIZ / CARPETA / "ensayo", MARCAS / "ensayo", "ensayo"
        shutil.rmtree(marcas, ignore_errors=True)
    else:
        datos, periodo, abrir_prueba, nombre = conjunto, "réplica", True, conjunto
        carpeta, marcas = RAIZ / CARPETA, MARCAS / conjunto
        anteriores = ORDEN[:ORDEN.index(conjunto)]
        if any(not (carpeta / f"{c}.json").exists() for c in anteriores):
            raise SystemExit(f"Primero hay que examinar {', '.join(anteriores)}: el orden es LI-Medium, HI-Large y LI-Large")
        commit = comprobar_congelacion(RAIZ, ETIQUETA_GIT, "registro/reglas.csv", CONGELADOS, f"{CARPETA}/{conjunto}.json")
    # En el ensayo entran las reglas de los Large y se trocea, para probar también ese camino
    reglas = reglas_del_examen("hi_large" if ensayo else conjunto)
    trocear = ensayo or conjunto in LARGE

    # 1. Sin ver nada: cada regla en su proceso; lo ya guardado no se repite
    marcas.mkdir(parents=True, exist_ok=True)
    for regla in reglas:
        destino = marcas / f"{fichero(regla)}.parquet"
        if not destino.exists():
            orden = ["--marcar", regla, "--periodo", periodo] + (["--ensayo"] if ensayo else ["--conjunto", conjunto])
            codigo = lanzar(orden)
            if codigo is None and ensayo:
                marcar_ensayo(regla, destino)
            elif codigo is None:
                marcar_una(conjunto, periodo, regla, abrir_prueba, destino, trocear)
            elif codigo != 0:
                raise SystemExit(f"{regla} ha fallado. No se ha pedido nada: se puede volver a lanzar y solo correrán las que faltan.")
        print(f"  {regla}: {json.loads(destino.with_suffix('.json').read_text())}", flush=True)

    # 2. Ya con el blanqueo, que se pide por la puerta
    motivo = "ensayo del paso 14, barajado" if ensayo else f"examen de la segunda ronda, {ETIQUETA_GIT}"
    tabla_y = etiquetas(datos, periodo, motivo=motivo, abrir_prueba=abrir_prueba)
    y = tabla_y["es_blanqueo"].to_numpy()
    if ensayo:
        y = np.random.default_rng(0).permutation(y)
    positivos = tabla_y.loc[y == 1, "id"].to_numpy()
    intentos = patrones(datos, periodo, motivo=motivo, abrir_prueba=abrir_prueba)

    filas, alertas_por_regla = [], {}
    with conectar() as con:
        abrir(con, datos, periodo, 0, abrir_prueba)
        azar.agrupar(con, "(SELECT * FROM transferencias WHERE medir)")
        transferencias = con.execute("SELECT count(*) FROM grupos").fetchall()[0][0]
        inicio = con.execute("SELECT min(dia) FROM grupos").fetchall()[0][0]
        for regla, (_, _, grupo) in reglas.items():
            ids = pd.read_parquet(marcas / f"{fichero(regla)}.parquet")["id"].to_numpy()
            de_alertas = pd.read_parquet(marcas / f"{fichero(regla)}_alertas.parquet")
            alertas_por_regla[regla] = de_alertas
            fila = {"regla": regla, "grupo": grupo, **json.loads((marcas / f"{fichero(regla)}.json").read_text())}
            for prefijo, opciones in MEDIDAS.items():
                r = azar.comparar(con, ids, positivos, **opciones)
                fila |= {f"{prefijo}marcadas": r["marcadas"], f"{prefijo}aciertos": r["aciertos"],
                         f"{prefijo}esperados": round(r["esperados"], 1), f"{prefijo}lift": round(r["lift"], 3),
                         f"{prefijo}p": r["p"]}
                if prefijo == "":
                    dias = len(r["por_dia"])
                    fila |= {"lift_por_dia": " ".join(f"{d['lift']:.2f}" for d in r["por_dia"]),
                             "lift_por_semana": lift_por_semana(r["por_dia"], inicio),
                             "marcadas_por_acierto": round(r["por_acierto"], 1), "cuentas": r["cuentas"]}
            por_alerta = de_alertas["justifican"].map(len)
            fila |= {"media_por_alerta": round(fila["marcadas"] / fila["alertas"], 1) if fila["alertas"] else None,
                     "mediana_por_alerta": float(por_alerta.median()) if len(por_alerta) else None,
                     "alertas_por_dia": round(fila["alertas"] / max(1, dias), 1),
                     "intentos": int(intentos[intentos["id"].isin(ids)]["intento"].nunique()),
                     "formas": " ".join(sorted(intentos[intentos["id"].isin(ids)]["tipologia"].unique()))}
            filas.append(fila)
        disparos = pd.concat([t["disparo"] for t in alertas_por_regla.values()]).unique()
        azar.lista(con, "disparos", disparos)
        origenes = dict(con.execute("SELECT g.id, g.origen FROM grupos g JOIN disparos d USING (id)").fetchall())
    tabla = pd.DataFrame(filas)
    # Holm por grupos: las nuevas que se quedan (con R18 en los Large) y las 8 antiguas
    for prefijo in MEDIDAS:
        for grupo in ("nuevas", "antiguas"):
            elegidas = tabla["grupo"] == grupo
            if elegidas.any():
                tabla.loc[elegidas, f"{prefijo}p_holm"] = azar.holm(tabla.loc[elegidas, f"{prefijo}p"])
    tabla = tabla.fillna({"lift": 0, "mismo_dia_lift": 0})
    tabla["pasa"] = (tabla["lift"] > 1) & (tabla["p_holm"] < 0.05)

    antiguas = tabla[tabla["grupo"] == "antiguas"]
    prueba = {f["regla"]: f for f in json.loads(PRUEBA_HI_SMALL.read_text(encoding="utf-8"))["reglas"] if f["congelada"]}
    codigos = [r.split(" ")[0] for r in antiguas["regla"]]
    r13_v2 = [p for r, (_, p, _) in reglas.items() if r == "R13 v2"]
    resultado = {
        "etiqueta_git": ETIQUETA_GIT, "commit": commit, "fecha": datetime.now().isoformat(timespec="seconds"),
        "conjunto": datos, "periodo": periodo, "transferencias": int(transferencias), "blanqueo": int(y.sum()),
        "h7_h8": {"pasan": tabla.loc[(tabla["grupo"] == "nuevas") & tabla["pasa"], "regla"].tolist(),
                  "de": int((tabla["grupo"] == "nuevas").sum())},
        "h10": {"pasan": antiguas.loc[antiguas["pasa"], "regla"].tolist(), "de": len(antiguas),
                **kendall([prueba[c]["lift"] or 0 for c in codigos], antiguas["lift"].tolist()), "minimo": 0.6},
        "h9": h9(tabla, transferencias, comparar_con_meta=datos == "li_medium"),
        "h11": h11(alertas_por_regla, origenes, positivos, r13_v2[0]["horas"] if r13_v2 else 24),
        "reglas": tabla.to_dict(orient="records"),
    }
    resultado["h10"]["cumple"] = len(resultado["h10"]["pasan"]) == len(antiguas) and resultado["h10"]["tau"] >= 0.6

    carpeta.mkdir(parents=True, exist_ok=True)
    tabla.to_csv(carpeta / f"{nombre}_reglas.csv", index=False)
    destino = carpeta / f"{nombre}.json"
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=2, default=float) + "\n", encoding="utf-8")
    print(tabla[["regla", "grupo", "alertas", "lift", "lift_por_dia", "p_holm", "pasa", "mismo_dia_lift"]].to_string(index=False))
    print(json.dumps({k: v for k, v in resultado.items() if k != "reglas"}, ensure_ascii=False, indent=2, default=float))
    print(f"Resultados en {destino.relative_to(RAIZ)}")
    return resultado


def marcar_ensayo(regla, destino):
    """El ensayo marca el ajuste de HI-Small por trozos de 1 día, con las reglas de los Large, para
    probar también ese camino."""
    r, p, _ = reglas_del_examen("hi_large")[regla]
    destino.parent.mkdir(parents=True, exist_ok=True)
    inicio = time.perf_counter()
    with conectar() as con:
        tabla = por_trozos(con, "hi_small", "ajuste", r, p, 1, False)
    tabla[["disparo", "momento", "justifican"]].to_parquet(destino.with_name(destino.stem + "_alertas.parquet"), index=False)
    destino.with_suffix(".json").write_text(json.dumps({"alertas": len(tabla), "segundos": round(time.perf_counter() - inicio, 1)}))
    parcial = destino.with_suffix(".parcial")
    pd.DataFrame({"id": marcadas(tabla)}, dtype="int64").to_parquet(parcial, index=False)
    parcial.rename(destino)


def main():
    argumentos = argparse.ArgumentParser()
    cual = argumentos.add_mutually_exclusive_group(required=True)
    cual.add_argument("--conjunto", choices=ORDEN)
    cual.add_argument("--ensayo", action="store_true")
    cual.add_argument("--troceo", action="store_true")
    cual.add_argument("--escala", action="store_true")
    # Estas las usa el propio paso para lanzar cada regla aparte
    cual.add_argument("--troceo-una")
    cual.add_argument("--escala-una")
    argumentos.add_argument("--marcar")
    argumentos.add_argument("--periodo", default="réplica")
    args = argumentos.parse_args()

    if args.troceo_una:
        troceo_una(args.troceo_una)
    elif args.escala_una:
        escala_una(args.escala_una)
    elif args.troceo:
        troceo()
    elif args.escala:
        escala()
    elif args.marcar:
        destino = MARCAS / ("ensayo" if args.ensayo else args.conjunto) / f"{fichero(args.marcar)}.parquet"
        if args.ensayo:
            marcar_ensayo(args.marcar, destino)
        else:
            marcar_una(args.conjunto, "réplica", args.marcar, True, destino, args.conjunto in LARGE)
    else:
        examinar(args.conjunto, ensayo=args.ensayo)


if __name__ == "__main__":
    main()
