"""Lo que sale de un caso, como borradores para revisar, copiar y enviar por los cauces del banco: la petición de
información al gestor de la cuenta, la petición al cliente (sin decirle que se le examina), el borrador de la
comunicación por indicio al SEPBLAC con los apartados del artículo 18.2 de la Ley 10/2010 y el expediente completo.
La pantalla no envía nada.

Todo sale de los hechos del caso y de lo que han escrito las personas; no se inventa ningún dato."""

from pantalla.servidor import formato
from pantalla.servidor.asistente.plantillas import FICHAS, _veces, en_pocas_palabras, que_ha_pasado

MAX_CUENTAS = 15
MAX_OPERACIONES = 40
MAX_PREGUNTAS = 8
MAX_DEL_CLIENTE = 10
POR_COMPLETAR = "[Por completar]"
OPCIONES = {"archivar": "archivar sin indicios", "seguimiento": "seguimiento reforzado",
            "comunicar": "comunicar al SEPBLAC"}


def _sin_repetir(lista):
    vistos = []
    for x in lista:
        if x not in vistos:
            vistos.append(x)
    return vistos


def _otras_cuentas(ficha):
    """Las cuentas de las alertas, sin la del caso, en el orden en que aparecen."""
    cuenta = ficha["caso"]["cuenta"]
    return _sin_repetir([c for a in ficha["alertas"] for c in a["cuentas"] if c != cuenta])


def _fichas_de_reglas(ficha):
    return [FICHAS["reglas"][r.split(" ")[0]] for r in ficha["caso"]["reglas"]]


def _alertas_en_orden(ficha):
    return sorted(ficha["alertas"], key=lambda a: (a["momento"], a["id"]))


def _por_alerta(ficha):
    """Lo que pasó en cada alerta, contado con su plantilla y sus hechos, y la pregunta que deja (la de su regla)."""
    return [(a, que_ha_pasado(a, ficha["transferencias"]), FICHAS["reglas"][a["regla"].split(" ")[0]]["pregunta"])
            for a in _alertas_en_orden(ficha)]


def _sin_la_del_caso(texto, cuenta):
    """En la carta ya se dice cuál es la cuenta: dentro de cada movimiento se llama "la cuenta"."""
    partes = texto.split(cuenta)
    salida = partes[0]
    for p in partes[1:]:
        salida += ("La cuenta" if not salida.strip() or salida.rstrip().endswith(".") else "la cuenta") + p
    return salida


def _con_fecha(alerta, texto):
    """Cada movimiento empieza por su fecha; si la frase no la trae, la de la alerta."""
    if texto.startswith("El "):
        return texto
    return f"El {formato.momento(alerta['momento'])}, {texto[0].lower()}{texto[1:]}"


def al_gestor(ficha):
    """Al gestor se le pregunta por cada movimiento, con sus cuentas y sus importes: es dentro del banco."""
    caso = ficha["caso"]
    titular = f" (titular {caso['titular']})" if caso.get("titular") else ""
    alertas = _por_alerta(ficha)
    lineas = [f"- {_con_fecha(a, _sin_la_del_caso(texto, caso['cuenta']))} {pregunta}"
              for a, texto, pregunta in alertas[:MAX_PREGUNTAS]]
    if len(alertas) > MAX_PREGUNTAS or ficha["total_alertas"] > len(alertas):
        resto = ficha["total_alertas"] - min(MAX_PREGUNTAS, len(alertas))
        lineas.append(f"- Y {_veces(resto, 'movimiento')} más hasta el {formato.dia_corto(caso['hasta'])}, "
                      "que te paso si hace falta.")
    texto = "\n".join([
        "Hola:", "",
        f"Estoy revisando la actividad reciente de la cuenta {caso['cuenta']}{titular}. ¿Me puedes contar lo que sepas?", "",
        "Lo primero: a qué se dedica el cliente y si estos movimientos encajan con su actividad habitual.", "",
        "Y de cada uno de estos movimientos:", *lineas, "",
        "Te agradecería la respuesta en 48 horas. Por favor, no comentes esta consulta con el cliente.", "",
        "Gracias."])
    return {"para": "gestor", "titulo": "el gestor de la cuenta",
            "explicacion": "Dentro del banco. Conoce al cliente: a qué se dedica y con quién trabaja.",
            "asunto": f"Consulta sobre la cuenta {caso['cuenta']}", "texto": texto,
            "aviso": "Dentro del banco se puede preguntar. Lo que no se puede es avisar al cliente ni a terceros "
                     "(Ley 10/2010, artículo 24)."}


