"""El informe de "Explicar el caso", hecho con plantillas.

Cada plantilla saca los huecos de la frase de su alerta (el formato de cada frase es fijo, lo escribe la
regla congelada) y de sus transferencias, y los pone en una frase en orden de tiempo. No hay inteligencia
artificial: con los mismos hechos sale siempre el mismo informe (RNF7). Después, el comprobador busca cada
dato en los hechos del caso y, si falta alguno, el informe no se enseña (RNF2).
"""

import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from pantalla.servidor import formato
from pantalla.servidor.asistente import comprobador

FICHAS = json.loads((Path(__file__).parent / "fichas.json").read_text(encoding="utf-8"))
MAX_FRASES = 25  # en "Qué ha pasado"; las demás alertas se cuentan por regla
PENDIENTE = " (resumido con nuestras palabras; falta copiar el texto oficial del catálogo)"

C = r"\d+/[0-9A-F]{9}"
D = r"\d{1,3}(?:\.\d{3})*|\d+"
H = r"\d+,\d"
DOBLE = r"más del doble que en las \d+ h anteriores"
FRASES = {
    "R01": rf"^(?P<a>{C}) envió (?P<x>{D}) \$ a (?P<b>{C}) y (?P=b) le devolvió (?P<y>{D}) \$ (?P<p>{H}) h después$",
    "R02": rf"^Ciclo de (?P<n>\d+) saltos en (?P<p>{H}) h: (?P<cadena>.+), de (?P<x>{D}) \$ a (?P<y>{D}) \$$",
    "R03": (rf"^(?P<a>{C}) recibió (?P<x>{D}) \$ en (?P<m1>.+?) y (?P<p>{H}) h después envió (?P<y>{D}) \$ "
            rf"en (?P<m2>.+?) a (?P<b>{C})$"),
    "R04": rf"^(?P<a>{C}) recibió (?P<x>{D}) \$ de (?P<de>.+?) y (?P<p>{H}) h después reenvió (?P<y>{D}) \$ a (?P<b>{C})$",
    "R06": (rf"^(?P<a>{C}) recibió de (?P<n>\d+) cuentas distintas en (?P<h>\d+) h, {DOBLE}, "
            rf"la mayoría por primera vez: (?P<lista>.+)$"),
    "R07": rf"^(?P<a>{C}) envió a (?P<n>\d+) cuentas distintas en (?P<h>\d+) h, {DOBLE}: (?P<lista>.+)$",
    "R08": (rf"^(?P<a>{C}) envió a (?P<n>\d+) cuentas distintas en (?P<h>\d+) h, {DOBLE}, "
            rf"la mayoría por primera vez: (?P<lista>.+)$"),
    "R09": (rf"^(?P<a>{C}) repartió entre (?P<n>\d+) cuentas \((?P<lista>.+)\) que en (?P<h>\d+) h juntaron el dinero "
            rf"en (?P<f>{C})$"),
    "R10": (rf"^(?P<a>{C}) recibió de (?P<n>\d+) cuentas \((?P<l1>.+?)\) y en (?P<h>\d+) h pagó a (?P<m>\d+) cuentas "
            rf"\((?P<l2>.+?)\), como poco el doble que en las \d+ h anteriores por los dos lados$"),
    "R11": rf"^Cadena de 3 saltos, cada uno en menos de (?P<h>\d+) h: (?P<cadena>.+), de (?P<x>{D}) \$ a (?P<y>{D}) \$$",
    "R13": (rf"^(?P<a>{C}) envió (?P<x>{D}) \$ a (?P<b>{C}), a la que nunca había pagado, (?P<p>{H}) h después de hacer "
            rf"saltar (?P<reglas>.+)$"),
    "R14": (rf"^(?P<a>{C}) recibió (?P<x>{D}) \$ de (?P<n>\d+) cuentas en 30 h, (?P<k>\d+) por primera vez "
            rf"\((?P<lista>.+?)\), y en 6 h sacó (?P<y>{D}) \$, el (?P<pct>\d+) %, hacia (?P<hacia>.+)$"),
}


def _lista(texto):
    return formato.lista(texto.split(", "))


def _monedas(texto):
    return formato.lista(formato.moneda(m) for m in texto.split(", "))


def _con_moneda(importe, monedas):
    if monedas == "US Dollar":
        return f"{importe} $, en dólares estadounidenses"
    return f"el equivalente a {importe} $, en {_monedas(monedas)}"


