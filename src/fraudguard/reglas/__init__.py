"""Las reglas de blanqueo.

Cada regla es una consulta en DuckDB sobre la vista transferencias (el periodo medido y su
historia) que devuelve alertas. Las reglas solo miran hacia atrás y no usan el id, la forma de
pago, la moneda concreta, el día ni la hora. Nunca ven las etiquetas: lo vigila import-linter.

Una alerta tiene la transferencia que la dispara, el momento, las cuentas implicadas, las
transferencias que la justifican y una frase con los hechos.
"""

from dataclasses import dataclass, field
from itertools import product
from typing import Callable

COLUMNAS = ["disparo", "momento", "cuentas", "justifican", "frase"]


@dataclass(frozen=True)
class Regla:
    codigo: str
    nombre: str
    patron: str
    indicador: str
    memoria: int                  # días de historia que necesita
    consulta: Callable            # parámetros -> SQL que devuelve las columnas de COLUMNAS
    variantes: list = field(default_factory=list)  # parámetros que se prueban en diseño
    fijar: Callable = None        # (con, parámetros) -> parámetros con los valores que salen de diseño
    base: str = None              # regla de la que toma los parámetros elegidos en diseño
    fuentes: tuple = ()           # reglas de cuyas alertas parte (R13)


def alertas(con, regla, parametros):
    """Las alertas de una regla que se disparan en el periodo medido (no en la historia)."""
    return con.execute(f"""
        SELECT a.* FROM ({regla.consulta(parametros)}) a
        JOIN transferencias t ON a.disparo = t.id
        WHERE t.medir
        ORDER BY a.momento, a.frase
    """).df()


def marcadas(tabla):
    """Las transferencias que marca una regla: las que disparan y las que justifican, una vez cada una."""
    if tabla.empty:
        return []
    return sorted(set(tabla["disparo"]) | {i for lista in tabla["justifican"] for i in lista})


# ---------- R00: referencia ingenua ----------

def _r00(p):
    return f"""
        SELECT id AS disparo, fecha_hora AS momento,
               [banco_origen || '/' || cuenta_origen, banco_destino || '/' || cuenta_destino] AS cuentas,
               [id] AS justifican,
               format('{{}} envió {{}} $ a {{}}, entre el 10 % de importes más altos',
                      banco_origen || '/' || cuenta_origen,
                      replace(format('{{:,.0f}}', importe_usd), ',', '.'),
                      banco_destino || '/' || cuenta_destino) AS frase
        FROM transferencias
        WHERE importe_usd >= {p['corte_usd']}
    """


def _fijar_r00(con, p):
    # El corte sale de los importes de diseño, sin mirar etiquetas
    corte = con.execute(f"SELECT quantile_disc(importe_usd, {p['percentil']}) FROM transferencias WHERE medir").fetchall()[0][0]
    return {**p, "corte_usd": round(float(corte), 2)}


# ---------- Piezas comunes ----------

# Las transferencias entre cuentas distintas, con la cuenta escrita como banco/cuenta
BASE = """
    SELECT id, fecha_hora, importe_usd, moneda_pago, moneda_recibida,
           banco_origen || '/' || cuenta_origen AS origen,
           banco_destino || '/' || cuenta_destino AS destino
    FROM transferencias
    WHERE NOT (banco_origen = banco_destino AND cuenta_origen = cuenta_destino)
"""


def dolares(columna):
    # Para las frases: el importe en dólares con punto de miles
    return f"replace(format('{{:,.0f}}', {columna}), ',', '.')"


def al_entrar(tabla, particion, h, desempate):
    """Las filas de tabla que cumplen por primera vez en h horas. Si varias cumplen en el mismo
    minuto, se queda la de más importe, para no depender del id."""
    return f"""
        SELECT * FROM (
            SELECT *, max(CASE WHEN cumple THEN fecha_hora END) OVER (PARTITION BY {particion} ORDER BY fecha_hora
                RANGE BETWEEN UNBOUNDED PRECEDING AND INTERVAL 1 MINUTE PRECEDING) AS anterior
            FROM {tabla})
        WHERE cumple AND (anterior IS NULL OR fecha_hora - anterior > INTERVAL {h} HOUR)
        QUALIFY row_number() OVER (PARTITION BY {particion}, fecha_hora ORDER BY importe_usd DESC, {desempate}) = 1
    """


