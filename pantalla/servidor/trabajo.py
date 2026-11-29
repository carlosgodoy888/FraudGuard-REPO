"""El trabajo sobre los casos: quién lo coge, el expediente, la propuesta, la decisión y el paso de los días.

Cada cambio queda en el registro encadenado, con lo que había antes y lo que hay después.
Las normas que se comprueban aquí, y no solo en la web:
- Nadie toca un caso que está estudiando otra persona.
- No se puede proponer sin haber visto todas las alertas, sin los cuatro apartados del expediente y sin motivo.
- Solo decide un responsable, y nunca sobre una propuesta suya (control interno, artículo 26).
- Devolver una propuesta exige un comentario.
"""

import json
from datetime import datetime

from pantalla.servidor import registro
from pantalla.servidor.casos import RESULTADOS

USUARIOS = {"lucia": {"nombre": "Lucía", "papel": "analista"},
            "jorge": {"nombre": "Jorge", "papel": "responsable"},
            "marta": {"nombre": "Marta", "papel": "analista", "solo_prueba": True}}
APARTADOS = ("hechos", "coherencia", "informacion", "conclusion")


class NoPermitido(Exception):
    """Lo que se intenta no se puede hacer; el mensaje dice por qué, para enseñarlo tal cual."""


def ahora():
    return datetime.now().isoformat(timespec="seconds")


def espacio(db, nombre, dias):
    """El espacio con su día. Si no existe, se crea en el primer día."""
    fila = db.execute("SELECT * FROM espacios WHERE nombre = ?", (nombre,)).fetchone()
    if fila is None:
        with registro.escribiendo(db):
            db.execute("INSERT INTO espacios VALUES (?, ?, ?)", (nombre, ahora(), dias[0]))
            registro.apuntar(db, nombre, dias[0], None, None, "Se abre el espacio", despues={"dia": dias[0]})
        fila = db.execute("SELECT * FROM espacios WHERE nombre = ?", (nombre,)).fetchone()
    return dict(fila)


def estado(db, nombre, caso):
    fila = db.execute("SELECT * FROM estados WHERE espacio = ? AND caso = ?", (nombre, caso)).fetchone()
    return dict(fila) if fila else {"espacio": nombre, "caso": caso, "estado": "nuevo", "asignado": None,
                                    "resultado": None, "dia_decision": None, "nota": None}


def _guardar_estado(db, e):
    db.execute("INSERT OR REPLACE INTO estados VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
               (e["espacio"], e["caso"], e["estado"], e["asignado"], e["resultado"], e["dia_decision"], e["nota"], ahora()))


def _resumen(e):
    return {k: e[k] for k in ("estado", "asignado", "resultado") if e.get(k) is not None}


def _para_trabajar(db, nombre, dia, usuario, caso):
    """Comprueba que el usuario puede trabajar el caso y, si nadie lo tenía, se lo asigna."""
    e = estado(db, nombre, caso)
    if e["estado"] == "cerrado":
        raise NoPermitido("El caso está cerrado.")
    if e["estado"] == "propuesto":
        raise NoPermitido("El caso está propuesto y espera la decisión de un responsable.")
    if e["asignado"] and e["asignado"] != usuario:
        raise NoPermitido(f"Este caso lo está estudiando {USUARIOS[e['asignado']]['nombre']}.")
    if e["estado"] in ("nuevo", "reincidente") or not e["asignado"]:
        antes = _resumen(e)
        e.update(estado="en estudio", asignado=usuario)
        _guardar_estado(db, e)
        registro.apuntar(db, nombre, dia, usuario, caso, "Empieza a estudiar el caso", antes, _resumen(e))
    return e


