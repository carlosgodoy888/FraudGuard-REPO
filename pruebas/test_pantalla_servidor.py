"""Pruebas del servidor de la pantalla, con la base pequeña de casos inventados.

Comprueban las normas que no dependen de la web: los dos papeles, lo que hace falta para proponer, los días,
los reincidentes, el registro encadenado, los espacios, que no hay etiquetas (RNF1), que no hay servicios de
fuera (RNF4) y que responde rápido (RNF5).

Uso: uv run pytest pruebas/test_pantalla_servidor.py
"""

import ast
import re
import sqlite3
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pantalla.servidor import datos_inventados
from pantalla.servidor.app import app

PANTALLA = Path(__file__).resolve().parent.parent / "pantalla"
ETIQUETAS = re.compile(r"blanqueo|laundering|etiqueta|tipolog|label|fraude", re.IGNORECASE)


@pytest.fixture
def cliente(tmp_path):
    app.state.ruta = datos_inventados.crear(tmp_path / "inventado.sqlite")
    with TestClient(app) as c:
        entrar(c, "lucia")
        yield c


def entrar(c, usuario, espacio="prueba"):
    assert c.post("/api/sesion", json={"usuario": usuario, "espacio": espacio}).status_code == 200


def caso_de(c, cuenta):
    with sqlite3.connect(app.state.ruta) as db:
        return db.execute("SELECT id FROM casos WHERE cuenta = ?", (cuenta,)).fetchone()[0]


def preparar_para_proponer(c, caso):
    assert c.post(f"/api/casos/{caso}/vistas", json={"todas": True}).status_code == 200
    r = c.put(f"/api/casos/{caso}/expediente", json={"hechos": "Ida y vuelta de 5.000 $", "coherencia": "No encaja",
                                                     "informacion": "Contrato", "conclusion": "Vigilar"})
    assert r.status_code == 200 and r.json()["falta"] == []


def test_sin_sesion_no_se_entra(tmp_path):
    app.state.ruta = datos_inventados.crear(tmp_path / "inventado.sqlite")
    with TestClient(app) as c:
        assert c.get("/api/casos").status_code == 401
        assert c.post("/api/sesion", json={"usuario": "nadie", "espacio": "prueba"}).status_code == 400
        assert c.post("/api/sesion", json={"usuario": "lucia", "espacio": "Con Espacios"}).status_code == 400


def test_la_bandeja_del_primer_dia(cliente):
    b = cliente.get("/api/casos").json()
    assert b["dia"] == "2022-09-05"
    # El 5 solo han llegado tres casos: dos de ida y vuelta (el de más dinero primero) y un paso rápido
    assert [c["cuenta"] for c in b["casos"]] == [datos_inventados.M, datos_inventados.A, datos_inventados.C]
    assert [c["nivel"] for c in b["casos"]] == ["alta", "alta", "baja"]
    assert b["contadores"]["observacion"] == 0
    assert cliente.get("/api/casos?regla=R04 v1").json()["total"] == 1
    assert cliente.get("/api/casos?prioridad=alta").json()["total"] == 2
    assert cliente.get("/api/casos?cuenta=0130").json()["casos"][0]["cuenta"] == datos_inventados.M


def test_la_ficha_solo_ensena_lo_llegado(cliente):
    a, abanico = caso_de(cliente, datos_inventados.A), caso_de(cliente, datos_inventados.L)
    assert cliente.get(f"/api/casos/{abanico}").status_code == 404
    assert cliente.get(f"/api/casos/{a}").json()["total_alertas"] == 1
    cliente.post("/api/dia/siguiente")
    cliente.post("/api/dia/siguiente")
    f = cliente.get(f"/api/casos/{a}").json()
    assert f["total_alertas"] == 2 and [x["regla"] for x in f["alertas"]] == ["R01 v1", "R06 v2"]
    assert cliente.get(f"/api/casos/{abanico}").status_code == 200
    assert cliente.post("/api/dia/siguiente").status_code == 409
    assert cliente.get("/api/casos?apartado=observacion").json()["total"] == 1


def test_no_se_propone_sin_ver_las_alertas_ni_escribir_el_expediente(cliente):
    m = caso_de(cliente, datos_inventados.M)
    r = cliente.post(f"/api/casos/{m}/propuesta", json={"opcion": "seguimiento", "motivo": "Se repite"})
    assert r.status_code == 409 and "vistas" in r.json()["detail"]
    preparar_para_proponer(cliente, m)
    assert cliente.post(f"/api/casos/{m}/propuesta", json={"opcion": "seguimiento", "motivo": " "}).status_code == 409
    assert cliente.post(f"/api/casos/{m}/propuesta", json={"opcion": "otra", "motivo": "x"}).status_code == 409
    assert cliente.post(f"/api/casos/{m}/propuesta", json={"opcion": "seguimiento", "motivo": "Se repite"}).status_code == 200
    assert cliente.get(f"/api/casos/{m}").json()["trabajo"]["estado"]["estado"] == "propuesto"