def plazo(desde, hasta):
    # Para las frases: el tiempo entre dos momentos, en horas
    return f"replace(format('{{:.1f}} h', date_diff('minute', {desde}, {hasta}) / 60), '.', ',')"


# ---------- R01: ida y vuelta ----------

def _r01(p):
    # La vuelta de B a A se compara con lo último que A envió a B (lo de un mismo minuto va junto)
    return f"""
        WITH t AS ({BASE}),
        idas AS (SELECT origen, destino, fecha_hora, sum(importe_usd) AS importe, list(id) AS ids
                 FROM t GROUP BY origen, destino, fecha_hora)
        SELECT v.id AS disparo, v.fecha_hora AS momento, [v.destino, v.origen] AS cuentas,
               i.ids || [v.id] AS justifican,
               format('{{}} envió {{}} $ a {{}} y {{}} le devolvió {{}} $ {{}} después',
                      v.destino, {dolares('i.importe')}, v.origen, v.origen, {dolares('v.importe_usd')},
                      {plazo('i.fecha_hora', 'v.fecha_hora')}) AS frase
        FROM t v ASOF JOIN idas i
          ON i.origen = v.destino AND i.destino = v.origen AND v.fecha_hora >= i.fecha_hora
        WHERE v.fecha_hora - i.fecha_hora <= INTERVAL {p['horas']} HOUR
          AND v.importe_usd BETWEEN i.importe * {1 - p['tolerancia']} AND i.importe * {1 + p['tolerancia']}
    """


# ---------- R02: ciclo en orden ----------

def _r02(p):
    # Caminos que salen de una cuenta y van saltando, cada salto después del anterior, dentro del
    # plazo y con un importe parecido al del salto anterior (en el simulador, entre un 10 %
    # menos y un 10 % más). Se cierran al volver a la cuenta de salida.
    pasos = [f"""c1 AS (
        SELECT origen AS inicio, destino AS actual, fecha_hora AS desde, fecha_hora AS ultima,
               importe_usd AS primero, importe_usd AS importe, [id] AS ids, [origen, destino] AS cuentas
        FROM t)"""]
    for k in range(2, p["saltos"] + 1):
        pasos.append(f"""c{k}(inicio, actual, desde, ultima, primero, importe, ids, cuentas) AS (
        SELECT c.inicio, n.destino, c.desde, n.fecha_hora, c.primero, n.importe_usd,
               c.ids || [n.id], c.cuentas || [n.destino]
        FROM c{k - 1} c JOIN t n ON n.origen = c.actual
        WHERE c.actual <> c.inicio
          AND n.fecha_hora >= c.ultima AND n.fecha_hora <= c.desde + INTERVAL {p['horas']} HOUR
          AND n.importe_usd BETWEEN c.importe * {1 - p['tolerancia']} AND c.importe * {1 + p['tolerancia']}
          AND (n.destino = c.inicio OR NOT list_contains(c.cuentas, n.destino)))""")
    ciclos = " UNION ALL ".join(f"SELECT * FROM c{k} WHERE actual = inicio" for k in range(3, p["saltos"] + 1))
    return f"""
        WITH t AS ({BASE}), {", ".join(pasos)}
        SELECT ids[-1] AS disparo, ultima AS momento, list_sort(list_distinct(cuentas)) AS cuentas, ids AS justifican,
               format('Ciclo de {{}} saltos en {{}}: {{}}, de {{}} $ a {{}} $',
                      len(ids), {plazo('desde', 'ultima')}, array_to_string(cuentas, ' → '),
                      {dolares('primero')}, {dolares('importe')}) AS frase
        FROM ({ciclos})
    """


# ---------- R03: salto de moneda ----------

