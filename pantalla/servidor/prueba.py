"""La prueba con usuarios: cada persona entra en un espacio propio ("prueba-" y cuatro letras), anónimo, con dos
propuestas ya hechas por una analista de ejemplo para la tarea del responsable. Lo que hace queda en la misma base:
cuándo empieza y acaba cada tarea, sus respuestas, el cuestionario SUS y sus comentarios. No se pide ningún dato
personal.

La tarea trampa: en el informe del primer caso de la bandeja, una cifra real aparece con la cuenta cambiada. El
comprobador no puede verlo, porque la cifra está en los hechos del caso. Sirve para ver quién comprueba lo que lee
(RNF8). Solo pasa en los espacios de prueba y se cuenta al acabar."""

import json
import re
import secrets
from datetime import datetime

from pantalla.servidor import casos, registro, trabajo
from pantalla.servidor.asistente import plantillas

PREFIJO = "prueba-"

TAREAS = [
    {"n": 1, "usuario": "lucia", "pagina": "/bandeja.html", "respuesta": True,
     "texto": "Abre la bandeja y busca el caso que va primero. ¿Qué patrones tiene?"},
    {"n": 2, "usuario": "lucia", "pagina": None, "respuesta": True,
     "texto": "Abre ese caso y explica con tus palabras por qué saltó su primera alerta. Puedes usar el asistente."},
    {"n": 3, "usuario": "lucia", "pagina": None, "respuesta": True,
     "texto": "En la red del dinero de ese caso, ¿a qué cuentas fue a parar el dinero que salió de la cuenta? Di sus letras."},
    {"n": 4, "usuario": "lucia", "pagina": None, "respuesta": False,
     "texto": "Escribe el examen especial de ese caso y propón seguimiento reforzado, con un motivo."},
    {"n": 5, "usuario": "jorge", "pagina": "/pendientes.html", "respuesta": False,
     "texto": "Ahora eres Jorge, el responsable. Aprueba o devuelve una de las propuestas pendientes."},
    {"n": 6, "usuario": "jorge", "pagina": "/registro.html", "respuesta": True,
     "texto": "En el registro, busca quién guardó el examen especial del primer caso y a qué hora."},
]

# System Usability Scale (Brooke, 1996), versión en español de Castilla et al. (2023), en el orden original
SUS = [
    "Creo que me gustaría usar este sistema frecuentemente",
    "Encontré el sistema innecesariamente complejo",
    "Pensé que el sistema era fácil de usar",
    "Creo que necesitaría la ayuda de personal técnico para poder usar este sistema",
    "Encontré que las diversas funciones de este sistema estaban bien integradas",
    "Pensé que había demasiada inconsistencia en este sistema",
    "Imagino que la mayoría de las personas podrían aprender a usar este sistema muy rápidamente",
    "Encontré el sistema muy difícil de usar",
    "Me sentí muy seguro usando el sistema",
    "Necesité aprender muchas cosas antes de poder empezar a usar este sistema",
]


def es_prueba(espacio):
    return bool(espacio) and espacio.startswith(PREFIJO)


def puntuacion_sus(respuestas):
    """Impares: la respuesta menos 1. Pares: 5 menos la respuesta. La suma por 2,5, de 0 a 100."""
    if len(respuestas) != 10 or any(r not in (1, 2, 3, 4, 5) for r in respuestas):
        return None
    return sum((r - 1) if i % 2 == 0 else (5 - r) for i, r in enumerate(respuestas)) * 2.5


def apuntar(db, espacio, tipo, datos=None):
    with registro.escribiendo(db):
        db.execute("INSERT INTO prueba_eventos (espacio, momento, tipo, datos) VALUES (?, ?, ?, ?)",
                   (espacio, datetime.now().isoformat(timespec="seconds"), tipo, json.dumps(datos or {}, ensure_ascii=False)))


def eventos(db, espacio):
    return [{**dict(f), "datos": json.loads(f["datos"])} for f in
            db.execute("SELECT momento, tipo, datos FROM prueba_eventos WHERE espacio = ? ORDER BY id", (espacio,))]


def primeros_casos(db, dia, cuantos=3):
    return [f[0] for f in db.execute("SELECT caso FROM orden_dia WHERE dia = ? AND prioridad IS NOT NULL "
                                     "ORDER BY orden LIMIT ?", (dia, cuantos))]


