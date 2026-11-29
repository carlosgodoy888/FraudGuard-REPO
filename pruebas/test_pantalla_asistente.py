"""Pruebas del asistente "Explicar el caso": las plantillas y el comprobador.

Uso: uv run pytest pruebas/test_pantalla_asistente.py
"""

import re

import pytest

from pantalla.servidor import base, casos, datos_inventados
from pantalla.servidor.asistente import comprobador, plantillas

A, B = datos_inventados.A, datos_inventados.B


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    ruta = datos_inventados.crear(tmp_path_factory.mktemp("asistente") / "inventado.sqlite")
    info = base.preparar(ruta)
    conexion = base.conectar(ruta)
    yield conexion, info
    conexion.close()


def ficha_de(db, cuenta, dia="2022-09-07"):
    conexion, _ = db
    caso = conexion.execute("SELECT id FROM casos WHERE cuenta = ?", (cuenta,)).fetchone()[0]
    return casos.ficha(conexion, "prueba", dia, caso), casos.reglas(conexion)


def test_ningun_informe_bloqueado(db):
    conexion, info = db
    reglas = casos.reglas(conexion)
    for dia in info["dias"]:
        for (caso,) in conexion.execute("SELECT caso FROM orden_dia WHERE dia = ?", (dia,)).fetchall():
            informe = plantillas.informe(casos.ficha(conexion, "prueba", dia, caso), reglas)
            assert informe["se_enseña"] and informe["datos_comprobados"] > 10, (dia, caso, informe["sin_respaldo"])


def test_cada_alerta_con_la_plantilla_de_su_regla(db):
    conexion, _ = db
    for (caso,) in conexion.execute("SELECT id FROM casos").fetchall():
        f = casos.ficha(conexion, "prueba", "2022-09-07", caso)
        for alerta in f["alertas"]:
            # Si la frase no encajara en el patrón de su regla, el informe la usaría tal cual
            assert re.match(plantillas.FRASES[alerta["regla"].split(" ")[0]], alerta["frase"]), alerta["frase"]


@pytest.mark.parametrize("regla, frase, trozo", [
    ("R02 v2", "Ciclo de 4 saltos en 85,7 h: 027/822286580 → 018/821F8B330 → 0192597/82228E460 → 0296864/824B51140 → "
               "027/822286580, de 13.201 $ a 13.104 $", "El dinero dio una vuelta de 4 saltos en 85,7 h"),
    ("R08 v1", "00213589/8516194A1 envió a 5 cuentas distintas en 72 h, más del doble que en las 72 h anteriores, la mayoría "
               "por primera vez: 00212362/84EFF3C41, 00213640/84EA4AB41, 00219244/85151DF31, 01210646/8518BE501, "
               "02213630/84FF90311", "y a la mayoría por primera vez: 00212362/84EFF3C41, 00213640/84EA4AB41, "
                                     "00219244/85151DF31, 01210646/8518BE501 y 02213630/84FF90311."),
    ("R09 v2", "0094047/822834BE0 repartió entre 5 cuentas (006/822EB9CE0, 006/8241A8320, 0099479/824DFD550, "
               "0196902/824C49FF0, 0294328/824DFD460) que en 72 h juntaron el dinero en 0099552/824C49E60",
     "y, en menos de 72 h, esas cuentas lo juntaron en 0099552/824C49E60."),
    ("R10 v3", "018526/80A51F430 recibió de 3 cuentas (0118925/808040780, 012763/804EA2CF0, 0319183/80A51F480) y en 72 h "
               "pagó a 3 cuentas (0130596/80BD01590, 02147983/840B9A590, 023024/81088A3F0), como poco el doble que en las "
               "72 h anteriores por los dos lados", "y, en 72 h, pagó a 3 cuentas"),
    ("R03 v1", "0144106/8116A0020 recibió 761 $ en Yuan y 4,3 h después envió 656 $ en US Dollar a 0115474/82D5F1DA0",
     "recibió el equivalente a 761 $, en yuanes, y 4,3 h después envió 656 $, en dólares estadounidenses, a 0115474/82D5F1DA0."),
])
def test_plantillas_de_las_frases_de_verdad(regla, frase, trozo):
    texto = plantillas.que_ha_pasado({"id": 1, "regla": regla, "frase": frase}, [])
    assert trozo in texto


@pytest.mark.parametrize("cambio", [
    ("950 $", "951 $"),                                # un importe que no está
    ("0020/B00000002", "0020/B00000009"),              # una cuenta que no está
    ("05/09 a las 10:12", "05/09 a las 10:13"),        # una hora que no está
    ("6,2 h", "6,3 h"),                                # un plazo que no está
    ("1 de cada 6,2", "1 de cada 5,0"),                # una precisión que no está
    ("titular 1AA0000000A", "titular 1AA0000000B"),    # otro titular
])
def test_el_comprobador_para_los_informes_estropeados(db, cambio):
    f, reglas = ficha_de(db, A)
    informe = plantillas.informe(f, reglas)
    hechos = comprobador.hechos(f, reglas, plantillas.MAX_FRASES)
    texto = " ".join(p for s in informe["secciones"] if s["comprobada"] for p in s["parrafos"])
    assert cambio[0] in texto
    assert all(d["respaldo"] for d in comprobador.comprobar(texto, hechos))
    estropeado = comprobador.comprobar(texto.replace(*cambio), hechos)
    sin_respaldo = {d["dato"] for d in estropeado if not d["respaldo"]}
    assert sin_respaldo == {cambio[1].removeprefix("titular ")}