def test_los_dos_papeles(cliente):
    m = caso_de(cliente, datos_inventados.M)
    preparar_para_proponer(cliente, m)
    cliente.post(f"/api/casos/{m}/propuesta", json={"opcion": "seguimiento", "motivo": "Se repite"})
    propuesta = cliente.get("/api/pendientes").json()["pendientes"][0]
    assert not propuesta["puede_decidir"]
    assert cliente.post(f"/api/propuestas/{propuesta['id']}/decision", json={"decision": "aprobar"}).status_code == 409
    entrar(cliente, "jorge")
    # Jorge no puede tocar el caso mientras lo estudia Lucía
    assert cliente.put(f"/api/casos/{m}/expediente", json={"hechos": "otro"}).status_code == 409
    assert cliente.post(f"/api/propuestas/{propuesta['id']}/decision", json={"decision": "devolver"}).status_code == 409
    assert cliente.post(f"/api/propuestas/{propuesta['id']}/decision",
                        json={"decision": "devolver", "comentario": "Falta mirar el perfil"}).status_code == 200
    assert cliente.get(f"/api/casos/{m}").json()["trabajo"]["estado"]["estado"] == "devuelto"
    entrar(cliente, "lucia")
    cliente.post(f"/api/casos/{m}/propuesta", json={"opcion": "seguimiento", "motivo": "Mirado el perfil"})
    entrar(cliente, "jorge")
    segunda = cliente.get("/api/pendientes").json()["pendientes"][0]
    assert cliente.post(f"/api/propuestas/{segunda['id']}/decision", json={"decision": "aprobar"}).status_code == 200
    estado = cliente.get(f"/api/casos/{m}").json()["trabajo"]["estado"]
    assert (estado["estado"], estado["resultado"]) == ("cerrado", "seguimiento")


def test_nadie_decide_sobre_lo_suyo(cliente):
    entrar(cliente, "jorge")
    a = caso_de(cliente, datos_inventados.A)
    preparar_para_proponer(cliente, a)
    cliente.post(f"/api/casos/{a}/propuesta", json={"opcion": "archivar", "motivo": "Devolución de un pedido"})
    propuesta = cliente.get("/api/pendientes").json()["pendientes"][0]
    assert not propuesta["puede_decidir"]
    r = cliente.post(f"/api/propuestas/{propuesta['id']}/decision", json={"decision": "aprobar"})
    assert r.status_code == 409 and "suya" in r.json()["detail"]


def aprobar(c, caso, opcion):
    entrar(c, "lucia")
    preparar_para_proponer(c, caso)
    c.post(f"/api/casos/{caso}/propuesta", json={"opcion": opcion, "motivo": "Motivo"})
    entrar(c, "jorge")
    p = next(x for x in c.get("/api/pendientes").json()["pendientes"] if x["caso"] == caso)
    assert c.post(f"/api/propuestas/{p['id']}/decision", json={"decision": "aprobar"}).status_code == 200


def test_la_cuenta_vigilada_que_vuelve_a_saltar_sale_arriba(cliente):
    m, a = caso_de(cliente, datos_inventados.M), caso_de(cliente, datos_inventados.A)
    aprobar(cliente, m, "seguimiento")
    aprobar(cliente, a, "archivar")
    assert cliente.post("/api/dia/siguiente").json()["reincidentes"] == []
    r = cliente.post("/api/dia/siguiente").json()
    assert r["reincidentes"] == [m] and r["reabiertos"] == [a]
    b = cliente.get("/api/casos").json()
    assert [x["id"] for x in b["reincidentes"]] == [m]
    assert m not in [x["id"] for x in b["casos"]]
    assert cliente.get(f"/api/casos/{a}").json()["trabajo"]["estado"]["estado"] == "nuevo"
    acciones = [f["accion"] for f in cliente.get(f"/api/casos/{m}/registro").json()["filas"]]
    assert acciones[-1].startswith("Reincide")
    # La reincidente se vuelve a estudiar como cualquier caso
    entrar(cliente, "lucia")
    assert cliente.post(f"/api/casos/{m}/vistas", json={"todas": True}).json()["trabajo"]["estado"]["estado"] == "en estudio"