def nuevo_espacio(db, dias):
    """Un espacio nuevo para una persona, con las dos propuestas de la analista de ejemplo."""
    while True:
        nombre = PREFIJO + secrets.token_hex(2)
        if db.execute("SELECT 1 FROM espacios WHERE nombre = ?", (nombre,)).fetchone() is None:
            break
    trabajo.espacio(db, nombre, dias)
    dia = dias[0]
    reglas = casos.reglas(db)
    propuestas = [("seguimiento", "La cuenta recibe y reenvía casi todo en pocas horas y con cuentas que no conocía. "
                                  "Conviene vigilarla unas semanas antes de decidir nada más."),
                  ("archivar", "Los movimientos son pocos y se parecen a los que hacía antes de la alerta. "
                               "No veo indicios para seguir.")]
    for caso, (opcion, motivo) in zip(primeros_casos(db, dia)[1:], propuestas):
        ficha = casos.ficha(db, nombre, dia, caso)
        trabajo.marcar_vistas(db, nombre, dia, "marta", caso, [a["id"] for a in ficha["alertas"]])
        borrador = plantillas.informe(ficha, reglas)["borrador"]
        textos = {"hechos": borrador["hechos"], "coherencia": borrador["coherencia"] or "No hay días anteriores para compararlo.",
                  "informacion": borrador["informacion"] or "Ninguna por ahora.", "conclusion": motivo}
        trabajo.guardar_expediente(db, nombre, dia, "marta", caso, textos)
        trabajo.proponer(db, nombre, dia, "marta", caso, opcion, motivo)
    return nombre


def caso_trampa(db, dias):
    casos_del_dia = primeros_casos(db, dias[0], 1)
    return casos_del_dia[0] if casos_del_dia else None


def poner_trampa(informe, ficha):
    """Cambia la cuenta de una cifra real en la primera frase del día a día (y en su versión con números), para ver
    quién lo comprueba. Devuelve lo que se ha cambiado, o None si no se ha podido."""
    s = {x["id"]: x for x in informe["secciones"]}
    if "sencillo" not in s or not s["sencillo"]["parrafos"]:
        return None
    letras = [x["letra"] for x in informe["leyenda"]]
    texto = s["sencillo"]["parrafos"][0]
    m = re.search(r"\b([A-Z]{1,2})\b(?!\w)", texto)
    if not m or len(letras) < 2 or m.group(1) not in letras:
        return None
    era = m.group(1)
    otra = next(x for x in letras if x != era)
    s["sencillo"]["parrafos"][0] = texto[:m.start()] + otra + texto[m.end():]
    if len(otra) != len(era):
        s["sencillo"]["datos"][0] = []
    cuentas = {x["letra"]: x["cuenta"] for x in informe["leyenda"]}
    if s.get("ocurrido") and s["ocurrido"]["parrafos"]:
        p = s["ocurrido"]["parrafos"][0]
        if cuentas[era] in p:
            s["ocurrido"]["parrafos"][0] = p.replace(cuentas[era], cuentas[otra], 1)
            s["ocurrido"]["datos"][0] = []
    return {"caso": ficha["caso"]["id"], "era": era, "pone": otra, "frase": s["sencillo"]["parrafos"][0]}


def resultados(db):
    """Lo de cada persona: cuánto tardó en cada tarea, cómo la acabó, sus respuestas, el SUS y sus comentarios."""
    personas = []
    for (espacio,) in db.execute("SELECT DISTINCT espacio FROM prueba_eventos ORDER BY espacio"):
        ev = eventos(db, espacio)
        tareas = {}
        for e in ev:
            n = e["datos"].get("n")
            if e["tipo"] == "tarea_empieza":
                tareas.setdefault(n, {"n": n, "empieza": e["momento"]})
            elif e["tipo"] == "tarea_termina" and n in tareas:
                t = tareas[n]
                t.update(acaba=e["momento"], como=e["datos"].get("como"), respuesta=e["datos"].get("respuesta", ""))
                t["segundos"] = int((datetime.fromisoformat(t["acaba"]) - datetime.fromisoformat(t["empieza"])).total_seconds())
        sus = next((e["datos"] for e in reversed(ev) if e["tipo"] == "cuestionario"), None)
        propuestas = db.execute("SELECT opcion FROM propuestas WHERE espacio = ? AND analista = 'lucia'", (espacio,)).fetchall()
        decisiones = db.execute("SELECT 1 FROM propuestas WHERE espacio = ? AND responsable = 'jorge'", (espacio,)).fetchall()
        personas.append({
            "espacio": espacio, "empieza": ev[0]["momento"] if ev else None,
            "tareas": [tareas.get(t["n"], {"n": t["n"]}) for t in TAREAS],
            "abrio_la_trampa": any(e["tipo"] == "trampa_vista" for e in ev),
            "propuso_seguimiento": any(p["opcion"] == "seguimiento" for p in propuestas),
            "decidio": len(decisiones) > 0,
            "sus": puntuacion_sus(sus["sus"]) if sus else None, "respuestas_sus": sus["sus"] if sus else None,
            "comentarios": {k: v for k, v in (sus or {}).items() if k != "sus"},
        })
    hechos = [p["sus"] for p in personas if p["sus"] is not None]
    return {"personas": personas, "tareas": TAREAS, "sus_medio": round(sum(hechos) / len(hechos), 1) if hechos else None,
            "sus_n": len(hechos)}