def _operaciones_del_cliente(ficha):
    """Las transferencias de las alertas que hizo o recibió la cuenta del caso, contadas como las ve el cliente: fecha e
    importe, sin las otras cuentas ni nada de las alertas. Van las de más importe, en orden de fecha."""
    cuenta = ficha["caso"]["cuenta"]
    ids = {x["id"] for a in ficha["alertas"] for x in a["transferencias"]}
    suyas = [t for t in ficha["transferencias"] if t["id"] in ids and cuenta in (t["origen"], t["destino"])]
    elegidas = sorted(sorted(suyas, key=lambda t: -t["importe_usd"])[:MAX_DEL_CLIENTE], key=lambda t: t["fecha_hora"])
    lineas = []
    for t in elegidas:
        moneda = "" if t["moneda_pago"] == "US Dollar" else f", en {formato.moneda(t['moneda_pago'])},"
        lineas.append(f"La transferencia {'enviada' if t['origen'] == cuenta else 'recibida'} el "
                      f"{formato.dia_corto(t['fecha_hora'])}{moneda} por {'el equivalente a ' if moneda else ''}"
                      f"{formato.dinero(t['importe_usd'])}.")
    return lineas, len(suyas) - len(elegidas)


def al_cliente(ficha):
    """Al cliente se le piden los justificantes de sus propias operaciones, como en cualquier revisión: sin decirle
    que se le examina ni nombrar a las otras cuentas (artículo 24)."""
    m, docs = FICHAS["mensaje_al_cliente"], FICHAS["documentos_al_cliente"]
    operaciones, resto = _operaciones_del_cliente(ficha)
    claves = {k for f in _fichas_de_reglas(ficha) for k in f["al_cliente"]}
    lista = []
    if operaciones:
        lista.append("- Los justificantes de estas operaciones de su cuenta:")
        lista += [f"  - {x}" for x in operaciones]
        if resto:
            lista.append(f"  - Y las demás de esos mismos días ({resto} más).")
    lista += [f"- {texto}" for clave, texto in docs.items() if clave in claves]
    texto = "\n".join([m["entrada"], "", *lista, "", m["salida"]])
    return {"para": "cliente", "titulo": "el cliente",
            "explicacion": "Se le piden documentos y datos al día, como en cualquier revisión, sin decirle que se le examina.",
            "asunto": m["asunto"], "texto": texto, "aviso": m["aviso"]}


def _papeles(ficha):
    """Quién interviene y cómo, contado con las transferencias del caso."""
    cuenta = ficha["caso"]["cuenta"]
    envia, recibe = {}, {}
    for t in ficha["transferencias"]:
        if t["origen"] == cuenta:
            envia.setdefault(t["destino"], []).append(t["importe_usd"])
        if t["destino"] == cuenta:
            recibe.setdefault(t["origen"], []).append(t["importe_usd"])
    lineas = []
    for c in _sin_repetir(list(envia) + list(recibe) + _otras_cuentas(ficha)):
        if c == cuenta:
            continue
        partes = []
        if c in recibe:
            partes.append(f"le envía {_veces(len(recibe[c]), 'transferencia')} por {formato.dinero(sum(recibe[c]))}")
        if c in envia:
            partes.append(f"recibe de ella {_veces(len(envia[c]), 'transferencia')} por {formato.dinero(sum(envia[c]))}")
        if not partes:
            partes.append("aparece en las alertas, en transferencias entre otras cuentas")
        lineas.append(f"  - {c} (banco {c.split('/')[0]}): {formato.lista(partes)}.")
    sale = [t["importe_usd"] for t in ficha["transferencias"] if t["origen"] == cuenta]
    entra = [t["importe_usd"] for t in ficha["transferencias"] if t["destino"] == cuenta]
    caso = ficha["caso"]
    cabeza = [f"- Cuenta del caso: {cuenta}, del banco {caso['banco']}"
              + (f", titular {caso['titular']} (código del titular en los datos)" if caso.get("titular") else "")
              + f". Envía {_veces(len(sale), 'transferencia')} por {formato.dinero(sum(sale))} y recibe "
              f"{_veces(len(entra), 'transferencia')} por {formato.dinero(sum(entra))}."]
    if lineas:
        cabeza.append(f"- Otras cuentas que intervienen ({len(lineas)}):")
        cabeza += lineas[:MAX_CUENTAS]
        if len(lineas) > MAX_CUENTAS:
            cabeza.append(f"  - Y {len(lineas) - MAX_CUENTAS} más, en el expediente.")
    return cabeza


