"""Lo que se lee para la bandeja y la ficha de un caso, siempre a la altura del día del espacio.

Nada de lo que llega después de ese día se enseña ni se usa: ni alertas, ni transferencias, ni casos.
"""

import json
import re
from collections import defaultdict

from pantalla.servidor import formato
from pantalla.servidor.base import de_cada, nivel

POR_PAGINA = 50
MAX_ALERTAS = 400      # en la ficha; los casos gigantes enseñan las primeras y dicen cuántas faltan
MAX_CUENTAS_RED = 60   # en la red; las demás se cuentan pero no se dibujan

ESTADOS = ["nuevo", "en estudio", "esperando información", "propuesto", "devuelto", "reincidente", "cerrado"]
RESULTADOS = {"archivar": "Archivado sin indicios", "seguimiento": "En seguimiento reforzado",
              "comunicar": "Comunicado al SEPBLAC"}


def reglas(db):
    """Las 12 reglas de la pantalla, con su estado y su precisión en el examen de HI-Large."""
    filas = db.execute("SELECT * FROM reglas").fetchall()
    return {f["nombre"]: {**dict(f), "nivel": nivel(1 / f["de_cada"]) if f["estado"] == "aprobada" and f["de_cada"] else None}
            for f in filas}


def motivo(regla, prioridad):
    if prioridad is None:
        return "Solo tiene reglas en observación: se enseña, pero no sube el caso"
    return (f"{regla}: en el examen de HI-Large, 1 de cada {str(de_cada(prioridad)).replace('.', ',')} "
            "transferencias que marcó era blanqueo")


def _fila(f):
    estado = f["estado"] or "nuevo"
    return {
        "id": f["caso"], "orden": f["orden"], "cuenta": f["cuenta"], "titular": f["entidad"],
        "apartado": f["apartado"], "nivel": nivel(f["prioridad"]), "de_cada": de_cada(f["prioridad"]),
        "motivo": motivo(f["regla"], f["prioridad"]), "reglas": json.loads(f["reglas"]), "alertas": f["alertas"],
        "nuevas": f["nuevas"], "importe": round(f["importe"], 2), "desde": f["desde"], "hasta": f["hasta"],
        "estado": estado, "resultado": f["resultado"], "asignado": f["asignado"], "nota": f["nota"],
    }