def que_ha_pasado(alerta, transferencias):
    """La frase de una alerta con la plantilla de su regla. Si la frase no tiene el formato esperado, se
    usa tal cual: también es un hecho, lo escribió la regla."""
    codigo = alerta["regla"].split(" ")[0]
    m = re.match(FRASES.get(codigo, "$^"), alerta["frase"])
    if m is None:
        return alerta["frase"] + "."
    g = m.groupdict()
    if codigo == "R01":
        idas = [t["fecha_hora"] for t in transferencias
                if t["origen"] == g["a"] and t["destino"] == g["b"] and alerta["id"] in t["alertas"]]
        cuando = f"El {formato.momento(min(idas))}, " if idas else ""
        return (f"{cuando}{g['a']} envió {g['x']} $ a {g['b']}. {g['p']} h después, {g['b']} le devolvió "
                f"{g['y']} $.")
    if codigo == "R02":
        return (f"El dinero dio una vuelta de {g['n']} saltos en {g['p']} h: {g['cadena']}. "
                f"Salió con {g['x']} $ y volvió con {g['y']} $.")
    if codigo == "R03":
        return (f"{g['a']} recibió {_con_moneda(g['x'], g['m1'])}, y {g['p']} h después envió "
                f"{_con_moneda(g['y'], g['m2'])}, a {g['b']}.")
    if codigo == "R04":
        return f"{g['a']} recibió {g['x']} $ de {_lista(g['de'])} y, {g['p']} h después, reenvió {g['y']} $ a {g['b']}."
    if codigo == "R06":
        return (f"{g['a']} recibió dinero de {g['n']} cuentas distintas en {g['h']} h, más del doble que en las "
                f"{g['h']} h anteriores, y de la mayoría por primera vez: {_lista(g['lista'])}.")
    if codigo in ("R07", "R08"):
        nuevas = ", y a la mayoría por primera vez" if codigo == "R08" else ""
        return (f"{g['a']} envió dinero a {g['n']} cuentas distintas en {g['h']} h, más del doble que en las "
                f"{g['h']} h anteriores{nuevas}: {_lista(g['lista'])}.")
    if codigo == "R09":
        return (f"{g['a']} repartió dinero entre {g['n']} cuentas ({_lista(g['lista'])}) y, en menos de {g['h']} h, "
                f"esas cuentas lo juntaron en {g['f']}.")
    if codigo == "R10":
        return (f"{g['a']} recibió dinero de {g['n']} cuentas ({_lista(g['l1'])}) y, en {g['h']} h, pagó a {g['m']} "
                f"cuentas ({_lista(g['l2'])}), como poco el doble que en las {g['h']} h anteriores por los dos lados.")
    if codigo == "R11":
        return (f"El dinero dio tres saltos seguidos, cada uno en menos de {g['h']} h: {g['cadena']}. "
                f"Empezó con {g['x']} $ y terminó con {g['y']} $.")
    if codigo == "R13":
        return (f"{g['a']} envió {g['x']} $ a {g['b']}, a la que nunca había pagado, {g['p']} h después de hacer "
                f"saltar {_lista(g['reglas'])}.")
    if codigo == "R14":
        return (f"{g['a']} recibió {g['x']} $ de {g['n']} cuentas en 30 h ({_lista(g['lista'])}), {g['k']} de ellas "
                f"por primera vez, y en 6 h sacó {g['y']} $, el {g['pct']} %, hacia {_lista(g['hacia'])}.")
    return alerta["frase"] + "."


def _veces(n, singular, plural=None):
    return f"{formato.numero(n)} {singular if n == 1 else plural or singular + 's'}"