def marcar_vistas(db, nombre, dia, usuario, caso, alertas):
    """Marca como vistas las alertas dadas (solo las del caso que ya han llegado)."""
    validas = {f[0] for f in db.execute("SELECT id FROM alertas WHERE caso = ? AND dia <= ?", (caso, dia))}
    nuevas = [a for a in alertas if a in validas and not db.execute(
        "SELECT 1 FROM vistas WHERE espacio = ? AND alerta = ?", (nombre, a)).fetchone()]
    if not nuevas:
        return 0
    with registro.escribiendo(db):
        _para_trabajar(db, nombre, dia, usuario, caso)
        db.executemany("INSERT OR IGNORE INTO vistas VALUES (?, ?, ?, ?)", [(nombre, a, usuario, ahora()) for a in nuevas])
        registro.apuntar(db, nombre, dia, usuario, caso, "Marca alertas como vistas", None,
                         {"alertas": len(nuevas)})
    return len(nuevas)


def expediente(db, nombre, caso):
    fila = db.execute("SELECT * FROM expedientes WHERE espacio = ? AND caso = ?", (nombre, caso)).fetchone()
    return dict(fila) if fila else {k: "" for k in APARTADOS} | {"autor": None, "actualizado": None}


def guardar_expediente(db, nombre, dia, usuario, caso, textos):
    antes = expediente(db, nombre, caso)
    nuevo = {k: (textos.get(k) or "").strip() for k in APARTADOS}
    if all(nuevo[k] == (antes[k] or "") for k in APARTADOS):
        return antes
    with registro.escribiendo(db):
        _para_trabajar(db, nombre, dia, usuario, caso)
        db.execute("INSERT OR REPLACE INTO expedientes VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   (nombre, caso, *[nuevo[k] for k in APARTADOS], usuario, ahora()))
        registro.apuntar(db, nombre, dia, usuario, caso, "Guarda el expediente",
                         {k: antes[k] for k in APARTADOS if antes[k] != nuevo[k]},
                         {k: nuevo[k] for k in APARTADOS if antes[k] != nuevo[k]})
    return expediente(db, nombre, caso)


def ha_pedido_el_informe(db, nombre, usuario, caso):
    return db.execute("SELECT 1 FROM registro WHERE espacio = ? AND usuario = ? AND caso = ? AND accion = ?",
                      (nombre, usuario, caso, "Pide el informe del asistente")).fetchone() is not None


def informe_pedido(db, nombre, dia, usuario, caso):
    """Deja constancia de que alguien leyó el informe del asistente (sirve para saber, en la prueba con usuarios,
    quién lo usó). Solo la primera vez de cada persona en cada caso."""
    with registro.escribiendo(db):
        if not ha_pedido_el_informe(db, nombre, usuario, caso):
            registro.apuntar(db, nombre, dia, usuario, caso, "Pide el informe del asistente")


def pedir_informacion(db, nombre, dia, usuario, caso, que, para=None):
    """Deja el caso esperando la información. Se pide al gestor de la cuenta o al cliente; el texto lo envía la
    analista por los cauces del banco y aquí queda constancia."""
    if not (que or "").strip():
        raise NoPermitido("Escribe qué información se pide.")
    if para not in (None, "gestor", "cliente"):
        raise NoPermitido("La información se pide al gestor de la cuenta o al cliente.")
    with registro.escribiendo(db):
        e = _para_trabajar(db, nombre, dia, usuario, caso)
        antes = _resumen(e)
        e.update(estado="esperando información")
        _guardar_estado(db, e)
        registro.apuntar(db, nombre, dia, usuario, caso, "Pide información", antes,
                         {**_resumen(e), "pide": que.strip(), **({"para": para} if para else {})})


def peticiones(db, nombre, caso):
    """Las peticiones de información del caso, cada una con su respuesta si ha llegado."""
    lista = []
    for f in db.execute("""SELECT dia, accion, despues FROM registro WHERE espacio = ? AND caso = ?
                           AND accion IN ('Pide información', 'Recibe la información') ORDER BY id""", (nombre, caso)):
        d = json.loads(f["despues"] or "{}")
        if f["accion"] == "Pide información":
            lista.append({"dia": f["dia"], "para": d.get("para"), "texto": d.get("pide", ""), "respuesta": None,
                          "dia_respuesta": None})
        elif lista and lista[-1]["dia_respuesta"] is None:
            lista[-1].update(respuesta=d.get("recibido", ""), dia_respuesta=f["dia"])
    return lista


def informacion_recibida(db, nombre, dia, usuario, caso, que):
    with registro.escribiendo(db):
        e = _para_trabajar(db, nombre, dia, usuario, caso)
        if e["estado"] != "esperando información":
            raise NoPermitido("El caso no está esperando información.")
        antes = _resumen(e)
        e.update(estado="en estudio")
        _guardar_estado(db, e)
        registro.apuntar(db, nombre, dia, usuario, caso, "Recibe la información", antes,
                         {**_resumen(e), "recibido": (que or "").strip()})


def lo_que_falta(db, nombre, dia, caso):
    """La lista de comprobación antes de proponer."""
    falta = []
    sin_ver = db.execute("""SELECT count(*) FROM alertas a LEFT JOIN vistas v ON v.espacio = ? AND v.alerta = a.id
                            WHERE a.caso = ? AND a.dia <= ? AND v.alerta IS NULL""", (nombre, caso, dia)).fetchone()[0]
    if sin_ver:
        falta.append(f"Faltan {sin_ver} alertas por marcar como vistas.")
    exp = expediente(db, nombre, caso)
    nombres = {"hechos": "los hechos analizados", "coherencia": "si es coherente con lo que se sabe del cliente",
               "informacion": "la información o los documentos que se pedirían", "conclusion": "la conclusión"}
    falta += [f"Falta escribir en el expediente {nombres[k]}." for k in APARTADOS if not (exp[k] or "").strip()]
    return falta


def proponer(db, nombre, dia, usuario, caso, opcion, motivo):
    if opcion not in RESULTADOS:
        raise NoPermitido("La propuesta tiene que ser archivar, seguimiento reforzado o comunicar al SEPBLAC.")
    if not (motivo or "").strip():
        raise NoPermitido("La propuesta necesita un motivo.")
    falta = lo_que_falta(db, nombre, dia, caso)
    if falta:
        raise NoPermitido(" ".join(falta))
    with registro.escribiendo(db):
        e = _para_trabajar(db, nombre, dia, usuario, caso)
        if e["estado"] == "esperando información":
            raise NoPermitido("El caso está esperando información: márcala como recibida antes de proponer.")
        antes = _resumen(e)
        e.update(estado="propuesto")
        _guardar_estado(db, e)
        db.execute("INSERT INTO propuestas (espacio, caso, analista, opcion, motivo, momento, dia, estado) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?, 'pendiente')", (nombre, caso, usuario, opcion, motivo.strip(), ahora(), dia))
        registro.apuntar(db, nombre, dia, usuario, caso, "Propone", antes,
                         {**_resumen(e), "opcion": opcion, "motivo": motivo.strip()})


def pendientes(db, nombre):
    filas = db.execute("""SELECT p.*, c.cuenta FROM propuestas p JOIN casos c ON c.id = p.caso
                          WHERE p.espacio = ? AND p.estado = 'pendiente' ORDER BY p.id""", (nombre,)).fetchall()
    return [dict(f) for f in filas]


def propuestas_del_caso(db, nombre, caso):
    """Las propuestas del caso, con el día (de los datos) en que se decidió cada una."""
    lista = [dict(f) for f in db.execute("SELECT * FROM propuestas WHERE espacio = ? AND caso = ? ORDER BY id",
                                         (nombre, caso))]
    decisiones = [f["dia"] for f in db.execute("""SELECT dia FROM registro WHERE espacio = ? AND caso = ?
                                                  AND accion IN ('Aprueba la propuesta', 'Devuelve la propuesta')
                                                  ORDER BY id""", (nombre, caso))]
    for p, d in zip([p for p in lista if p["estado"] != "pendiente"], decisiones):
        p["dia_decision"] = d
    return lista


def decidir(db, nombre, dia, usuario, propuesta, decision, comentario):
    with registro.escribiendo(db):
        if USUARIOS[usuario]["papel"] != "responsable":
            raise NoPermitido("Solo un responsable puede aprobar o devolver una propuesta.")
        p = db.execute("SELECT * FROM propuestas WHERE id = ? AND espacio = ?", (propuesta, nombre)).fetchone()
        if p is None:
            raise NoPermitido("Esa propuesta no existe.")
        if p["estado"] != "pendiente":
            raise NoPermitido("Esa propuesta ya está decidida.")
        if p["analista"] == usuario:
            raise NoPermitido("Nadie puede decidir sobre una propuesta suya.")
        if decision not in ("aprobar", "devolver"):
            raise NoPermitido("La decisión es aprobar o devolver.")
        if decision == "devolver" and not (comentario or "").strip():
            raise NoPermitido("Para devolver una propuesta hay que decir por qué.")
        e = estado(db, nombre, p["caso"])
        antes = _resumen(e)
        if decision == "aprobar":
            e.update(estado="cerrado", resultado=p["opcion"], dia_decision=dia, nota=None)
        else:
            e.update(estado="devuelto")
        _guardar_estado(db, e)
        db.execute("UPDATE propuestas SET estado = ?, responsable = ?, comentario = ?, decidida = ? WHERE id = ?",
                   ("aprobada" if decision == "aprobar" else "devuelta", usuario, (comentario or "").strip(), ahora(),
                    propuesta))
        registro.apuntar(db, nombre, dia, usuario, p["caso"], "Aprueba la propuesta" if decision == "aprobar"
                         else "Devuelve la propuesta", antes, {**_resumen(e), "comentario": (comentario or "").strip()})


def pasar_de_dia(db, nombre, usuario, dias):
    """Pasa el espacio al día siguiente. Las cuentas cerradas que vuelven a saltar ese día vuelven a la bandeja:
    las de seguimiento reforzado o comunicadas, arriba del todo como reincidentes; las archivadas, como nuevas."""
    hoy = espacio(db, nombre, dias)["dia"]
    if hoy == dias[-1]:
        raise NoPermitido("Ya es el último día de los datos.")
    manana = dias[dias.index(hoy) + 1]
    vuelven = db.execute("""SELECT e.*, count(a.id) AS alertas FROM estados e
                            JOIN alertas a ON a.caso = e.caso AND a.dia = ?
                            WHERE e.espacio = ? AND e.estado = 'cerrado' GROUP BY e.caso""", (manana, nombre)).fetchall()
    resultado = {"dia": manana, "reincidentes": [], "reabiertos": []}
    with registro.escribiendo(db):
        db.execute("UPDATE espacios SET dia = ? WHERE nombre = ?", (manana, nombre))
        registro.apuntar(db, nombre, manana, usuario, None, "Pasa al día siguiente", {"dia": hoy}, {"dia": manana})
        for v in vuelven:
            e = dict(v)
            antes = _resumen(e)
            if e["resultado"] in ("seguimiento", "comunicar"):
                e.update(estado="reincidente", asignado=None,
                         nota=f"Vuelve a saltar con {v['alertas']} alertas nuevas después de: "
                              f"{RESULTADOS[e['resultado']].lower()}")
                resultado["reincidentes"].append(e["caso"])
                accion = "Reincide: vuelve a saltar estando vigilada"
            else:
                e.update(estado="nuevo", asignado=None,
                         nota=f"Archivado antes; vuelve con {v['alertas']} alertas nuevas")
                resultado["reabiertos"].append(e["caso"])
                accion = "Vuelve a la bandeja con alertas nuevas"
            _guardar_estado(db, e)
            registro.apuntar(db, nombre, manana, None, e["caso"], accion, antes, {**_resumen(e), "alertas_nuevas": v["alertas"]})
    return resultado