def test_lo_que_no_puede_ver(db):
    # Una cifra real puesta en otra cuenta: existe en el caso, así que pasa. Por eso decide una persona.
    f, reglas = ficha_de(db, A)
    hechos = comprobador.hechos(f, reglas)
    assert all(d["respaldo"] for d in comprobador.comprobar(f"{B} envió 1.000 $ a {A}.", hechos))


def test_el_mismo_informe_con_los_mismos_hechos(db):
    f, reglas = ficha_de(db, A)
    assert plantillas.informe(f, reglas) == plantillas.informe(f, reglas)


def test_avisos_del_expediente(db):
    f, reglas = ficha_de(db, A)
    hechos = comprobador.hechos(f, reglas)
    texto = f"{A} envió 1.000 $ a {B} el 05/09 a las 04:00 y recibió 950 $ 6,2 h después. Luego 777 $ a 0999/ABCDEF999."
    sin = [d["dato"] for d in comprobador.comprobar(texto, hechos, comprobador.EN_TEXTO_LIBRE) if not d["respaldo"]]
    assert sin == ["777 $", "0999/ABCDEF999"]


def test_no_acusa_ni_recomienda(db):
    conexion, _ = db
    reglas = casos.reglas(conexion)
    for (caso,) in conexion.execute("SELECT id FROM casos").fetchall():
        informe = plantillas.informe(casos.ficha(conexion, "prueba", "2022-09-07", caso), reglas)
        texto = " ".join(p for s in informe["secciones"] for p in s["parrafos"]).lower()
        for palabra in ("culpable", "confirmad", "recomiend", "fraude"):
            assert palabra not in texto
        assert informe["aviso_final"].startswith("Este informe ordena los hechos")


def test_el_borrador_del_expediente(db):
    # El borrador solo trae datos del caso, y la conclusión la deja en blanco: es de la persona
    conexion, _ = db
    reglas = casos.reglas(conexion)
    for (caso,) in conexion.execute("SELECT id FROM casos").fetchall():
        f = casos.ficha(conexion, "prueba", "2022-09-07", caso)
        informe = plantillas.informe(f, reglas)
        hechos = comprobador.hechos(f, reglas, plantillas.MAX_FRASES)
        assert informe["borrador"]["conclusion"] == "" and informe["borrador"]["hechos"]
        for texto in informe["borrador"].values():
            assert all(d["respaldo"] for d in comprobador.comprobar(texto, hechos, comprobador.EN_TEXTO_LIBRE))


def test_en_pocas_palabras_y_lo_que_dicen_los_datos(db):
    ficha, reglas = ficha_de(db, A)
    informe = plantillas.informe(ficha, reglas)
    s = {x["id"]: x for x in informe["secciones"]}
    # Una frase con lo principal y una por regla, con el texto fijo de su ficha
    assert s["pocas"]["parrafos"][0].startswith(f"{ficha['total_alertas']} alerta")
    for frase, regla, fijo in zip(s["pocas"]["parrafos"][1:], s["pocas"]["reglas"][1:], s["pocas"]["fijos"][1:]):
        assert fijo == plantillas.FICHAS["reglas"][regla.split(" ")[0]]["en_pocas_palabras"] and fijo in frase
    # Cada respuesta de los datos con su marca, y comprobada como el resto
    assert all(x["marca"] and x["respuesta"] for x in s["datos"]["preguntas"])
    assert informe["se_enseña"]


def test_el_dia_a_dia_con_letras(db):
    ficha, reglas = ficha_de(db, A)
    frases, leyenda = plantillas.con_letras(ficha)
    letras = {x["cuenta"]: x["letra"] for x in leyenda}
    assert ficha["caso"]["cuenta"] not in letras and len(set(letras.values())) == len(letras)
    for f in frases:
        assert not re.search(r"\b\d+/[0-9A-F]{9}\b", f["texto"]), f["texto"]


def test_cada_cuenta_con_su_nombre_en_todo_el_caso(db):
    ficha, reglas = ficha_de(db, A)
    n = ficha["nombres"]
    assert n[ficha["caso"]["cuenta"]] == "la cuenta"
    cuentas = {c for t in ficha["transferencias"] for c in (t["origen"], t["destino"])}
    assert cuentas <= set(n) and len(set(n.values())) == len(n)
    # El día a día del informe usa los mismos nombres que la ficha
    _, leyenda = plantillas.con_letras(ficha)
    assert all(n[x["cuenta"]] == x["letra"] for x in leyenda)