def _r03(p):
    # Un envío se compara con lo último que recibió esa cuenta. Solo importa si la moneda cambia, no cuál es.
    importe = (f"AND v.importe_usd BETWEEN e.importe * {1 - p['tolerancia']} AND e.importe * {1 + p['tolerancia']}"
               if p["tolerancia"] is not None else "")
    return f"""
        WITH t AS ({BASE}),
        entradas AS (SELECT destino AS cuenta, fecha_hora, sum(importe_usd) AS importe, list(id) AS ids,
                            list_sort(list(DISTINCT moneda_recibida)) AS monedas
                     FROM t GROUP BY destino, fecha_hora)
        SELECT v.id AS disparo, v.fecha_hora AS momento, [v.origen, v.destino] AS cuentas,
               e.ids || [v.id] AS justifican,
               format('{{}} recibió {{}} $ en {{}} y {{}} después envió {{}} $ en {{}} a {{}}',
                      v.origen, {dolares('e.importe')}, array_to_string(e.monedas, ', '),
                      {plazo('e.fecha_hora', 'v.fecha_hora')}, {dolares('v.importe_usd')}, v.moneda_pago,
                      v.destino) AS frase
        FROM t v ASOF JOIN entradas e ON e.cuenta = v.origen AND v.fecha_hora >= e.fecha_hora
        WHERE v.fecha_hora - e.fecha_hora <= INTERVAL {p['horas']} HOUR
          AND NOT list_contains(e.monedas, v.moneda_pago)
          {importe}
    """


# ---------- R04: paso rápido ----------

def _r04(p):
    # Un envío a una tercera cuenta que se lleva casi todo lo último que recibió la cuenta
    return f"""
        WITH t AS ({BASE}),
        entradas AS (SELECT destino AS cuenta, fecha_hora, sum(importe_usd) AS importe, list(id) AS ids,
                            list_sort(list(DISTINCT origen)) AS origenes
                     FROM t GROUP BY destino, fecha_hora)
        SELECT v.id AS disparo, v.fecha_hora AS momento,
               list_sort(list_distinct(e.origenes || [v.origen, v.destino])) AS cuentas,
               e.ids || [v.id] AS justifican,
               format('{{}} recibió {{}} $ de {{}} y {{}} después reenvió {{}} $ a {{}}',
                      v.origen, {dolares('e.importe')}, array_to_string(e.origenes, ', '),
                      {plazo('e.fecha_hora', 'v.fecha_hora')}, {dolares('v.importe_usd')}, v.destino) AS frase
        FROM t v ASOF JOIN entradas e ON e.cuenta = v.origen AND v.fecha_hora >= e.fecha_hora
        WHERE v.fecha_hora - e.fecha_hora <= INTERVAL {p['horas']} HOUR
          AND v.importe_usd BETWEEN e.importe * {p['reenvio']} AND e.importe * 1.05
          AND NOT list_contains(e.origenes, v.destino)
    """


# ---------- R05 a R08: abanicos ----------