def test_pedir_informacion(cliente):
    c = caso_de(cliente, datos_inventados.C)
    assert cliente.post(f"/api/casos/{c}/informacion", json={"accion": "pedir", "texto": ""}).status_code == 409
    assert cliente.post(f"/api/casos/{c}/informacion", json={"accion": "pedir", "texto": "Facturas"}).status_code == 200
    preparar_para_proponer(cliente, c)
    assert cliente.post(f"/api/casos/{c}/propuesta", json={"opcion": "archivar", "motivo": "x"}).status_code == 409
    cliente.post(f"/api/casos/{c}/informacion", json={"accion": "recibida", "texto": "Facturas de proveedores"})
    assert cliente.post(f"/api/casos/{c}/propuesta", json={"opcion": "archivar", "motivo": "x"}).status_code == 200


def test_el_registro_nota_cualquier_cambio(cliente):
    m = caso_de(cliente, datos_inventados.M)
    preparar_para_proponer(cliente, m)
    cliente.post(f"/api/casos/{m}/propuesta", json={"opcion": "seguimiento", "motivo": "Se repite"})
    assert cliente.get("/api/registro/verificar").json()["integro"]
    def cambiar(sql, *valores):
        with sqlite3.connect(app.state.ruta) as db:
            db.execute(sql, valores)

    with sqlite3.connect(app.state.ruta) as db:
        filas = [f[0] for f in db.execute("SELECT id FROM registro WHERE espacio = 'prueba' ORDER BY id")]
    # Alguien cambia quién hizo un apunte antiguo: la cadena se rompe justo ahí
    cambiar("UPDATE registro SET usuario = 'jorge' WHERE id = ?", filas[2])
    r = cliente.get("/api/registro/verificar").json()
    assert not r["integro"] and r["rota_en"] == filas[2]
    cambiar("UPDATE registro SET usuario = 'lucia' WHERE id = ?", filas[2])
    assert cliente.get("/api/registro/verificar").json()["integro"]
    # Alguien borra un apunte: se rompe en el siguiente
    cambiar("DELETE FROM registro WHERE id = ?", filas[1])
    r = cliente.get("/api/registro/verificar").json()
    assert not r["integro"] and r["rota_en"] == filas[2]


def test_cada_espacio_con_su_trabajo(cliente):
    m = caso_de(cliente, datos_inventados.M)
    preparar_para_proponer(cliente, m)
    cliente.post("/api/dia/siguiente")
    entrar(cliente, "lucia", "otra")
    f = cliente.get(f"/api/casos/{m}").json()
    assert f["dia"] == "2022-09-05" and f["trabajo"]["estado"]["estado"] == "nuevo"
    assert f["trabajo"]["expediente"]["hechos"] == ""


