"""La base de datos de la pantalla.

Lo que preparó el paso 18 (reglas, casos, alertas, transferencias y perfiles) solo se lee. Encima, la
pantalla guarda sus propias tablas en el mismo fichero:
- orden_dia: el puesto de cada caso en la bandeja cada día, calculado solo con las alertas que han
  llegado hasta ese día. Así la bandeja nunca sabe lo que va a pasar después.
- El trabajo de cada espacio: estados, alertas vistas, expedientes, propuestas y registro. Un espacio es
  una copia del banco con su día y su trabajo (la demo, o cada persona de la prueba con usuarios).
"""

import json
import math
import os
import sqlite3
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CARPETA = RAIZ / "datos" / "pantalla"
TABLAS_DEL_PASO_18 = ("preparacion", "reglas", "casos", "alertas", "alerta_transferencias", "transferencias", "perfiles")

# Niveles de prioridad por la precisión de la mejor regla aprobada en HI-Large, por órdenes de magnitud:
# alta si acierta 1 de cada menos de 10 marcadas, media si 1 de cada menos de 100, baja si no
NIVELES = (("alta", 0.1), ("media", 0.01), ("baja", 0.0))

ESQUEMA_PANTALLA = """
CREATE TABLE IF NOT EXISTS pantalla (clave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS prueba_eventos (id INTEGER PRIMARY KEY, espacio TEXT, momento TEXT, tipo TEXT, datos TEXT);
CREATE TABLE IF NOT EXISTS orden_dia (
    dia TEXT, caso INTEGER, orden INTEGER, apartado TEXT, prioridad REAL, regla TEXT, distintas INTEGER,
    reglas TEXT, alertas INTEGER, nuevas INTEGER, importe REAL, desde TEXT, hasta TEXT,
    PRIMARY KEY (dia, caso));
CREATE INDEX IF NOT EXISTS orden_dia_puesto ON orden_dia (dia, apartado, orden);
CREATE TABLE IF NOT EXISTS espacios (nombre TEXT PRIMARY KEY, creado TEXT, dia TEXT);
CREATE TABLE IF NOT EXISTS estados (
    espacio TEXT, caso INTEGER, estado TEXT, asignado TEXT, resultado TEXT, dia_decision TEXT, nota TEXT,
    actualizado TEXT, PRIMARY KEY (espacio, caso));
CREATE TABLE IF NOT EXISTS vistas (espacio TEXT, alerta INTEGER, usuario TEXT, momento TEXT,
    PRIMARY KEY (espacio, alerta));
CREATE TABLE IF NOT EXISTS expedientes (
    espacio TEXT, caso INTEGER, hechos TEXT, coherencia TEXT, informacion TEXT, conclusion TEXT, autor TEXT,
    actualizado TEXT, PRIMARY KEY (espacio, caso));
CREATE TABLE IF NOT EXISTS propuestas (
    id INTEGER PRIMARY KEY, espacio TEXT, caso INTEGER, analista TEXT, opcion TEXT, motivo TEXT, momento TEXT,
    dia TEXT, estado TEXT, responsable TEXT, comentario TEXT, decidida TEXT);
CREATE INDEX IF NOT EXISTS propuestas_espacio ON propuestas (espacio, estado);
CREATE TABLE IF NOT EXISTS registro (
    id INTEGER PRIMARY KEY, espacio TEXT, momento TEXT, dia TEXT, usuario TEXT, caso INTEGER, accion TEXT,
    antes TEXT, despues TEXT, anterior TEXT, huella TEXT);
CREATE INDEX IF NOT EXISTS registro_caso ON registro (espacio, caso);
"""


def ruta_por_defecto():
    """La base que abre la pantalla: FRAUDGUARD_BASE si se da, si no la del conjunto elegido (HI-Medium)."""
    if os.environ.get("FRAUDGUARD_BASE"):
        return Path(os.environ["FRAUDGUARD_BASE"])
    return CARPETA / f"{os.environ.get('FRAUDGUARD_CONJUNTO', 'hi_medium')}.sqlite"