def _abanico(p, lado, contexto=False):
    # Una cuenta recibe de (o envía a) muchas cuentas distintas en el plazo: al menos un mínimo y el
    # doble que en el plazo anterior. Avisa al entrar en el abanico, no mientras sigue dentro.
    cuenta, otra = ("destino", "origen") if lado == "entrada" else ("origen", "destino")
    verbo = "recibió de" if lado == "entrada" else "envió a"
    h = p["horas"]
    condiciones, extra = [], ""
    if contexto:
        # La mayoría son relaciones nuevas: la pareja no aparece antes del plazo
        condiciones.append(f"avg((j.primera >= a.momento - INTERVAL {h} HOUR)::INT) >= 0.5")
        extra = ", la mayoría por primera vez"
        if lado == "entrada":
            # y llegan en una moneda que no es la que más recibía la cuenta antes del plazo
            condiciones.append("(any_value(m.moneda) IS NULL OR avg((j.moneda_recibida <> m.moneda)::INT) >= 0.5)")
            extra += " y en una moneda que no es la habitual"
    return f"""
        WITH t AS ({BASE}),
        cuentas AS (
            SELECT id, fecha_hora, importe_usd, moneda_recibida, {cuenta} AS cuenta, {otra} AS otra,
                   min(fecha_hora) OVER (PARTITION BY {cuenta}, {otra}) AS primera,
                   count(DISTINCT {otra}) OVER (PARTITION BY {cuenta} ORDER BY fecha_hora
                       RANGE BETWEEN INTERVAL {h} HOUR PRECEDING AND CURRENT ROW) AS ahora,
                   count(DISTINCT {otra}) OVER (PARTITION BY {cuenta} ORDER BY fecha_hora
                       RANGE BETWEEN INTERVAL {2 * h} HOUR PRECEDING AND INTERVAL {h} HOUR PRECEDING) AS antes
            FROM t),
        dentro AS (
            SELECT *, ahora >= {p['minimo']} AND ahora >= 2 * antes AS cumple FROM cuentas),
        alertas AS (
            SELECT id AS disparo, fecha_hora AS momento, cuenta, ahora
            FROM ({al_entrar("dentro", "cuenta", h, "otra")})),
        habitual AS (
            SELECT a.disparo, c.moneda_recibida AS moneda
            FROM alertas a JOIN cuentas c ON c.cuenta = a.cuenta AND c.fecha_hora < a.momento - INTERVAL {h} HOUR
            GROUP BY a.disparo, c.moneda_recibida
            QUALIFY row_number() OVER (PARTITION BY a.disparo ORDER BY count(*) DESC, c.moneda_recibida) = 1)
        SELECT a.disparo, a.momento, list_sort(list_distinct([a.cuenta] || list(j.otra))) AS cuentas,
               list(j.id) AS justifican,
               format('{{}} {verbo} {{}} cuentas distintas en {h} h, más del doble que en las {h} h anteriores{extra}: {{}}',
                      a.cuenta, a.ahora, array_to_string(list_sort(list_distinct(list(j.otra))), ', ')) AS frase
        FROM alertas a
        JOIN cuentas j ON j.cuenta = a.cuenta AND j.fecha_hora BETWEEN a.momento - INTERVAL {h} HOUR AND a.momento
        LEFT JOIN habitual m ON m.disparo = a.disparo
        GROUP BY a.disparo, a.momento, a.cuenta, a.ahora
        {"HAVING " + " AND ".join(condiciones) if condiciones else ""}
    """


# ---------- R09: reparto y reunión ----------

def _r09(p):
    # A envía a varias cuentas intermedias y cada una pasa a C, dentro del plazo, un importe parecido
    # (un 10 % arriba o abajo) al que recibió de A. Salta cuando C lo ha recibido así de un mínimo
    # de intermedias distintas. En el simulador, entre la ida y la vuelta pasan hasta 3 días y medio.
    h = p["horas"]
    return f"""
        WITH t AS ({BASE}),
        pasos AS (
            SELECT b.id, b.fecha_hora, b.importe_usd, a.origen AS inicio, b.origen AS intermedia,
                   b.destino AS final, a.id AS recibido
            FROM t a JOIN t b ON b.origen = a.destino
            WHERE b.fecha_hora >= a.fecha_hora AND b.fecha_hora <= a.fecha_hora + INTERVAL {h} HOUR
              AND b.importe_usd BETWEEN a.importe_usd * 0.9 AND a.importe_usd * 1.1
              AND b.destino <> a.origen),
        cuenta AS (
            SELECT *, count(DISTINCT intermedia) OVER (PARTITION BY inicio, final ORDER BY fecha_hora
                       RANGE BETWEEN INTERVAL {h} HOUR PRECEDING AND CURRENT ROW) >= {p['minimo']} AS cumple
            FROM pasos),
        alertas AS (SELECT * FROM ({al_entrar("cuenta", "inicio, final", h, "intermedia")}))
        SELECT a.id AS disparo, a.fecha_hora AS momento,
               list_sort(list_distinct([a.inicio, a.final] || list(j.intermedia))) AS cuentas,
               list_distinct(list(j.recibido) || list(j.id)) AS justifican,
               format('{{}} repartió entre {{}} cuentas ({{}}) que en {h} h juntaron el dinero en {{}}',
                      a.inicio, count(DISTINCT j.intermedia),
                      array_to_string(list_sort(list_distinct(list(j.intermedia))), ', '), a.final) AS frase
        FROM alertas a
        JOIN cuenta j ON j.inicio = a.inicio AND j.final = a.final
                     AND j.fecha_hora BETWEEN a.fecha_hora - INTERVAL {h} HOUR AND a.fecha_hora
        GROUP BY a.id, a.fecha_hora, a.inicio, a.final
    """