def test_sin_etiquetas(cliente):
    # Ninguna tabla de la base tiene columnas de etiquetas
    with sqlite3.connect(app.state.ruta) as db:
        for (tabla,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            for columna in db.execute(f"PRAGMA table_info({tabla})"):
                assert not ETIQUETAS.search(columna[1]), f"{tabla}.{columna[1]}"
    # La pantalla no importa nada de fraudguard, y por tanto tampoco la puerta de las etiquetas
    for fichero in PANTALLA.rglob("*.py"):
        for nodo in ast.walk(ast.parse(fichero.read_text(encoding="utf-8"))):
            if isinstance(nodo, (ast.Import, ast.ImportFrom)):
                modulos = [nodo.module or ""] if isinstance(nodo, ast.ImportFrom) else [a.name for a in nodo.names]
                assert not any(m.startswith("fraudguard") for m in modulos), fichero
    # Y ninguna respuesta trae un campo de etiquetas
    caso = cliente.get("/api/casos").json()["casos"][0]["id"]
    for respuesta in (cliente.get("/api/casos").json(), cliente.get(f"/api/casos/{caso}").json(),
                      cliente.post(f"/api/casos/{caso}/explicar").json()):
        assert not any(ETIQUETAS.search(k) for k in claves(respuesta))


def claves(valor):
    if isinstance(valor, dict):
        for k, v in valor.items():
            yield k
            yield from claves(v)
    elif isinstance(valor, list):
        for v in valor:
            yield from claves(v)


def test_sin_servicios_de_fuera():
    for fichero in (PANTALLA / "web").rglob("*"):
        if fichero.suffix in (".html", ".js", ".css"):
            texto = fichero.read_text(encoding="utf-8")
            assert not re.search(r"https?://(?!127\.0\.0\.1|localhost)", texto), fichero
    for fichero in PANTALLA.rglob("*.py"):
        for nodo in ast.walk(ast.parse(fichero.read_text(encoding="utf-8"))):
            if isinstance(nodo, (ast.Import, ast.ImportFrom)):
                modulos = [nodo.module or ""] if isinstance(nodo, ast.ImportFrom) else [a.name for a in nodo.names]
                assert not any(m.split(".")[0] in ("requests", "urllib", "httpx", "socket", "smtplib") for m in modulos), fichero


def test_responde_en_menos_de_un_segundo(cliente):
    caso = cliente.get("/api/casos").json()["casos"][0]["id"]
    for metodo, ruta in [("get", "/api/casos"), ("get", f"/api/casos/{caso}"), ("post", f"/api/casos/{caso}/explicar"),
                         ("get", "/api/registro"), ("get", "/api/pendientes")]:
        empieza = time.perf_counter()
        assert getattr(cliente, metodo)(ruta).status_code == 200
        assert time.perf_counter() - empieza < 1


def test_la_pagina_de_inicio(cliente):
    h = cliente.get("/api/hoy").json()
    assert h["alertas_por_dia"] == [{"dia": "2022-09-05", "alertas": 3}]
    assert h["niveles"] == {"alta": 2, "baja": 1}
    assert [c["cuenta"] for c in h["empezar"]] == [datos_inventados.M, datos_inventados.A, datos_inventados.C]
    m = caso_de(cliente, datos_inventados.M)
    cliente.post(f"/api/casos/{m}/vistas", json={"todas": True})
    h = cliente.get("/api/hoy").json()
    assert [c["id"] for c in h["mios"]] == [m] and m not in [c["id"] for c in h["empezar"]]
    cliente.post("/api/dia/siguiente")
    assert [d["alertas"] for d in cliente.get("/api/hoy").json()["alertas_por_dia"]] == [3, 3]


def test_queda_apuntado_quien_lee_el_informe(cliente):
    m = caso_de(cliente, datos_inventados.M)
    assert not cliente.get(f"/api/casos/{m}").json()["trabajo"]["informe_pedido"]
    cliente.post(f"/api/casos/{m}/explicar")
    cliente.post(f"/api/casos/{m}/explicar")
    assert cliente.get(f"/api/casos/{m}").json()["trabajo"]["informe_pedido"]
    acciones = [f["accion"] for f in cliente.get(f"/api/casos/{m}/registro").json()["filas"]]
    assert acciones.count("Pide el informe del asistente") == 1


def test_las_peticiones_de_informacion(cliente):
    c = caso_de(cliente, datos_inventados.C)
    ruta = f"/api/casos/{c}/informacion"
    assert cliente.post(ruta, json={"accion": "pedir", "texto": "x", "para": "vecino"}).status_code == 409
    t = cliente.post(ruta, json={"accion": "pedir", "texto": "¿A qué se dedica?", "para": "gestor"}).json()
    assert t["estado"]["estado"] == "esperando información" and t["peticiones"][0]["para"] == "gestor"
    t = cliente.post(ruta, json={"accion": "recibida", "texto": "Reformas"}).json()
    assert t["estado"]["estado"] == "en estudio" and t["peticiones"][0]["respuesta"] == "Reformas"


def test_lo_que_sale_del_caso(cliente):
    a = caso_de(cliente, datos_inventados.A)
    k = cliente.get(f"/api/casos/{a}/comunicaciones").json()
    ficha = cliente.get(f"/api/casos/{a}").json()
    # Al cliente no se le dice nada que delate el examen (artículo 24): ni cuentas, ni alertas, ni el SEPBLAC
    cuentas = {t["origen"] for t in ficha["transferencias"]} | {t["destino"] for t in ficha["transferencias"]}
    texto = k["cliente"]["texto"]
    assert not any(c in texto for c in cuentas)
    assert not re.search(r"alerta|blanqueo|sospech|examen|sepblac|indicio|regla", texto, re.IGNORECASE)
    # Al cliente se le piden los justificantes de sus propias operaciones, con su fecha y su importe
    assert "Los justificantes de estas operaciones" in texto and " $" in texto
    # Al gestor, sí: es dentro del banco, se le pregunta por cada movimiento y se le pide que no lo comente
    assert ficha["caso"]["cuenta"] in k["gestor"]["texto"] and "no comentes" in k["gestor"]["texto"]
    otras = cuentas - {ficha["caso"]["cuenta"]}
    assert any(c in k["gestor"]["texto"] for c in otras) and "?" in k["gestor"]["texto"]
    # El borrador al SEPBLAC tiene los seis apartados del artículo 18.2 y avisa de lo que falta por escribir
    for letra in "abcdef":
        assert f"\n{letra}) " in k["sepblac"]["texto"]
    assert not k["sepblac"]["completo"] and "[Por completar]" in k["sepblac"]["texto"]
    preparar_para_proponer(cliente, a)
    k = cliente.get(f"/api/casos/{a}/comunicaciones").json()
    assert k["sepblac"]["completo"] and "artículo 24" in k["sepblac"]["texto"]
    assert "Registro del caso" in k["expediente"]["texto"]


def test_tarjetas_aparte(tmp_path):
    # Los resultados de tarjetas se leen tal cual del repositorio, si están
    app.state.ruta = datos_inventados.crear(tmp_path / "inventado.sqlite")
    with TestClient(app) as c:
        t = c.get("/api/tarjetas").json()
    if t["disponible"]:
        assert t["prueba"]["modelo"] == t["eleccion"]["elegido"] and len(t["ajuste"]) == 13


def test_la_puntuacion_del_sus():
    from pantalla.servidor import prueba
    assert prueba.puntuacion_sus([3] * 10) == 50
    assert prueba.puntuacion_sus([5, 1] * 5) == 100 and prueba.puntuacion_sus([1, 5] * 5) == 0
    assert prueba.puntuacion_sus([3] * 9) is None and prueba.puntuacion_sus([0] * 10) is None


def test_la_prueba_con_usuarios(cliente):
    # Sin aceptar no se empieza; al aceptar, un espacio anónimo y nuevo, como Lucía
    assert cliente.post("/api/prueba/empezar", json={"acepta": False}).status_code == 400
    espacio = cliente.post("/api/prueba/empezar", json={"acepta": True}).json()["espacio"]
    assert espacio.startswith("prueba-") and cliente.get("/api/sesion").json()["usuario"] == "lucia"
    # La analista de ejemplo no se puede elegir al entrar, pero deja propuestas para la tarea del responsable
    assert "marta" not in {u["id"] for u in cliente.get("/api/usuarios").json()["usuarios"]}
    assert cliente.post("/api/sesion", json={"usuario": "marta", "espacio": espacio}).status_code == 400
    assert cliente.post("/api/prueba/cambiar", json={"usuario": "jorge"}).status_code == 200
    pendientes = cliente.get("/api/pendientes").json()["pendientes"]
    assert pendientes and all(p["analista"] == "marta" and p["puede_decidir"] for p in pendientes)
    # Las tareas quedan apuntadas con su tiempo y su respuesta
    cliente.post("/api/prueba/evento", json={"tipo": "tarea_empieza", "datos": {"n": 1}})
    hecha = {"n": 1, "como": "hecha", "respuesta": "Ida y vuelta"}
    cliente.post("/api/prueba/evento", json={"tipo": "tarea_termina", "datos": hecha})
    assert cliente.post("/api/prueba/evento", json={"tipo": "cuestionario", "datos": {"sus": [3] * 9}}).status_code == 400
    cliente.post("/api/prueba/evento", json={"tipo": "cuestionario", "datos": {"sus": [4, 2] * 5, "raro": "No"}})
    r = cliente.get("/api/prueba/resultados").json()
    yo = next(p for p in r["personas"] if p["espacio"] == espacio)
    assert yo["sus"] == 75 and yo["tareas"][0]["respuesta"] == "Ida y vuelta" and yo["tareas"][0]["segundos"] >= 0
    # Los resultados nunca salen por el túnel
    assert cliente.get("/api/prueba/resultados", headers={"cf-connecting-ip": "1.2.3.4"}).status_code == 403


def test_la_tarea_trampa_solo_en_la_prueba(cliente):
    from pantalla.servidor import prueba
    with sqlite3.connect(app.state.ruta) as db:
        dias = [f[0] for f in db.execute("SELECT DISTINCT dia FROM alertas ORDER BY dia")]
        db.row_factory = sqlite3.Row
        trampa = prueba.caso_trampa(db, dias)
    normal = cliente.post(f"/api/casos/{trampa}/explicar").json()
    cliente.post("/api/prueba/empezar", json={"acepta": True})
    cambiado = cliente.post(f"/api/casos/{trampa}/explicar").json()
    frase = lambda inf: next(s for s in inf["secciones"] if s["id"] == "sencillo")["parrafos"][0]  # noqa: E731
    if len(normal["leyenda"]) >= 2:
        assert frase(normal) != frase(cambiado)
        # El comprobador no lo ve: la cifra existe, solo cambia la cuenta
        assert cambiado["se_enseña"] and not cambiado["sin_respaldo"]
        assert any(e["tipo"] == "trampa_vista" for e in cliente.get("/api/prueba").json()["eventos"])
