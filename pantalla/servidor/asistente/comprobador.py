"""El comprobador: ningún dato del informe sin respaldo en los hechos del caso (RNF2).

Lee el texto ya escrito, saca cada cuenta, importe, fecha, plazo, porcentaje y número, los normaliza
("12.345 $" pasa a 12345) y busca cada uno en los hechos del caso:
- las transferencias de sus alertas: cuentas, importes redondeados al dólar, fechas y horas;
- las frases de sus alertas, que escriben las reglas congeladas a partir de esas transferencias;
- las cifras del caso que se calculan aquí mismo, por separado de las plantillas (cuántas alertas, reglas
  y transferencias, el importe total, las fechas de la primera y la última alerta);
- el perfil de la cuenta, los parámetros de las reglas y su resultado en el examen de HI-Large.

Comprueba que cada dato existe en el caso, no que esté bien atribuido: una cifra real puesta en la
cuenta equivocada no la ve. Por eso el informe recuerda que la conclusión la saca una persona.
"""

import math
import re
from collections import defaultdict

CUENTA = r"\b\d+/[0-9A-F]{9}\b"
NUMERO = r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?"
PATRONES = [
    ("titular", re.compile(r"(?<=titular )[0-9A-Za-z]+")),
    ("banco", re.compile(r"(?<=banco )\d+")),
    ("cuenta", re.compile(CUENTA)),
    ("momento", re.compile(r"\b(\d{2})/(\d{2}) a las (\d{2}):(\d{2})\b")),
    ("dia", re.compile(r"\b(\d{2})/(\d{2})\b")),
    ("importe", re.compile(rf"(?<![\w.,])({NUMERO}) \$")),
    ("plazo", re.compile(rf"(?<![\w.,])({NUMERO}) h\b")),
    ("porcentaje", re.compile(rf"(?<![\w.,])({NUMERO}) %")),
    ("de_cada", re.compile(rf"1 de cada ({NUMERO})\b")),
    ("numero", re.compile(rf"(?<![\w/.,-])({NUMERO})(?![\w/])")),
]
# En el expediente, que es texto libre, los números sueltos no se comprueban
EN_TEXTO_LIBRE = {"cuenta", "momento", "dia", "importe", "plazo", "porcentaje"}


def valor(texto):
    """"12.345,6" → 12345.6"""
    return float(texto.replace(".", "").replace(",", "."))


def redondeos(x):
    """Las dos formas de redondear al entero que pueden haber usado las frases y las plantillas."""
    return {math.floor(x + 0.5), round(x)}