def resumen(ficha, reglas):
    caso, alertas, perfil = ficha["caso"], ficha["alertas"], ficha["perfil"]
    nombres = [f"{reglas[r]['titulo'].lower()} ({r})" for r in caso["reglas"]]
    n, k = ficha["total_alertas"], len(caso["reglas"])
    cuando = (f"el {formato.momento(caso['desde'])}" if caso["desde"] == caso["hasta"] else
              f"entre el {formato.momento(caso['desde'])} y el {formato.momento(caso['hasta'])}")
    parrafos = [
        f"La cuenta {caso['cuenta']}, del banco {caso['banco']} y del titular {caso['titular']}, tiene "
        f"{n} {'alerta' if n == 1 else 'alertas'} de {k} {'regla' if k == 1 else 'reglas'} {cuando}, con "
        f"{formato.dinero(caso['importe'])} implicados en {_veces(len(ficha['transferencias']), 'transferencia')}. "
        f"{'La regla' if k == 1 else 'Las reglas'}: {formato.lista(nombres)}."]
    if caso["nivel"]:
        mejor = next(r for r in sorted(caso["reglas"], key=lambda r: reglas[r]["de_cada"] or 1e9)
                     if reglas[r]["estado"] == "aprobada")
        r = reglas[mejor]
        parrafos.append(
            f"Su prioridad es {caso['nivel']}: su mejor regla aprobada es {mejor} ({r['titulo'].lower()}), que en el "
            f"examen de HI-Large acertó 1 de cada {formato.numero(r['de_cada'], 1)} transferencias que marcó "
            f"({formato.numero(r['aciertos_examen'])} de {formato.numero(r['marcadas_examen'])}). Es lo fiable que "
            "es la regla, no la probabilidad de que este caso sea blanqueo.")
    else:
        parrafos.append("Solo tiene reglas en observación, así que no tiene prioridad: se enseña aparte, con su motivo.")
    if perfil:
        dias = perfil["dias_de_historia"]
        antes = f"En {'el día anterior' if dias == 1 else f'los {dias} días anteriores'} a su primera alerta"
        if not dias:
            parrafos.append("No hay días de historia antes de su primera alerta para saber cómo operaba.")
        else:
            recibio = (f"recibió {_veces(perfil['recibos'], 'transferencia')} de "
                       f"{_veces(perfil['ordenantes_distintos'], 'cuenta')}" if perfil["recibos"] else "no recibió ninguna")
            if perfil["envios"]:
                parrafos.append(
                    f"{antes}, envió {_veces(perfil['envios'], 'transferencia')} a "
                    f"{_veces(perfil['destinos_distintos'], 'cuenta distinta', 'cuentas distintas')}, de "
                    f"{formato.dinero(perfil['importe_medio_envio'])} de media, y {recibio}. Pagaba con "
                    f"{formato.lista(formato.forma_de_pago(f) for f in perfil['formas_de_pago'])}, en "
                    f"{formato.lista(formato.moneda(m) for m in perfil['monedas'])}.")
            else:
                parrafos.append(f"{antes} no envió ninguna transferencia y {recibio}.")
        en_alertas = sorted({c for a in alertas for c in a["cuentas"]} - {caso["cuenta"]})
        habituales = [c for c in en_alertas if c in perfil["habituales"]]
        if habituales:
            parrafos.append(f"De las cuentas que salen en sus alertas, {len(habituales)} ya "
                            f"{'estaba' if len(habituales) == 1 else 'estaban'} entre sus habituales de esa semana: "
                            f"{formato.lista(habituales)}.")
        elif perfil["habituales"]:
            parrafos.append("Ninguna de las cuentas que salen en sus alertas estaba entre sus habituales de esa semana.")
    return parrafos


def lo_ocurrido(ficha):
    alertas = ficha["alertas"]
    parrafos = [f"{formato.momento(a['momento'])}, {a['regla']}: {que_ha_pasado(a, ficha['transferencias'])}"
                for a in alertas[:MAX_FRASES]]
    resto = Counter(a["regla"] for a in alertas[MAX_FRASES:])
    falta = ficha["total_alertas"] - len(alertas)
    if resto or falta:
        cuantas = sum(resto.values()) + falta
        partes = [f"{n} de {r}" for r, n in resto.most_common()]
        if falta:
            partes.append(f"{falta} que no se cargan en la ficha")
        parrafos.append(f"Y {cuantas} alertas más: {formato.lista(partes)}.")
    return parrafos


def en_pocas_palabras(ficha, orden):
    """El caso de un vistazo, para quien no conoce los patrones: una frase con lo principal y otra por patrón,
    con cuántas veces pasó y qué hizo el dinero, sin palabras técnicas. Devuelve las frases y la regla de cada una."""
    caso, por_regla = ficha["caso"], ficha["alertas_por_regla"]
    dias = ficha["dias_con_alertas"]
    cuando = (f"el {formato.dia_corto(caso['desde'])}" if dias == 1 else
              f"entre el {formato.dia_corto(caso['desde'])} y el {formato.dia_corto(caso['hasta'])}")
    frases = [(f"{_veces(ficha['total_alertas'], 'alerta')} en {_veces(dias, 'día')} ({cuando}), con "
               f"{formato.dinero(caso['importe'])} implicados en {_veces(len(ficha['transferencias']), 'transferencia')}.", None)]
    for r in orden:
        n = por_regla.get(r, 0)
        if n:
            veces = "Una vez" if n == 1 else f"{formato.numero(n)} veces"
            frases.append((f"{veces}: {FICHAS['reglas'][r.split(' ')[0]]['en_pocas_palabras']}.", r))
    return frases


