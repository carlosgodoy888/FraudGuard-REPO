"""El servidor de la pantalla: las rutas de la API y las páginas.

Se arranca desde la carpeta del repositorio:
    uv run uvicorn pantalla.servidor.app:app
y se abre http://127.0.0.1:8000 en el navegador. Sin internet ni servicios de fuera (RNF4): las páginas,
los estilos y el dibujo de la red se sirven desde aquí.

Lee la base que preparó el paso 18 (por defecto, datos/pantalla/hi_medium.sqlite). Con
FRAUDGUARD_CONJUNTO=hi_small usa la de HI-Small, y con FRAUDGUARD_BASE, la que se le diga.
Si FRAUDGUARD_CODIGO tiene un valor, para entrar hay que escribirlo (para publicarla durante la prueba).
"""

import json
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from pantalla.servidor import base, casos, prueba, registro, trabajo
from pantalla.servidor.asistente import comprobador, comunicaciones, plantillas

WEB = Path(__file__).resolve().parent.parent / "web"
TARJETAS = Path(__file__).resolve().parents[2] / "experimentos" / "tarjetas"
NOMBRE_DE_ESPACIO = re.compile(r"^[a-z0-9][a-z0-9-]{0,29}$")


@asynccontextmanager
async def arranque(app):
    app.state.ruta = base.ruta_por_defecto() if not hasattr(app.state, "ruta") else app.state.ruta
    app.state.info = base.preparar(app.state.ruta)
    yield


app = FastAPI(title="FraudGuard", lifespan=arranque, docs_url=None, redoc_url=None)


def conexion(request: Request):
    db = base.conectar(request.app.state.ruta)
    try:
        yield db
    finally:
        db.close()


def sesion(request: Request, db=Depends(conexion)):
    usuario, nombre = request.cookies.get("fg_usuario"), request.cookies.get("fg_espacio")
    if usuario not in trabajo.USUARIOS or not nombre or not NOMBRE_DE_ESPACIO.match(nombre):
        raise HTTPException(401, "Elige primero quién eres.")
    dias = request.app.state.info["dias"]
    esp = trabajo.espacio(db, nombre, dias)
    return {"usuario": usuario, **trabajo.USUARIOS[usuario], "espacio": nombre, "dia": esp["dia"], "dias": dias,
            "conjunto": request.app.state.info["conjunto"], "periodo": request.app.state.info["periodo"]}


def no_permitido(error):
    raise HTTPException(409, str(error))


# ---------- Sesión y día ----------

@app.get("/api/usuarios")
def usuarios():
    return {"usuarios": [{"id": k, **v} for k, v in trabajo.USUARIOS.items() if not v.get("solo_prueba")],
            "pide_codigo": bool(os.environ.get("FRAUDGUARD_CODIGO"))}


@app.post("/api/sesion")
def entrar(response: Response, request: Request, datos: dict = Body(...), db=Depends(conexion)):
    usuario, nombre = datos.get("usuario"), (datos.get("espacio") or "demo").strip().lower()
    codigo = os.environ.get("FRAUDGUARD_CODIGO")
    if codigo and datos.get("codigo") != codigo:
        raise HTTPException(403, "El código de acceso no es correcto.")
    if usuario not in trabajo.USUARIOS or trabajo.USUARIOS[usuario].get("solo_prueba"):
        raise HTTPException(400, "Ese usuario no existe.")
    if not NOMBRE_DE_ESPACIO.match(nombre):
        raise HTTPException(400, "El espacio solo puede tener letras minúsculas sin tilde, números y guiones.")
    trabajo.espacio(db, nombre, request.app.state.info["dias"])
    for clave, valor in (("fg_usuario", usuario), ("fg_espacio", nombre)):
        response.set_cookie(clave, valor, httponly=True, samesite="lax")
    return {"usuario": usuario, "espacio": nombre}


@app.get("/api/sesion")
def quien(s=Depends(sesion)):
    return s


@app.delete("/api/sesion")
def salir(response: Response):
    response.delete_cookie("fg_usuario")
    response.delete_cookie("fg_espacio")
    return {"ok": True}