def hechos(ficha, reglas, en_frases=25):
    """Todo lo que el informe puede decir de este caso, por tipo de dato, con las transferencias que lo
    respaldan cuando las hay. en_frases: cuántas alertas cuenta una a una el informe; las demás las resume."""
    h = {t: defaultdict(set) for t in ("titular", "banco", "cuenta", "momento", "dia", "importe", "plazo", "porcentaje",
                                       "de_cada", "numero")}
    transferencias, alertas, caso, perfil = ficha["transferencias"], ficha["alertas"], ficha["caso"], ficha["perfil"]

    def numero(tipo, x, de=()):
        for v in ({round(x, 1)} if tipo in ("plazo", "porcentaje", "de_cada") else redondeos(x)):
            h[tipo][v].update(de)

    for t in transferencias:
        h["cuenta"][t["origen"]].add(t["id"])
        h["cuenta"][t["destino"]].add(t["id"])
        for c in (t["origen"], t["destino"]):
            h["banco"][c.split("/")[0]].add(t["id"])
        numero("importe", t["importe_usd"], [t["id"]])
        h["momento"][t["fecha_hora"][:16]].add(t["id"])
        h["dia"][t["fecha_hora"][:10]].add(t["id"])
    for a in alertas:
        de = [t["id"] for t in a["transferencias"]]
        for c in a["cuentas"]:
            h["cuenta"][c].update(de)
        h["momento"][a["momento"][:16]].update(de)
        h["dia"][a["momento"][:10]].update(de)
        texto = a["frase"]
        for c in re.findall(CUENTA, texto):
            h["cuenta"][c].update(de)
        texto = re.sub(CUENTA, " ", texto)
        for x in re.findall(rf"({NUMERO}) \$", texto):
            numero("importe", valor(x), de)
        for x in re.findall(rf"({NUMERO}) h\b", texto):
            numero("plazo", valor(x), de)
        for x in re.findall(rf"({NUMERO}) %", texto):
            numero("porcentaje", valor(x), de)
        for x in re.findall(rf"(?<![\w.,])({NUMERO})(?![\w])", re.sub(rf"({NUMERO}) [$%h]", " ", texto)):
            numero("numero", valor(x), de)
        importe_alerta = math.fsum(t["importe_usd"] for t in transferencias if a["id"] in t["alertas"])
        numero("importe", importe_alerta, de)
    # Las cifras del caso, calculadas aquí
    if caso.get("titular"):
        h["titular"][caso["titular"]]
    h["banco"][caso["cuenta"].split("/")[0]]
    numero("importe", caso["importe"])
    for n in (ficha["total_alertas"], len(alertas), len(caso["reglas"]), len(transferencias),
              len({c for t in transferencias for c in (t["origen"], t["destino"])})):
        numero("numero", n)
    for cuando in (caso["desde"], caso["hasta"]):
        h["momento"][cuando[:16]]
        h["dia"][cuando[:10]]
    numero("numero", ficha.get("dias_con_alertas", len({a["dia"] for a in alertas})))
    for n in ficha.get("alertas_por_regla", {}).values():
        numero("numero", n)
    otras = {c for a in alertas for c in a["cuentas"]} - {caso["cuenta"]}
    numero("numero", len(otras))
    envios = [t["importe_usd"] for t in transferencias if t["origen"] == caso["cuenta"]]
    if envios:
        numero("importe", math.fsum(envios) / len(envios))
        numero("numero", len(envios))
    por_regla = defaultdict(int)
    for a in alertas:
        por_regla[a["regla"]] += 1
    for n in por_regla.values():
        numero("numero", n)
    numero("numero", ficha["total_alertas"] - len(alertas))
    resto = defaultdict(int)
    for a in alertas[en_frases:]:
        resto[a["regla"]] += 1
    for n in resto.values():
        numero("numero", n)
    numero("numero", ficha["total_alertas"] - min(en_frases, len(alertas)))
    for r in reglas.values():
        if r["de_cada"]:
            numero("de_cada", r["de_cada"])
        for clave in ("marcadas_examen", "aciertos_examen"):
            if r[clave] is not None:
                numero("numero", r[clave])
        numero("numero", r["version"])
    if perfil:
        for clave in ("dias_de_historia", "envios", "destinos_distintos", "recibos", "ordenantes_distintos"):
            numero("numero", perfil[clave])
        if perfil["importe_medio_envio"] is not None:
            numero("importe", perfil["importe_medio_envio"])
        for c in perfil["habituales"]:
            h["cuenta"][c]
        habituales = set(perfil["habituales"])
        en_alertas = {c for a in alertas for c in a["cuentas"]} - {caso["cuenta"]}
        numero("numero", len(habituales & en_alertas))
        numero("numero", len(perfil["habituales"]))
    # Los parámetros de las reglas que salen en las frases y en las plantillas
    for horas in (6, 24, 30, 72, 96):
        numero("plazo", horas)
        numero("numero", horas)
    for n in (3, 5, 8):
        numero("numero", n)
    return h


def _clave(tipo, m):
    if tipo in ("titular", "banco", "cuenta"):
        return m.group(0)
    if tipo == "momento":
        return f"2022-{m.group(2)}-{m.group(1)} {m.group(3)}:{m.group(4)}"
    if tipo == "dia":
        return f"2022-{m.group(2)}-{m.group(1)}"
    x = valor(m.group(1))
    return round(x, 1) if tipo in ("plazo", "porcentaje", "de_cada") else x


def comprobar(texto, h, tipos=None):
    """Los datos del texto, cada uno con su tipo, su posición, si tiene respaldo y qué transferencias lo
    respaldan."""
    datos, tapado = [], list(texto)
    for tipo, patron in PATRONES:
        if tipos is not None and tipo not in tipos:
            continue
        for m in patron.finditer("".join(tapado)):
            clave = _clave(tipo, m)
            # Un dato sin año se busca en los días de los datos, que son de 2022
            respaldo = h[tipo].get(clave)
            if respaldo is None and tipo in ("importe", "numero") and float(clave).is_integer():
                respaldo = h[tipo].get(int(clave))
            datos.append({"dato": m.group(0), "tipo": tipo, "inicio": m.start(), "fin": m.end(),
                          "respaldo": respaldo is not None, "transferencias": sorted(respaldo or [])[:20]})
            for i in range(m.start(), m.end()):
                tapado[i] = " "
    return sorted(datos, key=lambda d: d["inicio"])


def resumen(comprobados):
    sin = [d for d in comprobados if not d["respaldo"]]
    return {"datos": len(comprobados), "sin_respaldo": sin}