# ---------- R10: reunión y reparto ----------

def _r10(p):
    # Varias cuentas envían a B y B reparte a varias cuentas distintas, todo dentro del plazo.
    # Salta con el envío de B que completa el mínimo por los dos lados.
    h, m = p["horas"], p["minimo"]
    return f"""
        WITH t AS ({BASE}),
        movimientos AS (
            SELECT id, fecha_hora, importe_usd, destino AS cuenta, origen AS otra, false AS sale FROM t
            UNION ALL
            SELECT id, fecha_hora, importe_usd, origen, destino, true FROM t),
        cuenta AS (
            SELECT *, sale AND count(DISTINCT CASE WHEN NOT sale THEN otra END) OVER plazo >= {m}
                           AND count(DISTINCT CASE WHEN sale THEN otra END) OVER plazo >= {m} AS cumple
            FROM movimientos
            WINDOW plazo AS (PARTITION BY cuenta ORDER BY fecha_hora
                             RANGE BETWEEN INTERVAL {h} HOUR PRECEDING AND CURRENT ROW)),
        alertas AS (SELECT * FROM ({al_entrar("cuenta", "cuenta", h, "otra")}))
        SELECT a.id AS disparo, a.fecha_hora AS momento,
               list_sort(list_distinct([a.cuenta] || list(j.otra))) AS cuentas, list(j.id) AS justifican,
               format('{{}} recibió de {{}} cuentas ({{}}) y en {h} h repartió a {{}} cuentas ({{}})',
                      a.cuenta,
                      count(DISTINCT j.otra) FILTER (WHERE NOT j.sale),
                      array_to_string(list_sort(list_distinct(list(j.otra) FILTER (WHERE NOT j.sale))), ', '),
                      count(DISTINCT j.otra) FILTER (WHERE j.sale),
                      array_to_string(list_sort(list_distinct(list(j.otra) FILTER (WHERE j.sale))), ', ')) AS frase
        FROM alertas a
        JOIN cuenta j ON j.cuenta = a.cuenta AND j.fecha_hora BETWEEN a.fecha_hora - INTERVAL {h} HOUR AND a.fecha_hora
        GROUP BY a.id, a.fecha_hora, a.cuenta
    """


# ---------- R11: cadena ----------

def _r11(p):
    # A→B→C→D: cada cuenta envía, poco después de recibir, un importe parecido a una cuenta nueva
    h, tol = p["horas"], p["tolerancia"]
    salto = f"""
        FROM {{anterior}} c JOIN t n ON n.origen = c.actual
        WHERE n.fecha_hora >= c.ultima AND n.fecha_hora <= c.ultima + INTERVAL {h} HOUR
          AND n.importe_usd BETWEEN c.importe * {1 - tol} AND c.importe * {1 + tol}
          AND NOT list_contains(c.cuentas, n.destino)"""
    columnas = "n.destino, n.fecha_hora, c.primero, n.importe_usd, c.ids || [n.id], c.cuentas || [n.destino]"
    return f"""
        WITH t AS ({BASE}),
        c1 AS (SELECT destino AS actual, fecha_hora AS ultima, importe_usd AS primero, importe_usd AS importe,
                      [id] AS ids, [origen, destino] AS cuentas FROM t),
        c2(actual, ultima, primero, importe, ids, cuentas) AS (SELECT {columnas} {salto.format(anterior="c1")}),
        c3(actual, ultima, primero, importe, ids, cuentas) AS (SELECT {columnas} {salto.format(anterior="c2")})
        SELECT ids[-1] AS disparo, ultima AS momento, list_sort(cuentas) AS cuentas, ids AS justifican,
               format('Cadena de 3 saltos, cada uno en menos de {h} h: {{}}, de {{}} $ a {{}} $',
                      array_to_string(cuentas, ' → '), {dolares('primero')}, {dolares('importe')}) AS frase
        FROM c3
    """


# ---------- R12: troceo ----------