def _operaciones(ficha):
    caso, ts = ficha["caso"], sorted(ficha["transferencias"], key=lambda t: t["fecha_hora"])
    lineas = [f"{_veces(len(ts), 'transferencia')} entre el {formato.momento(ts[0]['fecha_hora'])} y el "
              f"{formato.momento(ts[-1]['fecha_hora'])}, por {formato.dinero(caso['importe'])} en total "
              "(importes en dólares, como en los datos):"] if ts else ["Ninguna transferencia cargada."]
    for t in ts[:MAX_OPERACIONES]:
        moneda = formato.moneda(t["moneda_pago"])
        if t["moneda_recibida"] != t["moneda_pago"]:
            moneda += f", recibida en {formato.moneda(t['moneda_recibida'])}"
        lineas.append(f"- {formato.momento(t['fecha_hora'])}: {t['origen']} a {t['destino']}, "
                      f"{formato.dinero(t['importe_usd'])}, pagada en {moneda}, por {formato.forma_de_pago(t['formato_pago'])}.")
    if len(ts) > MAX_OPERACIONES:
        lineas.append(f"- Y {len(ts) - MAX_OPERACIONES} más, en el expediente.")
    lineas.append("La finalidad y el lugar de cada operación no constan en los datos: se completan con lo que se sepa "
                  "del cliente.")
    return lineas


def _gestiones(trabajo):
    lineas = []
    if trabajo["vistas"]:
        lineas.append(f"- Revisadas {trabajo['vistas']} alertas del caso, con sus transferencias.")
    if trabajo["informe"]:
        lineas.append(f"- {formato.dia_corto(trabajo['informe'])}: informe del asistente, con los datos comprobados en "
                      "los hechos del caso.")
    for p in trabajo["peticiones"]:
        a = {"gestor": "al gestor de la cuenta", "cliente": "al cliente"}.get(p["para"], "")
        pedido = p["texto"].splitlines()[0] if p["texto"] else ""
        linea = f"- {formato.dia_corto(p['dia'])}: petición de información {a}: \"{pedido}\""
        linea += (f" Respuesta del {formato.dia_corto(p['dia_respuesta'])}: \"{p['respuesta']}\"" if p["dia_respuesta"]
                  else " Sin respuesta todavía.")
        lineas.append(linea)
    for p in trabajo["propuestas"]:
        linea = (f"- {formato.dia_corto(p['dia'])}: {p['nombre_analista']} propone "
                 f"{OPCIONES.get(p['opcion'], p['opcion'])}: \"{p['motivo']}\"")
        if p["estado"] == "aprobada":
            linea += f" Lo aprueba {p['nombre_responsable']} el {formato.dia_corto(p['dia_decision'])}."
        elif p["estado"] == "devuelta":
            linea += f" Lo devuelve {p['nombre_responsable']}: \"{p['comentario']}\""
        else:
            linea += " Pendiente de decidir."
        lineas.append(linea)
    return lineas or ["- Ninguna todavía."]


def _alerta_a_alerta(ficha, reglas):
    alertas = _por_alerta(ficha)
    lineas = [f"- {formato.momento(a['momento'])} ({reglas[a['regla']]['titulo'].lower()}): {texto}"
              for a, texto, _ in alertas[:MAX_OPERACIONES]]
    if ficha["total_alertas"] > len(lineas):
        lineas.append(f"- Y {_veces(ficha['total_alertas'] - len(lineas), 'alerta')} más, en el expediente.")
    return lineas