def bandeja(db, espacio, dia, apartado="bandeja", estado=None, regla=None, prioridad=None, cuenta=None, pagina=1):
    """Una página de la bandeja, con los contadores por estado y, aparte, los casos reincidentes."""
    condiciones, valores = ["o.dia = :dia", "o.apartado = :apartado"], {"dia": dia, "apartado": apartado,
                                                                        "espacio": espacio}
    if estado == "abiertos" or estado is None:
        condiciones.append("coalesce(e.estado, 'nuevo') NOT IN ('cerrado', 'reincidente')")
    elif estado == "nuevo":
        condiciones.append("coalesce(e.estado, 'nuevo') = 'nuevo'")
    elif estado in ESTADOS:
        condiciones.append("e.estado = :estado")
        valores["estado"] = estado
    elif estado in RESULTADOS:
        condiciones.append("e.estado = 'cerrado' AND e.resultado = :resultado")
        valores["resultado"] = estado
    if regla:
        condiciones.append("o.reglas LIKE :regla")
        valores["regla"] = f'%"{regla}"%'
    if prioridad == "alta":
        condiciones.append("o.prioridad >= 0.1")
    elif prioridad == "media":
        condiciones.append("o.prioridad >= 0.01 AND o.prioridad < 0.1")
    elif prioridad == "baja":
        condiciones.append("o.prioridad < 0.01")
    if cuenta:
        condiciones.append("c.cuenta LIKE :cuenta")
        valores["cuenta"] = f"%{cuenta.strip()}%"
    desde = """FROM orden_dia o JOIN casos c ON c.id = o.caso
               LEFT JOIN estados e ON e.espacio = :espacio AND e.caso = o.caso
               WHERE """ + " AND ".join(condiciones)
    total = db.execute(f"SELECT count(*) {desde}", valores).fetchone()[0]
    pagina = max(1, int(pagina))
    valores.update(n=POR_PAGINA, salto=(pagina - 1) * POR_PAGINA)
    filas = db.execute(f"""SELECT o.*, c.cuenta, c.entidad, e.estado, e.resultado, e.asignado, e.nota {desde}
                           ORDER BY o.orden LIMIT :n OFFSET :salto""", valores).fetchall()
    return {"dia": dia, "apartado": apartado, "total": total, "pagina": pagina, "por_pagina": POR_PAGINA,
            "paginas": max(1, -(-total // POR_PAGINA)), "casos": [_fila(f) for f in filas],
            "contadores": contadores(db, espacio, dia), "reincidentes": reincidentes(db, espacio, dia)}


def contadores(db, espacio, dia):
    """Cuántos casos hay de cada estado, y en cada apartado, ese día."""
    por_apartado = dict(db.execute("SELECT apartado, count(*) FROM orden_dia WHERE dia = ? GROUP BY apartado",
                                   (dia,)).fetchall())
    trabajados = db.execute("""SELECT e.estado, e.resultado, o.apartado, count(*) AS n FROM estados e
                               JOIN orden_dia o ON o.dia = ? AND o.caso = e.caso
                               WHERE e.espacio = ? GROUP BY 1, 2, 3""", (dia, espacio)).fetchall()
    estados = defaultdict(int)
    for f in trabajados:
        if f["apartado"] == "bandeja" and f["estado"] != "nuevo":
            estados[f["resultado"] if f["estado"] == "cerrado" else f["estado"]] += f["n"]
    estados["nuevo"] = por_apartado.get("bandeja", 0) - sum(estados.values())
    nuevos_hoy = db.execute("SELECT count(*) FROM orden_dia WHERE dia = ? AND nuevas = alertas", (dia,)).fetchone()[0]
    alertas_hoy = db.execute("SELECT coalesce(sum(nuevas), 0) FROM orden_dia WHERE dia = ?", (dia,)).fetchone()[0]
    return {"bandeja": por_apartado.get("bandeja", 0), "observacion": por_apartado.get("observación", 0),
            "estados": dict(estados), "casos_nuevos_hoy": nuevos_hoy, "alertas_hoy": alertas_hoy}


def reincidentes(db, espacio, dia):
    filas = db.execute("""SELECT o.*, c.cuenta, c.entidad, e.estado, e.resultado, e.asignado, e.nota
                          FROM estados e JOIN orden_dia o ON o.dia = ? AND o.caso = e.caso
                          JOIN casos c ON c.id = e.caso
                          WHERE e.espacio = ? AND e.estado = 'reincidente' ORDER BY o.orden""", (dia, espacio)).fetchall()
    return [_fila(f) for f in filas]


def ficha(db, espacio, dia, caso):
    """Todo lo de un caso hasta el día del espacio: cabecera, alertas, transferencias, perfil, red y casos
    relacionados. None si el caso todavía no existe ese día."""
    fila = db.execute("""SELECT o.*, c.cuenta, c.entidad, e.estado, e.resultado, e.asignado, e.nota
                         FROM orden_dia o JOIN casos c ON c.id = o.caso
                         LEFT JOIN estados e ON e.espacio = ? AND e.caso = o.caso
                         WHERE o.dia = ? AND o.caso = ?""", (espacio, dia, caso)).fetchone()
    if fila is None:
        return None
    cabecera = _fila(fila)
    cabecera["banco"] = fila["cuenta"].split("/")[0]
    todas = db.execute("""SELECT a.*, v.usuario AS vista FROM alertas a
                          LEFT JOIN vistas v ON v.espacio = ? AND v.alerta = a.id
                          WHERE a.caso = ? AND a.dia <= ? ORDER BY a.momento, a.id""", (espacio, caso, dia)).fetchall()
    sin_ver = sum(1 for a in todas if a["vista"] is None)
    alertas = todas[:MAX_ALERTAS]
    enlaces = defaultdict(list)
    ids = [a["id"] for a in alertas]
    for trozo in range(0, len(ids), 900):
        parte = ids[trozo:trozo + 900]
        for e in db.execute(f"SELECT * FROM alerta_transferencias WHERE alerta IN ({','.join('?' * len(parte))})", parte):
            enlaces[e["alerta"]].append((e["transferencia"], e["papel"]))
    de_las_reglas = reglas(db)
    lista_alertas = []
    for a in alertas:
        r = de_las_reglas[a["regla"]]
        lista_alertas.append({
            "id": a["id"], "regla": a["regla"], "titulo": r["titulo"], "estado_regla": a["estado_regla"],
            "motivo_observacion": r["motivo"] if a["estado_regla"] == "en observación" else None,
            "nivel": r["nivel"], "de_cada": r["de_cada"] if a["estado_regla"] == "aprobada" else None,
            "indicador": r["indicador"], "patron": r["patron"], "momento": a["momento"], "dia": a["dia"],
            "frase": a["frase"], "cuentas": json.loads(a["cuentas"]), "vista": a["vista"] is not None,
            "nueva": a["dia"] == dia,
            "transferencias": [{"id": t, "papel": p} for t, p in sorted(enlaces[a["id"]])],
        })
    usadas = defaultdict(list)
    for a in lista_alertas:
        for t in a["transferencias"]:
            usadas[t["id"]].append(a["id"])
    transferencias = []
    ids = sorted(usadas)
    for trozo in range(0, len(ids), 900):
        parte = ids[trozo:trozo + 900]
        transferencias += [{**dict(t), "alertas": usadas[t["id"]]} for t in db.execute(
            f"SELECT * FROM transferencias WHERE id IN ({','.join('?' * len(parte))})", parte)]
    transferencias.sort(key=lambda t: (t["fecha_hora"], t["id"]))
    perfil = db.execute("SELECT * FROM perfiles WHERE cuenta = ?", (fila["cuenta"],)).fetchone()
    if perfil is not None:
        perfil = {**dict(perfil), **{k: json.loads(perfil[k]) for k in ("habituales", "formas_de_pago", "monedas")}}
    por_regla = defaultdict(int)
    for a in todas:
        por_regla[a["regla"]] += 1
    return {"caso": cabecera, "alertas": lista_alertas, "total_alertas": len(todas), "sin_ver": sin_ver,
            "alertas_por_regla": dict(por_regla), "dias_con_alertas": len({a["dia"] for a in todas}),
            "transferencias": transferencias, "perfil": perfil, "red": red(cabecera["cuenta"], transferencias),
            "nombres": nombres(cabecera["cuenta"], lista_alertas, transferencias),
            "relacionados": relacionados(db, espacio, dia, caso, lista_alertas, transferencias)}


CUENTA = re.compile(r"\b\d+/[0-9A-F]{9}\b")


def nombres(cuenta, alertas, transferencias):
    """El nombre corto de cada cuenta del caso: "la cuenta" para la suya y A, B, C... para las demás, en el orden en
    que aparecen al leer sus alertas. Es el mismo en las alertas, la red, las transferencias y el informe."""
    por_id = {t["id"]: t for t in transferencias}
    n = {cuenta: "la cuenta"}

    def poner(c):
        if c not in n:
            n[c] = formato.letra(len(n) - 1)
    for a in sorted(alertas, key=lambda a: (a["momento"], a["id"])):
        for c in CUENTA.findall(a["frase"]):
            poner(c)
        for t in sorted((por_id[x["id"]] for x in a["transferencias"] if x["id"] in por_id), key=lambda t: t["fecha_hora"]):
            poner(t["origen"])
            poner(t["destino"])
    for t in transferencias:
        poner(t["origen"])
        poner(t["destino"])
    return n


def red(cuenta, transferencias):
    """Las cuentas como puntos y el dinero como flechas (una por pareja y sentido). A cada cuenta se le pone
    su distancia a la del caso, para dibujarla en anillos. Si hay demasiadas, se quedan las que más mueven."""
    flechas = {}
    for t in transferencias:
        f = flechas.setdefault((t["origen"], t["destino"]), {"origen": t["origen"], "destino": t["destino"],
                                                              "n": 0, "importe": 0.0, "transferencias": [], "alertas": set()})
        f["n"] += 1
        f["importe"] += t["importe_usd"]
        f["transferencias"].append(t["id"])
        f["alertas"].update(t["alertas"])
    mueve = defaultdict(float)
    for f in flechas.values():
        mueve[f["origen"]] += f["importe"]
        mueve[f["destino"]] += f["importe"]
    mueve[cuenta] = float("inf")
    elegidas = set(sorted(mueve, key=lambda c: -mueve[c])[:MAX_CUENTAS_RED])
    vecinas = defaultdict(set)
    for o, d in flechas:
        if o in elegidas and d in elegidas:
            vecinas[o].add(d)
            vecinas[d].add(o)
    distancia, frontera = {cuenta: 0}, [cuenta]
    while frontera:
        siguiente = []
        for c in frontera:
            for v in sorted(vecinas[c]):
                if v not in distancia:
                    distancia[v] = distancia[c] + 1
                    siguiente.append(v)
        frontera = siguiente
    puntos = [{"cuenta": c, "distancia": distancia.get(c, 3), "es_el_caso": c == cuenta,
               "importe": None if c == cuenta else round(mueve[c], 2)} for c in sorted(elegidas)]
    lineas = [{**f, "importe": round(f["importe"], 2), "alertas": sorted(f["alertas"])}
              for (o, d), f in sorted(flechas.items()) if o in elegidas and d in elegidas]
    return {"puntos": puntos, "flechas": lineas, "sin_dibujar": len(mueve) - len(elegidas)}


def relacionados(db, espacio, dia, caso, alertas, transferencias):
    """Otros casos, ya abiertos ese día, cuya cuenta aparece en este."""
    cuentas = {c for a in alertas for c in a["cuentas"]} | {t["origen"] for t in transferencias} | \
              {t["destino"] for t in transferencias}
    cuentas = sorted(cuentas)
    filas = []
    for trozo in range(0, len(cuentas), 900):
        parte = cuentas[trozo:trozo + 900]
        filas += db.execute(f"""SELECT o.*, c.cuenta, c.entidad, e.estado, e.resultado, e.asignado, e.nota
                                FROM casos c JOIN orden_dia o ON o.dia = ? AND o.caso = c.id
                                LEFT JOIN estados e ON e.espacio = ? AND e.caso = c.id
                                WHERE c.cuenta IN ({','.join('?' * len(parte))}) AND c.id <> ?""",
                            [dia, espacio, *parte, caso]).fetchall()
    return sorted((_fila(f) for f in filas), key=lambda f: f["orden"])


def hoy(db, espacio, dia, usuario):
    """Lo que la página de inicio enseña del día: alertas de cada día hasta hoy, casos por prioridad, los casos
    por los que empezar, las cuentas vigiladas que vuelven y los casos en curso del usuario."""
    por_dia = db.execute("SELECT dia, sum(nuevas) FROM orden_dia WHERE dia <= ? GROUP BY dia ORDER BY dia",
                         (dia,)).fetchall()
    niveles = dict(db.execute("""SELECT CASE WHEN prioridad IS NULL THEN 'observacion' WHEN prioridad >= 0.1 THEN 'alta'
                                         WHEN prioridad >= 0.01 THEN 'media' ELSE 'baja' END, count(*)
                                  FROM orden_dia WHERE dia = ? GROUP BY 1""", (dia,)).fetchall())
    empezar = db.execute("""SELECT o.*, c.cuenta, c.entidad, e.estado, e.resultado, e.asignado, e.nota
                            FROM orden_dia o JOIN casos c ON c.id = o.caso
                            LEFT JOIN estados e ON e.espacio = ? AND e.caso = o.caso
                            WHERE o.dia = ? AND o.apartado = 'bandeja' AND coalesce(e.estado, 'nuevo') = 'nuevo'
                            ORDER BY o.orden LIMIT 5""", (espacio, dia)).fetchall()
    mios = db.execute("""SELECT o.*, c.cuenta, c.entidad, e.estado, e.resultado, e.asignado, e.nota
                         FROM estados e JOIN orden_dia o ON o.dia = ? AND o.caso = e.caso JOIN casos c ON c.id = e.caso
                         WHERE e.espacio = ? AND e.asignado = ?
                           AND e.estado IN ('en estudio', 'esperando información', 'devuelto')
                         ORDER BY o.orden""", (dia, espacio, usuario)).fetchall()
    pendientes = db.execute("SELECT count(*) FROM propuestas WHERE espacio = ? AND estado = 'pendiente'",
                            (espacio,)).fetchone()[0]
    return {"dia": dia, "alertas_por_dia": [{"dia": d, "alertas": n} for d, n in por_dia], "niveles": niveles,
            "contadores": contadores(db, espacio, dia), "empezar": [_fila(f) for f in empezar],
            "reincidentes": reincidentes(db, espacio, dia), "mios": [_fila(f) for f in mios], "pendientes": pendientes}