def lo_que_dicen_los_datos(ficha):
    """Las preguntas que se hace una analista y que los propios datos ya contestan, comparando lo que pasa ahora con
    lo que hacía la cuenta antes de su primera alerta. Solo describe: cada respuesta lleva una marca corta y si es
    algo que cambia respecto a antes (atencion), que no es lo mismo que sospechoso."""
    caso, perfil, alertas, transferencias = ficha["caso"], ficha["perfil"], ficha["alertas"], ficha["transferencias"]
    cuenta = caso["cuenta"]

    def respuesta(pregunta, texto, marca, atencion):
        return {"pregunta": pregunta, "respuesta": texto, "marca": marca, "atencion": atencion}

    if not perfil or not perfil["dias_de_historia"]:
        return [respuesta("¿Cómo operaba antes?", "No hay días anteriores a su primera alerta para compararlo.",
                          "Sin historia", None)]
    datos = []
    otras = sorted({c for a in alertas for c in a["cuentas"]} - {cuenta})
    conocidas = [c for c in otras if c in perfil["habituales"]]
    if conocidas:
        datos.append(respuesta("¿Ya operaba con estas cuentas?",
                               f"Con algunas, sí: {len(conocidas)} de las {len(otras)} cuentas de sus alertas ya "
                               f"{'estaba' if len(conocidas) == 1 else 'estaban'} entre aquellas a las que más enviaba.",
                               "Cuentas conocidas", False))
    else:
        datos.append(respuesta("¿Ya operaba con estas cuentas?",
                               "No: ninguna de las cuentas de sus alertas estaba entre aquellas a las que más enviaba.",
                               "Cuentas nuevas", True))
    envios = [t for t in transferencias if t["origen"] == cuenta]
    antes = perfil["importe_medio_envio"]
    if envios:
        ahora = math.fsum(t["importe_usd"] for t in envios) / len(envios)
        if antes:
            distinto = ahora > 2 * antes or ahora < antes / 2
            datos.append(respuesta("¿Envía importes como los de antes?",
                                   f"Antes enviaba {formato.dinero(antes)} de media; en sus alertas, {formato.dinero(ahora)}.",
                                   "Importes distintos" if distinto else "Importes parecidos", distinto))
        else:
            datos.append(respuesta("¿Envía importes como los de antes?",
                                   f"Antes no enviaba dinero; en sus alertas envía {formato.dinero(ahora)} de media.",
                                   "Antes no enviaba", True))
        monedas = {formato.moneda(t["moneda_pago"]) for t in envios if t["moneda_pago"] not in perfil["monedas"]}
        formas = {formato.forma_de_pago(t["formato_pago"]) for t in envios if t["formato_pago"] not in perfil["formas_de_pago"]}
        nuevas = sorted(monedas | formas)
        if nuevas:
            datos.append(respuesta("¿Paga como antes?", f"No del todo: ahora también usa {formato.lista(nuevas)}.",
                                   "Forma de pago nueva", True))
        else:
            datos.append(respuesta("¿Paga como antes?", "Sí: con las mismas formas de pago y en las mismas monedas.",
                                   "Igual que antes", False))
    else:
        datos.append(respuesta("¿Envía importes como los de antes?", "En sus alertas no envía dinero: solo lo recibe.",
                               "Solo recibe", None))
    dias = ficha["dias_con_alertas"]
    if dias > 1:
        datos.append(respuesta("¿Se repite?", f"Sí: {_veces(ficha['total_alertas'], 'alerta')} en {dias} días distintos.",
                               "Se repite", True))
    else:
        datos.append(respuesta("¿Se repite?", "Por ahora no: todas sus alertas son del mismo día.", "Un solo día", False))
    return datos