def _apartado(texto):
    return (texto or "").strip() or POR_COMPLETAR


def comunicacion(ficha, reglas, trabajo):
    """El borrador de la comunicación por indicio, con los apartados a) a f) del artículo 18.2 de la Ley 10/2010."""
    c, exp, perfil = FICHAS["comunicacion"], trabajo["expediente"], ficha["perfil"]
    caso = ficha["caso"]
    orden = sorted(caso["reglas"], key=lambda r: (reglas[r]["estado"] != "aprobada", reglas[r]["de_cada"] or 1e9))
    antes = []
    if perfil and perfil["dias_de_historia"]:
        medio = formato.dinero(perfil["importe_medio_envio"]) if perfil["importe_medio_envio"] is not None else "sin envíos"
        antes = [f"Lo que hacía en los {perfil['dias_de_historia']} días anteriores a su primera alerta: envió "
                 f"{perfil['envios']} transferencias ({medio} de media) a {perfil['destinos_distintos']} cuentas y recibió "
                 f"{perfil['recibos']} de {perfil['ordenantes_distintos']}."]
    if caso.get("nivel"):
        mejor = reglas[orden[0]]
        prioridad = (f"{caso['nivel']}. Su regla más fiable ({mejor['titulo'].lower()}) acertó 1 de cada "
                     f"{formato.numero(mejor['de_cada'], 1)} transferencias que marcó en un examen con otros datos")
    else:
        prioridad = "en observación. Solo tiene reglas en observación"
    a = c["apartados"]
    texto = [
        c["titulo"].upper(), c["aviso"], "",
        f"Caso {caso['id']} · cuenta {caso['cuenta']} · banco {caso['banco']}",
        f"Estado: {trabajo['situacion']}", "",
        a["a"], *_papeles(ficha), "",
        a["b"], _apartado(exp.get("coherencia")), *antes, "",
        a["c"], *_operaciones(ficha), "",
        a["d"], *_gestiones(trabajo), "",
        a["e"], "Lo que han visto las reglas:",
        *[f"- {f}" for f, r in en_pocas_palabras(ficha, orden) if r],
        "Alerta a alerta:", *_alerta_a_alerta(ficha, reglas),
        "Hechos analizados (apartado 1 del examen especial):", _apartado(exp.get("hechos")),
        "Conclusión del examen especial:", _apartado(exp.get("conclusion")), "",
        a["f"], f"- Prioridad del caso: {prioridad}.",
        "- Datos simulados (IBM AMLworld): no corresponden a personas reales.", "",
        c["cierre"],
    ]
    return {"titulo": c["titulo"], "aviso": c["aviso"], "texto": "\n".join(texto),
            "completo": not any(POR_COMPLETAR in x for x in texto)}


def expediente(ficha, trabajo, registro_del_caso):
    """El expediente completo del caso, para guardarlo (se conserva diez años, artículo 25)."""
    caso, exp = ficha["caso"], trabajo["expediente"]
    lineas = [f"EXPEDIENTE DEL CASO {caso['id']}", f"Cuenta {caso['cuenta']} · banco {caso['banco']}",
              f"Estado: {trabajo['situacion']}", ""]
    for clave, titulo in (("hechos", "1. Hechos analizados"), ("coherencia", "2. Coherencia con lo que se sabe del cliente"),
                          ("informacion", "3. Información o documentos que se pedirían"), ("conclusion", "4. Conclusión")):
        lineas += [titulo, _apartado(exp.get(clave)), ""]
    lineas += ["Gestiones y decisiones", *_gestiones(trabajo), "", "Registro del caso"]
    lineas += [f"- {f['momento'].replace('T', ' ')} · {f['nombre']}: {f['accion']} · huella {f['huella'][:12]}"
               for f in registro_del_caso] or ["- Vacío."]
    return {"titulo": f"Expediente del caso {caso['id']}", "texto": "\n".join(lineas)}