@app.get("/api/hoy")
def hoy(s=Depends(sesion), db=Depends(conexion)):
    return casos.hoy(db, s["espacio"], s["dia"], s["usuario"])


@app.post("/api/dia/siguiente")
def dia_siguiente(s=Depends(sesion), db=Depends(conexion)):
    try:
        return trabajo.pasar_de_dia(db, s["espacio"], s["usuario"], s["dias"])
    except trabajo.NoPermitido as e:
        no_permitido(e)


# ---------- Bandeja y ficha ----------

@app.get("/api/casos")
def bandeja(apartado: str = "bandeja", estado: str | None = None, regla: str | None = None,
            prioridad: str | None = None, cuenta: str | None = None, pagina: int = 1,
            s=Depends(sesion), db=Depends(conexion)):
    apartado = "observación" if apartado.startswith("observ") else "bandeja"
    return casos.bandeja(db, s["espacio"], s["dia"], apartado, estado or None, regla or None, prioridad or None,
                         cuenta or None, pagina)


def _ficha(db, s, caso):
    f = casos.ficha(db, s["espacio"], s["dia"], caso)
    if f is None:
        raise HTTPException(404, "Ese caso no existe o todavía no ha llegado a este día.")
    return f


def _trabajo(db, s, caso, ficha):
    e = trabajo.estado(db, s["espacio"], caso)
    puede, motivo = True, None
    if e["estado"] == "cerrado":
        puede, motivo = False, "El caso está cerrado."
    elif e["estado"] == "propuesto":
        puede, motivo = False, "El caso está propuesto y espera la decisión de un responsable."
    elif e["asignado"] and e["asignado"] != s["usuario"]:
        puede, motivo = False, f"Lo está estudiando {trabajo.USUARIOS[e['asignado']]['nombre']}."
    exp = trabajo.expediente(db, s["espacio"], caso)
    return {"estado": e, "puede_trabajar": puede, "motivo": motivo, "expediente": exp,
            "informe_pedido": trabajo.ha_pedido_el_informe(db, s["espacio"], s["usuario"], caso),
            "avisos": avisos(ficha, casos.reglas(db), exp),
            "falta": trabajo.lo_que_falta(db, s["espacio"], s["dia"], caso),
            "propuestas": trabajo.propuestas_del_caso(db, s["espacio"], caso),
            "peticiones": trabajo.peticiones(db, s["espacio"], caso)}


def avisos(ficha, reglas, exp):
    """Los datos del expediente que no están en los hechos del caso. No bloquean: avisan."""
    h = comprobador.hechos(ficha, reglas, plantillas.MAX_FRASES)
    return {k: [d["dato"] for d in comprobador.comprobar(exp[k] or "", h, comprobador.EN_TEXTO_LIBRE) if not d["respaldo"]]
            for k in trabajo.APARTADOS}


@app.get("/api/casos/{caso}")
def ficha(caso: int, s=Depends(sesion), db=Depends(conexion)):
    f = _ficha(db, s, caso)
    return {**f, "trabajo": _trabajo(db, s, caso, f), "dia": s["dia"]}


@app.post("/api/casos/{caso}/explicar")
def explicar(caso: int, request: Request, apuntar: bool = True, s=Depends(sesion), db=Depends(conexion)):
    ficha = _ficha(db, s, caso)
    informe = plantillas.informe(ficha, casos.reglas(db))
    if apuntar:
        trabajo.informe_pedido(db, s["espacio"], s["dia"], s["usuario"], caso)
    # La tarea trampa de la prueba con usuarios (RNF8): solo en sus espacios y solo en el primer caso
    if prueba.es_prueba(s["espacio"]) and caso == prueba.caso_trampa(db, request.app.state.info["dias"]):
        trampa = prueba.poner_trampa(informe, ficha)
        if trampa:
            prueba.apuntar(db, s["espacio"], "trampa_vista", {**trampa, "usuario": s["usuario"]})
    return informe


# ---------- Prueba con usuarios ----------