def con_letras(ficha, cuantas=MAX_FRASES):
    """Lo ocurrido con los nombres cortos del caso: la suya es "la cuenta" y las demás, A, B, C... Devuelve las frases
    y la leyenda de las letras que salen en ellas."""
    n = ficha["nombres"]
    frases, vistas = [], set()
    for a in ficha["alertas"][:cuantas]:
        texto = que_ha_pasado(a, ficha["transferencias"])

        def nombre(m, texto=texto):
            c = m.group(0)
            if n.get(c, c) != "la cuenta":
                vistas.add(c)
                return n.get(c, c)
            return "La cuenta" if m.start() == 0 or texto[max(0, m.start() - 2):m.start()] == ". " else "la cuenta"

        frases.append({"momento": a["momento"], "regla": a["regla"], "texto": re.sub(C, nombre, texto)})
    leyenda = sorted(({"letra": n[c], "cuenta": c} for c in vistas if c in n), key=lambda x: (len(x["letra"]), x["letra"]))
    return frases, leyenda


def lectura_conjunta(ficha):
    alertas = ficha["alertas"]
    codigos = defaultdict(list)
    for a in alertas:
        codigos[a["regla"].split(" ")[0]].append(a["momento"])

    def hay(*cs):
        return any(c in codigos for c in cs)

    def antes(primeras, despues):
        return any(min(codigos[p]) < max(codigos[d]) for p in primeras if p in codigos for d in despues if d in codigos)

    textos = {c["id"]: c["texto"] for c in FICHAS["combinaciones"]}
    parrafos = []
    if hay("R03") and hay("R13") and antes(["R03"], ["R13"]):
        parrafos.append(textos["R03-R13"])
    if hay("R04", "R11") and hay("R13") and antes(["R04", "R11"], ["R13"]):
        parrafos.append(textos["PASO-R13"])
    if hay("R06", "R14") and hay("R07", "R08"):
        parrafos.append(textos["REUNE-DISPERSA"])
    if hay("R14") and hay("R04"):
        parrafos.append(textos["R14-R04"])
    if hay("R09") and hay("R10"):
        parrafos.append(textos["R09-R10"])
    if hay("R01", "R02") and len(codigos) > 1:
        parrafos.append(textos["VUELVE"])
    if len(codigos) > 1 and len(alertas) > 1:
        desde, hasta = (datetime.fromisoformat(min(a["momento"] for a in alertas)),
                        datetime.fromisoformat(max(a["momento"] for a in alertas)))
        if (hasta - desde).total_seconds() < 24 * 3600:
            parrafos.append(f"Las {len(alertas)} alertas ocurrieron en menos de 24 h.")
    return parrafos