def conectar(ruta):
    db = sqlite3.connect(ruta, timeout=30, check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db


def nivel(prioridad):
    if prioridad is None:
        return None
    return next(nombre for nombre, desde in NIVELES if prioridad >= desde)


def de_cada(prioridad):
    return None if not prioridad else round(1 / prioridad, 1)


def preparar(ruta):
    """Comprueba que están los casos del paso 18, crea las tablas de la pantalla y calcula el orden de cada
    día si falta o si los casos se han vuelto a preparar. Devuelve el conjunto, el periodo y los días."""
    if not Path(ruta).exists():
        raise SystemExit(f"No encuentro {ruta}. Prepara antes los casos con el paso 18.")
    with conectar(ruta) as db:
        hay = {f["name"] for f in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        faltan = [t for t in TABLAS_DEL_PASO_18 if t not in hay]
        if faltan:
            raise SystemExit(f"A {ruta} le faltan tablas del paso 18: {', '.join(faltan)}")
        db.executescript(ESQUEMA_PANTALLA)
        info = dict(db.execute("SELECT clave, valor FROM preparacion").fetchall())
        hecho = db.execute("SELECT valor FROM pantalla WHERE clave = 'orden_de'").fetchone()
        if hecho is None or hecho[0] != info["preparado"]:
            print("Calculando el orden de la bandeja de cada día (solo la primera vez)...", flush=True)
            db.execute("DELETE FROM orden_dia")
            db.executemany("INSERT INTO orden_dia VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", calcular_orden(db))
            db.execute("INSERT OR REPLACE INTO pantalla VALUES ('orden_de', ?)", (info["preparado"],))
    return {"conjunto": info["conjunto"], "periodo": info["periodo"], "dias": json.loads(info["dias"])}


def calcular_orden(db):
    """El orden de la bandeja al final de cada día, con las mismas claves que el paso 18 pero solo con las
    alertas que han llegado hasta ese día: primero los casos con alguna regla aprobada, por la precisión de
    su mejor regla aprobada; a igual precisión, el que tiene más reglas distintas; después, el que mueve más
    dinero; y por último, la cuenta. El dinero se suma sin errores de redondeo (math.fsum), así que dos casos
    que mueven exactamente lo mismo empatan y van por su cuenta. El último día sale el orden del paso 18,
    salvo en esos empates, que el paso 18 separó por el redondeo de su suma."""
    dias = json.loads(db.execute("SELECT valor FROM preparacion WHERE clave = 'dias'").fetchone()[0])
    cuentas = dict(db.execute("SELECT id, cuenta FROM casos").fetchall())
    importes = defaultdict(list)
    for alerta, transferencia, importe in db.execute(
            "SELECT e.alerta, e.transferencia, t.importe_usd FROM alerta_transferencias e "
            "JOIN transferencias t ON t.id = e.transferencia"):
        importes[alerta].append((transferencia, importe))
    alertas = db.execute("SELECT id, caso, regla, estado_regla, fiabilidad, momento, dia FROM alertas "
                         "ORDER BY dia, id").fetchall()
    casos, filas, i = {}, [], 0
    for dia in dias:
        hoy = defaultdict(int)
        while i < len(alertas) and alertas[i]["dia"] <= dia:
            a = alertas[i]
            i += 1
            c = casos.setdefault(a["caso"], {"alertas": 0, "reglas": set(), "prioridad": None, "regla": None,
                                             "transferencias": {}, "desde": a["momento"], "hasta": a["momento"]})
            c["alertas"] += 1
            c["reglas"].add(a["regla"])
            c["desde"], c["hasta"] = min(c["desde"], a["momento"]), max(c["hasta"], a["momento"])
            if a["estado_regla"] == "aprobada" and (c["prioridad"] is None or a["fiabilidad"] > c["prioridad"]):
                c["prioridad"], c["regla"] = a["fiabilidad"], a["regla"]
            c["transferencias"].update(importes[a["id"]])
            hoy[a["caso"]] += 1
        for caso in hoy:
            casos[caso]["importe"] = round(math.fsum(casos[caso]["transferencias"].values()), 6)
        lista = sorted(casos, key=lambda k: (casos[k]["prioridad"] is None, -(casos[k]["prioridad"] or 0),
                                             -len(casos[k]["reglas"]), -casos[k]["importe"], cuentas[k]))
        for orden, caso in enumerate(lista, 1):
            c = casos[caso]
            filas.append((dia, caso, orden, "bandeja" if c["prioridad"] is not None else "observación",
                          c["prioridad"], c["regla"], len(c["reglas"]), json.dumps(sorted(c["reglas"])),
                          c["alertas"], hoy.get(caso, 0), c["importe"], c["desde"], c["hasta"]))
    return filas