def _r12(p):
    # Varias transferencias de una cuenta a la misma otra, todas justo por debajo de 10.000 $
    h = p["horas"]
    return f"""
        WITH t AS ({BASE}),
        banda AS (
            SELECT *, count(*) OVER (PARTITION BY origen, destino ORDER BY fecha_hora
                       RANGE BETWEEN INTERVAL {h} HOUR PRECEDING AND CURRENT ROW) >= {p['veces']} AS cumple
            FROM t WHERE importe_usd >= 8000 AND importe_usd < 10000),
        alertas AS (SELECT * FROM ({al_entrar("banda", "origen, destino", h, "origen")}))
        SELECT a.id AS disparo, a.fecha_hora AS momento, [a.origen, a.destino] AS cuentas, list(j.id) AS justifican,
               format('{{}} envió {{}} veces a {{}} entre 8.000 y 9.999 $ en {h} h', a.origen, count(*), a.destino) AS frase
        FROM alertas a
        JOIN banda j ON j.origen = a.origen AND j.destino = a.destino
                    AND j.fecha_hora BETWEEN a.fecha_hora - INTERVAL {h} HOUR AND a.fecha_hora
        GROUP BY a.id, a.fecha_hora, a.origen, a.destino
    """


# ---------- R13: contagio ----------

def _r13(p):
    # La cuenta que envía la transferencia que dispara una alerta de las fuentes queda señalada
    # durante el plazo, y con alcance entidad, también las de su misma entidad. Se marcan sus envíos
    # posteriores, cada uno con la última alerta anterior. Solo el envío, no lo que justificó la alerta.
    h, entidad = p["horas"], p["alcance"] == "entidad"
    fuentes = " UNION ALL ".join(f"SELECT '{c}' AS regla, momento, disparo FROM ({REGLAS[c].consulta(q)})"
                                 for c, q in sorted(p["fuentes"].items()))
    clave_s, unir_s = ("e.entidad", "JOIN entidades e ON e.cuenta = s.cuenta") if entidad else ("s.cuenta", "")
    clave_v, unir_v = ("e.entidad", "JOIN entidades e ON e.cuenta = t.origen") if entidad else ("t.origen", "")
    extra = ", de su misma entidad" if entidad else ""
    return f"""
        WITH t AS ({BASE}),
        fuentes AS ({fuentes}),
        senaladas AS (
            SELECT {clave_s} AS clave, s.momento, list_sort(list(DISTINCT s.regla)) AS reglas,
                   list_sort(list(DISTINCT s.cuenta)) AS cuentas
            FROM (SELECT f.regla, f.momento, d.origen AS cuenta FROM fuentes f JOIN t d ON d.id = f.disparo) s {unir_s}
            GROUP BY 1, 2),
        envios AS (SELECT t.*, {clave_v} AS clave FROM t {unir_v})
        SELECT v.id AS disparo, v.fecha_hora AS momento,
               list_sort(list_distinct([v.origen, v.destino] || s.cuentas)) AS cuentas, [v.id] AS justifican,
               format('{{}} envió {{}} $ a {{}}, {{}} después de una alerta de {{}} sobre {{}}{extra}',
                      v.origen, {dolares('v.importe_usd')}, v.destino, {plazo('s.momento', 'v.fecha_hora')},
                      array_to_string(s.reglas, ', '), array_to_string(s.cuentas, ', ')) AS frase
        FROM envios v ASOF JOIN senaladas s ON s.clave = v.clave AND v.fecha_hora > s.momento
        WHERE v.fecha_hora - s.momento <= INTERVAL {h} HOUR
    """


def variantes(**opciones):
    """Todas las combinaciones de las opciones, en orden."""
    claves = list(opciones)
    return [dict(zip(claves, valores)) for valores in product(*opciones.values())]