def informe(ficha, reglas):
    """El informe completo, con la comprobación de cada dato."""
    caso = ficha["caso"]
    orden = sorted(caso["reglas"], key=lambda r: (reglas[r]["estado"] != "aprobada", reglas[r]["de_cada"] or 1e9))
    por_regla = []
    for r in orden:
        f = FICHAS["reglas"][r.split(" ")[0]]
        observacion = f" En observación: {reglas[r]['motivo']}" if reglas[r]["estado"] == "en observación" else ""
        pendiente = PENDIENTE if f["indicador_pendiente"] else ""
        f = {**f, "indicador": f["indicador"][0].lower() + f["indicador"][1:].rstrip(".")}
        por_regla.append((r, reglas[r]["titulo"], f, observacion, pendiente))
    sencillas, leyenda = con_letras(ficha)
    pocas = en_pocas_palabras(ficha, orden)
    datos = lo_que_dicen_los_datos(ficha)
    secciones = [
        {"id": "pocas", "titulo": "En pocas palabras", "comprobada": True, "parrafos": [f for f, _ in pocas],
         "reglas": [r for _, r in pocas],
         "fijos": [FICHAS["reglas"][r.split(" ")[0]]["en_pocas_palabras"] if r else None for _, r in pocas]},
        {"id": "datos", "titulo": "Lo que dicen los datos", "comprobada": True, "parrafos": [d["respuesta"] for d in datos],
         "preguntas": datos},
        {"id": "sencillo", "titulo": "Qué ha pasado, día a día", "comprobada": True,
         "parrafos": [f["texto"] for f in sencillas], "momentos": [f["momento"] for f in sencillas],
         "reglas": [f["regla"] for f in sencillas]},
        {"id": "resumen", "titulo": "Resumen del caso", "comprobada": True, "parrafos": resumen(ficha, reglas)},
        {"id": "ocurrido", "titulo": "Qué ha pasado", "comprobada": True, "parrafos": lo_ocurrido(ficha)},
    ]
    conjunta = lectura_conjunta(ficha)
    if conjunta:
        secciones.append({"id": "encajan", "titulo": "Cómo encajan", "comprobada": True, "nota": FICHAS["lectura_conjunta"],
                          "parrafos": conjunta})
    secciones += [
        {"id": "atencion", "titulo": "Por qué llama la atención", "comprobada": False, "parrafos": [
            f"{t} ({r}, {f['id']}). {f['que_busca']} {f['por_que']} Indicador: {f['indicador']}{p}.{o}"
            for r, t, f, o, p in por_regla]},
        {"id": "legitimas", "titulo": "Explicaciones legítimas habituales", "comprobada": False, "parrafos": [
            f"{r}: {f['legitimas']}" for r, t, f, o, p in por_regla]},
        {"id": "comprobar", "titulo": "Qué conviene comprobar y qué se podría pedir", "comprobada": False, "parrafos": [
            f"{r}: {f['comprobar']} Se podría pedir: {f['pedir'][0].lower()}{f['pedir'][1:]}"
            for r, t, f, o, p in por_regla]},
        {"id": "norma", "titulo": "Lo que dice la norma", "comprobada": False, "parrafos": [
            f"{ley['titulo']} ({ley['id']}, {ley['fuente']}): {ley['texto']}"
            for ley in FICHAS["legales"] if ley["id"] in ("FL-1", "FL-2", "FL-4", "FL-7")]},
    ]
    h = comprobador.hechos(ficha, reglas, MAX_FRASES)
    total, sin_respaldo = 0, []
    for s in secciones:
        s["datos"] = []
        for i, p in enumerate(s["parrafos"]):
            fijo = (s.get("fijos") or [None] * len(s["parrafos"]))[i]
            texto = p.replace(fijo, " " * len(fijo)) if fijo else p
            datos = comprobador.comprobar(texto, h) if s["comprobada"] else []
            s["datos"].append(datos)
            total += len(datos)
            sin_respaldo += [{**d, "seccion": s["titulo"], "parrafo": i} for d in datos if not d["respaldo"]]
    perfil = ficha["perfil"]
    cuentas = {c for t in ficha["transferencias"] for c in (t["origen"], t["destino"])}
    cifras = {"alertas": ficha["total_alertas"], "reglas": len(caso["reglas"]), "transferencias": len(ficha["transferencias"]),
              "cuentas": len(cuentas), "importe": caso["importe"], "desde": caso["desde"], "hasta": caso["hasta"]}
    tarjetas = [{"nombre": r, "codigo": r.split(" ")[0], "titulo": t, "estado": reglas[r]["estado"],
                 "motivo": reglas[r]["motivo"], "de_cada": reglas[r]["de_cada"] if reglas[r]["estado"] == "aprobada" else None,
                 "pendiente": bool(p), **{k: f[k] for k in ("id", "que_busca", "por_que", "legitimas", "comprobar", "pedir",
                                                              "indicador", "en_sencillo", "al_cliente")}}
                for r, t, f, o, p in por_regla]
    por_id = {x["id"]: x for x in secciones}
    pedir = []
    for t in tarjetas:
        if t["pedir"] not in pedir:
            pedir.append(t["pedir"])
    borrador = {
        "hechos": "\n".join([por_id["resumen"]["parrafos"][0]] + por_id["ocurrido"]["parrafos"][:10]),
        "coherencia": "\n".join(p for p in por_id["resumen"]["parrafos"][2:]) if perfil else "",
        "informacion": "\n".join(f"- {x}" for x in pedir),
        "conclusion": "",
    }
    return {"aviso_arriba": FICHAS["aviso_arriba"], "aviso_final": FICHAS["aviso_final"], "secciones": secciones,
            "cifras": cifras, "tarjetas": tarjetas, "borrador": borrador, "sencillas": sencillas, "leyenda": leyenda,
            "datos_comprobados": total, "sin_respaldo": sin_respaldo, "se_enseña": not sin_respaldo,
            "pie": (f"{formato.numero(total)} datos comprobados en los hechos del caso; ninguno sin respaldo."
                    if not sin_respaldo else
                    f"No se enseña: {len(sin_respaldo)} de {formato.numero(total)} datos no están en los hechos del caso.")}