def _poner_sesion(response, usuario, espacio):
    for clave, valor in (("fg_usuario", usuario), ("fg_espacio", espacio)):
        response.set_cookie(clave, valor, httponly=True, samesite="lax")


@app.post("/api/prueba/empezar")
def prueba_empezar(response: Response, request: Request, datos: dict = Body(...), db=Depends(conexion)):
    """Abre un espacio anónimo para una persona, después de aceptar el consentimiento."""
    codigo = os.environ.get("FRAUDGUARD_CODIGO")
    if codigo and datos.get("codigo") != codigo:
        raise HTTPException(403, "El código de acceso no es correcto.")
    if not datos.get("acepta"):
        raise HTTPException(400, "Para empezar hay que aceptar participar.")
    espacio = prueba.nuevo_espacio(db, request.app.state.info["dias"])
    prueba.apuntar(db, espacio, "consentimiento", {"acepta": True})
    _poner_sesion(response, "lucia", espacio)
    return {"espacio": espacio}


@app.get("/api/prueba")
def prueba_estado(s=Depends(sesion), db=Depends(conexion)):
    if not prueba.es_prueba(s["espacio"]):
        return {"es_prueba": False}
    return {"es_prueba": True, "espacio": s["espacio"], "tareas": prueba.TAREAS, "sus": prueba.SUS,
            "eventos": prueba.eventos(db, s["espacio"])}


@app.post("/api/prueba/evento")
def prueba_evento(datos: dict = Body(...), s=Depends(sesion), db=Depends(conexion)):
    if not prueba.es_prueba(s["espacio"]):
        raise HTTPException(409, "Esto solo vale en un espacio de prueba.")
    tipo, contenido = datos.get("tipo"), datos.get("datos") or {}
    if tipo not in ("tarea_empieza", "tarea_termina", "cuestionario"):
        raise HTTPException(400, "Ese apunte no existe.")
    if tipo == "cuestionario" and prueba.puntuacion_sus(contenido.get("sus") or []) is None:
        raise HTTPException(400, "Contesta las diez preguntas, de 1 a 5.")
    prueba.apuntar(db, s["espacio"], tipo, {**contenido, "usuario": s["usuario"]})
    return {"eventos": prueba.eventos(db, s["espacio"])}


@app.post("/api/prueba/cambiar")
def prueba_cambiar(response: Response, datos: dict = Body(...), s=Depends(sesion)):
    """En la prueba, la misma persona pasa de Lucía a Jorge (y vuelta) sin salir de su espacio."""
    if not prueba.es_prueba(s["espacio"]) or datos.get("usuario") not in ("lucia", "jorge"):
        raise HTTPException(409, "Esto solo vale en un espacio de prueba.")
    _poner_sesion(response, datos["usuario"], s["espacio"])
    return {"usuario": datos["usuario"], "espacio": s["espacio"]}


@app.get("/api/prueba/resultados")
def prueba_resultados(request: Request, db=Depends(conexion)):
    """Solo desde el propio Mac: nunca a través del túnel."""
    local = request.client and request.client.host in ("127.0.0.1", "::1", "testclient")
    if not local or any(h.startswith("cf-") for h in request.headers):
        raise HTTPException(403, "Los resultados solo se ven desde el ordenador de la prueba.")
    return prueba.resultados(db)


def _situacion(db, s, caso, propuestas):
    e = trabajo.estado(db, s["espacio"], caso)
    nombre = lambda u: trabajo.USUARIOS[u]["nombre"] if u in trabajo.USUARIOS else u  # noqa: E731
    if e["estado"] == "cerrado":
        p = next((x for x in reversed(propuestas) if x["estado"] == "aprobada"), None)
        quien = f", aprobado por {nombre(p['responsable'])}" if p else ""
        return f"cerrado: {comunicaciones.OPCIONES.get(e['resultado'], e['resultado'])}{quien}"
    if e["estado"] == "propuesto":
        p = propuestas[-1]
        return f"{nombre(p['analista'])} propone {comunicaciones.OPCIONES.get(p['opcion'], p['opcion'])}; pendiente de decidir"
    return {"esperando información": "esperando información"}.get(e["estado"], "en estudio, sin propuesta todavía")