REGLAS = {
    "R00": Regla(
        codigo="R00", nombre="Referencia ingenua", patron="Ninguno", indicador="Solo para comparar",
        memoria=0, consulta=_r00, variantes=[{"percentil": 0.9}], fijar=_fijar_r00,
    ),
    "R01": Regla(
        codigo="R01", nombre="Ida y vuelta", patron="Ciclo (de dos cuentas)", indicador="No lo recoge",
        memoria=3, consulta=_r01, variantes=variantes(horas=[24, 72], tolerancia=[0.1, 0.25]),
    ),
    "R02": Regla(
        codigo="R02", nombre="Ciclo en orden", patron="Ciclo", indicador="No lo recoge",
        memoria=4, consulta=_r02, variantes=variantes(saltos=[5], horas=[48, 96], tolerancia=[0.1, 0.2]),
    ),
    "R03": Regla(
        codigo="R03", nombre="Salto de moneda", patron="Ninguno concreto", indicador="No lo recoge",
        memoria=1, consulta=_r03, variantes=variantes(horas=[6, 24], tolerancia=[None, 0.25]),
    ),
    "R04": Regla(
        codigo="R04", nombre="Paso rápido", patron="Random y stack", indicador="Cuenta que solo recibe de terceros",
        memoria=1, consulta=_r04, variantes=variantes(horas=[6, 24], reenvio=[0.8, 0.9]),
    ),
    # R06 y R08 son R05 y R07 con contexto: usan los parámetros que eligieron ellas (base) para que
    # sus alertas sean siempre una parte de las de la regla base, como pide H2
    "R05": Regla(
        codigo="R05", nombre="Abanico de entrada", patron="Fan-in", indicador="Muchos ordenantes, un beneficiario",
        memoria=6, consulta=lambda p: _abanico(p, "entrada"), variantes=variantes(horas=[24, 72], minimo=[5, 10]),
    ),
    "R06": Regla(
        codigo="R06", nombre="Abanico de entrada con contexto", patron="Fan-in", indicador="El mismo que R05",
        memoria=6, consulta=lambda p: _abanico(p, "entrada", contexto=True),
        variantes=variantes(horas=[24, 72], minimo=[5, 10]), base="R05",
    ),
    "R07": Regla(
        codigo="R07", nombre="Abanico de salida", patron="Fan-out", indicador="Un ordenante, muchos beneficiarios",
        memoria=6, consulta=lambda p: _abanico(p, "salida"), variantes=variantes(horas=[24, 72], minimo=[5, 10]),
    ),
    "R08": Regla(
        codigo="R08", nombre="Abanico de salida con contexto", patron="Fan-out", indicador="El mismo que R07",
        memoria=6, consulta=lambda p: _abanico(p, "salida", contexto=True),
        variantes=variantes(horas=[24, 72], minimo=[5, 10]), base="R07",
    ),
    "R09": Regla(
        codigo="R09", nombre="Reparto y reunión", patron="Scatter-gather", indicador="Combina los dos anteriores",
        memoria=10, consulta=_r09, variantes=variantes(horas=[72, 120], minimo=[3, 5]),
    ),
    "R10": Regla(
        codigo="R10", nombre="Reunión y reparto", patron="Gather-scatter", indicador="Combina los dos anteriores",
        memoria=3, consulta=_r10, variantes=variantes(horas=[24, 72], minimo=[3, 5]),
    ),
    "R11": Regla(
        codigo="R11", nombre="Cadena", patron="Stack y random", indicador="Como R04, en cada eslabón",
        memoria=3, consulta=_r11, variantes=variantes(horas=[6, 24], tolerancia=[0.1, 0.2]),
    ),
    "R12": Regla(
        codigo="R12", nombre="Troceo", patron="Ninguno", indicador="Fraccionamiento",
        memoria=3, consulta=_r12, variantes=variantes(horas=[24, 72], veces=[3, 5]),
    ),
    # R13 parte de las reglas que en diseño pasaron el mínimo con lift de al menos 2, cada una con
    # su versión elegida. Memoria: 3 días de plazo más los 6 que necesitan los abanicos.
    "R13": Regla(
        codigo="R13", nombre="Contagio", patron="Ninguno (va a por el blanqueo sin patrón)",
        indicador="No lo recoge (es revisar toda la actividad del cliente)",
        memoria=9, consulta=_r13, variantes=variantes(alcance=["entidad", "cuenta"], horas=[24, 72]),
        fuentes=("R01", "R03", "R04", "R07", "R08", "R10", "R11"),
    ),
}