@app.get("/api/casos/{caso}/comunicaciones")
def comunicaciones_del_caso(caso: int, s=Depends(sesion), db=Depends(conexion)):
    """Los borradores que salen del caso: las dos peticiones de información, la comunicación al SEPBLAC y el
    expediente completo. Se revisan y se envían por los cauces del banco; la pantalla no envía nada."""
    f = _ficha(db, s, caso)
    nombre = lambda u: trabajo.USUARIOS[u]["nombre"] if u in trabajo.USUARIOS else u  # noqa: E731
    propuestas = [{**p, "nombre_analista": nombre(p["analista"]), "nombre_responsable": nombre(p["responsable"])}
                  for p in trabajo.propuestas_del_caso(db, s["espacio"], caso)]
    informe = db.execute("SELECT min(dia) FROM registro WHERE espacio = ? AND caso = ? AND accion = ?",
                         (s["espacio"], caso, "Pide el informe del asistente")).fetchone()[0]
    vistas = db.execute("""SELECT count(*) FROM vistas v JOIN alertas a ON a.id = v.alerta
                           WHERE v.espacio = ? AND a.caso = ? AND a.dia <= ?""", (s["espacio"], caso, s["dia"])).fetchone()[0]
    datos = {"expediente": trabajo.expediente(db, s["espacio"], caso), "peticiones": trabajo.peticiones(db, s["espacio"], caso),
             "propuestas": propuestas, "informe": informe, "vistas": vistas,
             "situacion": _situacion(db, s, caso, propuestas)}
    filas = _filas_registro(db.execute("SELECT * FROM registro WHERE espacio = ? AND caso = ? ORDER BY id",
                                       (s["espacio"], caso)).fetchall())
    return {"gestor": comunicaciones.al_gestor(f), "cliente": comunicaciones.al_cliente(f),
            "sepblac": comunicaciones.comunicacion(f, casos.reglas(db), datos),
            "expediente": comunicaciones.expediente(f, datos, filas)}


# ---------- Trabajo sobre el caso ----------

@app.post("/api/casos/{caso}/vistas")
def vistas(caso: int, datos: dict = Body(...), s=Depends(sesion), db=Depends(conexion)):
    f = _ficha(db, s, caso)
    if datos.get("todas"):
        ids = [r[0] for r in db.execute("SELECT id FROM alertas WHERE caso = ? AND dia <= ?", (caso, s["dia"]))]
    else:
        ids = [int(a) for a in datos.get("alertas", [])]
    try:
        n = trabajo.marcar_vistas(db, s["espacio"], s["dia"], s["usuario"], caso, ids)
    except trabajo.NoPermitido as e:
        no_permitido(e)
    return {"marcadas": n, "trabajo": _trabajo(db, s, caso, f)}


@app.put("/api/casos/{caso}/expediente")
def guardar_expediente(caso: int, datos: dict = Body(...), s=Depends(sesion), db=Depends(conexion)):
    f = _ficha(db, s, caso)
    try:
        trabajo.guardar_expediente(db, s["espacio"], s["dia"], s["usuario"], caso, datos)
    except trabajo.NoPermitido as e:
        no_permitido(e)
    return _trabajo(db, s, caso, f)


@app.post("/api/casos/{caso}/informacion")
def informacion(caso: int, datos: dict = Body(...), s=Depends(sesion), db=Depends(conexion)):
    f = _ficha(db, s, caso)
    try:
        if datos.get("accion") == "recibida":
            trabajo.informacion_recibida(db, s["espacio"], s["dia"], s["usuario"], caso, datos.get("texto"))
        else:
            trabajo.pedir_informacion(db, s["espacio"], s["dia"], s["usuario"], caso, datos.get("texto"), datos.get("para"))
    except trabajo.NoPermitido as e:
        no_permitido(e)
    return _trabajo(db, s, caso, f)


@app.post("/api/casos/{caso}/propuesta")
def proponer(caso: int, datos: dict = Body(...), s=Depends(sesion), db=Depends(conexion)):
    f = _ficha(db, s, caso)
    try:
        trabajo.proponer(db, s["espacio"], s["dia"], s["usuario"], caso, datos.get("opcion"), datos.get("motivo"))
    except trabajo.NoPermitido as e:
        no_permitido(e)
    return _trabajo(db, s, caso, f)


@app.get("/api/pendientes")
def pendientes(s=Depends(sesion), db=Depends(conexion)):
    lista = trabajo.pendientes(db, s["espacio"])
    for p in lista:
        p["nombre_analista"] = trabajo.USUARIOS[p["analista"]]["nombre"]
        p["puede_decidir"] = s["papel"] == "responsable" and p["analista"] != s["usuario"]
        p["expediente"] = trabajo.expediente(db, s["espacio"], p["caso"])
    return {"pendientes": lista}


@app.post("/api/propuestas/{propuesta}/decision")
def decidir(propuesta: int, datos: dict = Body(...), s=Depends(sesion), db=Depends(conexion)):
    try:
        trabajo.decidir(db, s["espacio"], s["dia"], s["usuario"], propuesta, datos.get("decision"), datos.get("comentario"))
    except trabajo.NoPermitido as e:
        no_permitido(e)
    return {"ok": True}


# ---------- Registro y ayuda ----------

def _filas_registro(filas):
    return [{**dict(f), "antes": json.loads(f["antes"]) if f["antes"] else None,
             "despues": json.loads(f["despues"]) if f["despues"] else None,
             "nombre": trabajo.USUARIOS[f["usuario"]]["nombre"] if f["usuario"] in trabajo.USUARIOS else "La pantalla"}
            for f in filas]


@app.get("/api/casos/{caso}/registro")
def registro_del_caso(caso: int, s=Depends(sesion), db=Depends(conexion)):
    filas = db.execute("SELECT * FROM registro WHERE espacio = ? AND caso = ? ORDER BY id", (s["espacio"], caso)).fetchall()
    return {"filas": _filas_registro(filas), "cadena": registro.verificar(db, s["espacio"])}


@app.get("/api/registro")
def registro_del_espacio(s=Depends(sesion), db=Depends(conexion)):
    filas = db.execute("SELECT * FROM registro WHERE espacio = ? ORDER BY id DESC LIMIT 300", (s["espacio"],)).fetchall()
    return {"filas": _filas_registro(filas), "cadena": registro.verificar(db, s["espacio"])}


@app.get("/api/registro/verificar")
def verificar(s=Depends(sesion), db=Depends(conexion)):
    return registro.verificar(db, s["espacio"])


@app.get("/api/reglas")
def reglas(db=Depends(conexion)):
    r = casos.reglas(db)
    return {"reglas": [{**v, "ficha": plantillas.FICHAS["reglas"][v["codigo"]]} for v in
                       sorted(r.values(), key=lambda v: (v["estado"] != "aprobada", v["de_cada"] or 1e9))],
            "legales": plantillas.FICHAS["legales"], "glosario": plantillas.FICHAS["glosario"],
            "como_se_hace": plantillas.FICHAS["como_se_hace"]}


@app.get("/api/tarjetas")
def tarjetas():
    """Los resultados del modelo de tarjetas (datos de la ULB), tal como quedaron en el repositorio. Es otra parte
    del trabajo: la pantalla solo los enseña para poner el blanqueo en contexto."""
    try:
        with open(TARJETAS / "ajuste.csv", encoding="utf-8") as f:
            cabecera, *filas = [linea.strip().split(",") for linea in f if linea.strip()]
        return {"disponible": True, "prueba": json.loads((TARJETAS / "prueba.json").read_text(encoding="utf-8")),
                "eleccion": json.loads((TARJETAS / "eleccion.json").read_text(encoding="utf-8")),
                "ajuste": [dict(zip(cabecera, x)) for x in filas]}
    except (OSError, ValueError):
        return {"disponible": False}


@app.get("/")
def inicio():
    return RedirectResponse("/index.html")


app.mount("/figuras/tarjetas", StaticFiles(directory=TARJETAS / "figuras", check_dir=False), name="figuras")
app.mount("/", StaticFiles(directory=WEB), name="web")
