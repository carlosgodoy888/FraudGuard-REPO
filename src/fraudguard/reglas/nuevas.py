"""Las reglas nuevas de la segunda ronda (documentacion/plan_evaluacion_v2.md).

Van al lado de las de freeze-v1, con código propio: aquí no se cambia ninguna regla congelada,
solo se usan sus piezas. Cada regla lleva la versión con la que la nombra el pre-registro y el
criterio con el que se elige en diseño y se juzga en ajuste.

Igual que las otras, solo miran hacia atrás, no usan el id, la forma de pago, la moneda concreta,
el día ni la hora, y nunca ven si una transferencia es blanqueo.
"""

from dataclasses import dataclass

from fraudguard.reglas import BASE, REGLAS, Regla, _r02, _r09, al_entrar, dolares, plazo, variantes

# Más contrapartes que esto es un centro de pagos: R10 v3 y R17 no cuentan esas cuentas
TOPE = 50

# Cómo se elige cada regla (apartado "Cómo se elige cada regla" del pre-registro)
NORMAL = "normal"
POCO_VOLUMEN = "poco volumen"      # R02 v2 y R09 v2
MENOS_DEL_1 = "menos del 1 %"      # R13 v2
SIN_DISENO = "sin diseño"          # R18, que va tal cual al examen de los Large


@dataclass(frozen=True)
class ReglaNueva(Regla):
    version: int = 1
    criterio: str = NORMAL


def decimal(columna):
    # Para las frases: un número con coma decimal
    return f"replace(format('{{:.1f}}', {columna}), '.', ',')"


# ---------- R06 v2 y R16: abanicos de entrada con un solo filtro ----------

def _ventana_de_entrada(p):
    """Lo común con R05: la cuenta recibe de al menos el mínimo de cuentas distintas en el plazo, y
    del doble que en el plazo anterior. Deja las alertas al entrar en el abanico y, en ventana, cada
    transferencia recibida en el plazo."""
    h = p["horas"]
    return f"""
        t AS ({BASE}),
        cuentas AS (
            SELECT id, fecha_hora, importe_usd, destino AS cuenta, origen AS otra,
                   min(fecha_hora) OVER (PARTITION BY destino, origen) AS primera,
                   count(DISTINCT origen) OVER (PARTITION BY destino ORDER BY fecha_hora
                       RANGE BETWEEN INTERVAL {h} HOUR PRECEDING AND CURRENT ROW) AS ahora,
                   count(DISTINCT origen) OVER (PARTITION BY destino ORDER BY fecha_hora
                       RANGE BETWEEN INTERVAL {2 * h} HOUR PRECEDING AND INTERVAL {h} HOUR PRECEDING) AS antes
            FROM t),
        dentro AS (SELECT *, ahora >= {p['minimo']} AND ahora >= 2 * antes AS cumple FROM cuentas),
        alertas AS (
            SELECT id AS disparo, fecha_hora AS momento, cuenta, ahora
            FROM ({al_entrar("dentro", "cuenta", h, "otra")})),
        ventana AS (
            SELECT a.disparo, a.momento, a.cuenta, a.ahora, j.id, j.otra, j.primera
            FROM alertas a
            JOIN cuentas j ON j.cuenta = a.cuenta AND j.fecha_hora BETWEEN a.momento - INTERVAL {h} HOUR AND a.momento)
    """


def _r06_v2(p):
    # El filtro de relaciones nuevas de R06, idéntico, pero sin el de la moneda
    h = p["horas"]
    return f"""
        WITH {_ventana_de_entrada(p)}
        SELECT disparo, momento, list_sort(list_distinct([cuenta] || list(otra))) AS cuentas, list(id) AS justifican,
               format('{{}} recibió de {{}} cuentas distintas en {h} h, más del doble que en las {h} h anteriores, '
                      || 'la mayoría por primera vez: {{}}',
                      cuenta, ahora, array_to_string(list_sort(list_distinct(list(otra))), ', ')) AS frase
        FROM ventana
        GROUP BY disparo, momento, cuenta, ahora
        HAVING avg((primera >= momento - INTERVAL {h} HOUR)::INT) >= 0.5
    """


def _r16(p):
    # De un solo uso: en los 6 días anteriores a la alerta no envió a ninguna otra cuenta. Aquí la
    # mayoría se cuenta por cuentas, no por transferencias, porque lo que se mira es quién envía.
    h = p["horas"]
    return f"""
        WITH {_ventana_de_entrada(p)},
        remitentes AS (SELECT DISTINCT disparo, momento, cuenta, otra FROM ventana),
        -- El último envío de cada remitente hasta la alerta y a cuántas cuentas envió en los 6 días
        -- anteriores a ese envío. Si fue a otra cuenta, ya está usado; si fue a esta y en esos 6 días solo
        -- envió a ella, es de un solo uso. Solo los que quedan en duda se miran envío a envío.
        envios AS (
            SELECT origen, destino, fecha_hora,
                   count(DISTINCT destino) OVER (PARTITION BY origen ORDER BY fecha_hora
                       RANGE BETWEEN INTERVAL 6 DAY PRECEDING AND CURRENT ROW) AS destinos
            FROM t),
        ultimo AS (
            SELECT r.*, e.destino AS ultimo_destino, e.destinos
            FROM remitentes r ASOF JOIN envios e ON e.origen = r.otra AND r.momento >= e.fecha_hora),
        usados AS (
            SELECT disparo, otra FROM ultimo WHERE ultimo_destino <> cuenta
            UNION
            SELECT u.disparo, u.otra
            FROM (SELECT * FROM ultimo WHERE ultimo_destino = cuenta AND destinos > 1) u
            JOIN t e ON e.origen = u.otra
            WHERE e.destino <> u.cuenta AND e.fecha_hora BETWEEN u.momento - INTERVAL 6 DAY AND u.momento),
        recuento AS (
            SELECT r.disparo, count(*) AS remitentes, count(*) FILTER (WHERE u.otra IS NULL) AS de_un_uso
            FROM remitentes r LEFT JOIN usados u ON u.disparo = r.disparo AND u.otra = r.otra
            GROUP BY r.disparo)
        SELECT v.disparo, v.momento, list_sort(list_distinct([v.cuenta] || list(v.otra))) AS cuentas,
               list(v.id) AS justifican,
               format('{{}} recibió de {{}} cuentas distintas en {h} h, más del doble que en las {h} h anteriores, '
                      || 'y {{}} de ellas no enviaron a nadie más en los 6 días anteriores: {{}}',
                      v.cuenta, v.ahora, r.de_un_uso, array_to_string(list_sort(list_distinct(list(v.otra))), ', ')) AS frase
        FROM ventana v JOIN recuento r ON r.disparo = v.disparo
        WHERE 2 * r.de_un_uso >= r.remitentes
        GROUP BY v.disparo, v.momento, v.cuenta, v.ahora, r.de_un_uso
    """


# ---------- R14: colectora ----------

DESDE_LO_MEDIDO = "fecha_hora >= (SELECT min(fecha_hora) FROM transferencias WHERE medir) - INTERVAL 30 HOUR"


def _r14(p):
    # Una mula: en las 30 h anteriores (24 para recoger y 6 para sacar) recibe de al menos el mínimo
    # de cuentas, la mayoría nuevas para ella, y en las últimas 6 h las dos cuentas a las que más paga
    # se llevan casi todo lo recibido, aunque haya algún pago pequeño más. Salta con el pago a una de
    # esas dos que lo completa.
    m, parte = p["minimo"], p["saca"]
    return f"""
        WITH t AS ({BASE}),
        movimientos AS (
            SELECT id, fecha_hora, importe_usd, destino AS cuenta, origen AS otra, false AS sale,
                   fecha_hora = min(fecha_hora) OVER (PARTITION BY destino, origen) AS es_nueva FROM t
            UNION ALL
            SELECT id, fecha_hora, importe_usd, origen, destino, true, false FROM t),
        cuenta AS (
            SELECT *,
                   count(DISTINCT CASE WHEN NOT sale THEN otra END) OVER recoge AS remitentes,
                   count(DISTINCT CASE WHEN es_nueva THEN otra END) OVER recoge AS nuevas,
                   sum(CASE WHEN NOT sale THEN importe_usd END) OVER recoge AS recibido,
                   sum(CASE WHEN sale THEN importe_usd END) OVER saca AS sacado
            FROM movimientos
            WINDOW recoge AS (PARTITION BY cuenta ORDER BY fecha_hora
                              RANGE BETWEEN INTERVAL 30 HOUR PRECEDING AND CURRENT ROW),
                   saca AS (PARTITION BY cuenta ORDER BY fecha_hora
                            RANGE BETWEEN INTERVAL 6 HOUR PRECEDING AND CURRENT ROW)),
        -- A quién fue el dinero solo se mira cuando ya se cumple lo demás, y desde 30 h antes de lo que se
        -- mide: una candidata anterior ni salta en el periodo medido ni impide que salte nada en él
        candidatas AS (
            SELECT * FROM cuenta
            WHERE sale AND remitentes >= {m} AND 2 * nuevas >= remitentes AND sacado >= recibido * {parte}
              AND {DESDE_LO_MEDIDO}),
        hacia AS (
            SELECT c.id, j.otra, sum(j.importe_usd) AS importe
            FROM candidatas c
            JOIN movimientos j ON j.cuenta = c.cuenta AND j.sale
                              AND j.fecha_hora BETWEEN c.fecha_hora - INTERVAL 6 HOUR AND c.fecha_hora
            GROUP BY c.id, j.otra),
        principales AS (
            SELECT id, sum(importe) AS a_dos, list(otra ORDER BY otra) AS destinos
            FROM (SELECT * FROM hacia QUALIFY row_number() OVER (PARTITION BY id ORDER BY importe DESC, otra) <= 2)
            GROUP BY id),
        marcado AS (
            SELECT c.*, d.a_dos, d.destinos AS principales,
                   list_contains(d.destinos, c.otra) AND d.a_dos BETWEEN c.recibido * {parte} AND c.recibido * 1.05 AS cumple
            FROM candidatas c JOIN principales d USING (id)),
        alertas AS (SELECT * FROM ({al_entrar("marcado", "cuenta", 30, "otra")}))
        SELECT a.id AS disparo, a.fecha_hora AS momento,
               list_sort(list_distinct([a.cuenta] || list(j.otra))) AS cuentas, list(j.id) AS justifican,
               format('{{}} recibió {{}} $ de {{}} cuentas en 30 h, {{}} por primera vez ({{}}), y en 6 h sacó {{}} $, '
                      || 'el {{}} %, hacia {{}}',
                      a.cuenta, {dolares('a.recibido')}, a.remitentes, a.nuevas,
                      array_to_string(list_sort(list_distinct(list(j.otra) FILTER (WHERE NOT j.sale))), ', '),
                      {dolares('a.a_dos')}, format('{{:.0f}}', 100 * a.a_dos / a.recibido),
                      array_to_string(a.principales, ', ')) AS frase
        FROM alertas a
        JOIN movimientos j ON j.cuenta = a.cuenta
         AND ((NOT j.sale AND j.fecha_hora BETWEEN a.fecha_hora - INTERVAL 30 HOUR AND a.fecha_hora)
              OR (j.sale AND list_contains(a.principales, j.otra)
                  AND j.fecha_hora BETWEEN a.fecha_hora - INTERVAL 6 HOUR AND a.fecha_hora))
        GROUP BY a.id, a.fecha_hora, a.cuenta, a.recibido, a.remitentes, a.nuevas, a.a_dos, a.principales
    """


# ---------- R10 v3: reunión y reparto con cambio brusco ----------

def _r10_v3(p):
    # Como R10, pero solo si la cuenta cambia de golpe: recibe de al menos el mínimo de cuentas y paga
    # a al menos el mínimo, y las dos cifras son como poco el doble que en el plazo anterior. No salta
    # si en el plazo trata con más de 50 cuentas. Marca la primera transferencia con cada cuenta, por
    # cada lado, y la que dispara.
    h, m = p["horas"], p["minimo"]
    return f"""
        WITH t AS ({BASE}),
        movimientos AS (
            SELECT id, fecha_hora, importe_usd, destino AS cuenta, origen AS otra, false AS sale FROM t
            UNION ALL
            SELECT id, fecha_hora, importe_usd, origen, destino, true FROM t),
        cuenta AS (
            SELECT *,
                   count(DISTINCT CASE WHEN NOT sale THEN otra END) OVER plazo AS reciben,
                   count(DISTINCT CASE WHEN sale THEN otra END) OVER plazo AS pagan,
                   count(DISTINCT CASE WHEN NOT sale THEN otra END) OVER antes AS reciben_antes,
                   count(DISTINCT CASE WHEN sale THEN otra END) OVER antes AS pagan_antes,
                   count(DISTINCT otra) OVER plazo AS contrapartes
            FROM movimientos
            WINDOW plazo AS (PARTITION BY cuenta ORDER BY fecha_hora
                             RANGE BETWEEN INTERVAL {h} HOUR PRECEDING AND CURRENT ROW),
                   antes AS (PARTITION BY cuenta ORDER BY fecha_hora
                             RANGE BETWEEN INTERVAL {2 * h} HOUR PRECEDING AND INTERVAL {h} HOUR PRECEDING)),
        marcado AS (
            SELECT *, sale AND reciben >= {m} AND pagan >= {m}
                      AND reciben >= 2 * reciben_antes AND pagan >= 2 * pagan_antes
                      AND contrapartes <= {TOPE} AS cumple
            FROM cuenta),
        alertas AS (SELECT * FROM ({al_entrar("marcado", "cuenta", h, "otra")})),
        primeras AS (
            SELECT a.id AS disparo, j.id, j.otra, j.sale
            FROM alertas a
            JOIN movimientos j ON j.cuenta = a.cuenta AND j.fecha_hora BETWEEN a.fecha_hora - INTERVAL {h} HOUR AND a.fecha_hora
            QUALIFY rank() OVER (PARTITION BY a.id, j.sale, j.otra ORDER BY j.fecha_hora, j.importe_usd DESC) = 1)
        SELECT a.id AS disparo, a.fecha_hora AS momento,
               list_sort(list_distinct([a.cuenta] || list(p.otra))) AS cuentas,
               list_distinct(list(p.id) || [a.id]) AS justifican,
               format('{{}} recibió de {{}} cuentas ({{}}) y en {h} h pagó a {{}} cuentas ({{}}), '
                      || 'como poco el doble que en las {h} h anteriores por los dos lados',
                      a.cuenta,
                      a.reciben, array_to_string(list_sort(list_distinct(list(p.otra) FILTER (WHERE NOT p.sale))), ', '),
                      a.pagan, array_to_string(list_sort(list_distinct(list(p.otra) FILTER (WHERE p.sale))), ', ')) AS frase
        FROM alertas a JOIN primeras p ON p.disparo = a.id
        GROUP BY a.id, a.fecha_hora, a.cuenta, a.reciben, a.pagan
    """


# ---------- R17: grupo coordinado ----------

def _r17(p):
    # Cuentas que no se conocían envían, en menos de 24 h, a los mismos destinos nuevos: k remitentes
    # por k destinos, todos con todos. Con capas, esos destinos hacen lo mismo con otro grupo en las
    # 48 h siguientes. No cuentan las cuentas con más de 50 contrapartes en las 24 h anteriores.
    k = p["grupo"]
    r = range(1, k + 1)
    lista = lambda plantilla: ", ".join(plantilla.format(i=i) for i in r)
    unir = lambda plantilla: " ".join(plantilla.format(i=i, j=i - 1) for i in r if i > 1)
    mismos = lambda i: " AND ".join(f"g{i}.s{j} = g1.s{j}" for j in r)
    parejas = " UNION ALL ".join(f"SELECT remitentes, destinos, hasta, remitentes[{i}] AS a, remitentes[{j}] AS b FROM grupos"
                                 for i in r for j in r if i < j)
    if p["capas"]:
        final = """
        final AS (
            SELECT b.hasta, b.ids || a.ids AS ids, a.remitentes || a.destinos || b.destinos AS cuentas,
                   format('{} enviaron, sin conocerse, a los mismos destinos nuevos ({}), y estos lo pasaron '
                          || 'en las 48 h siguientes a {}', array_to_string(a.remitentes, ', '),
                          array_to_string(a.destinos, ', '), array_to_string(b.destinos, ', ')) AS texto
            FROM limpios a JOIN limpios b ON b.remitentes = a.destinos
            WHERE b.desde >= a.hasta AND b.hasta <= a.hasta + INTERVAL 48 HOUR)"""
    else:
        final = """
        final AS (
            SELECT hasta, ids, remitentes || destinos AS cuentas,
                   format('{} enviaron, sin conocerse, a los mismos destinos nuevos en menos de 24 h: {}',
                          array_to_string(remitentes, ', '), array_to_string(destinos, ', ')) AS texto
            FROM limpios)"""
    return f"""
        WITH t AS ({BASE}),
        movimientos AS (
            SELECT id, fecha_hora, origen AS cuenta, destino AS otra FROM t
            UNION ALL
            SELECT id, fecha_hora, destino, origen FROM t),
        contrapartes AS (
            SELECT id, cuenta, count(DISTINCT otra) OVER (PARTITION BY cuenta ORDER BY fecha_hora
                       RANGE BETWEEN INTERVAL 24 HOUR PRECEDING AND CURRENT ROW) AS n
            FROM movimientos),
        nuevas AS (
            SELECT *, fecha_hora = min(fecha_hora) OVER (PARTITION BY origen, destino) AS es_nueva FROM t),
        -- Cada pareja nueva, una vez: quién envía (s), a quién (d), cuándo (x) y con qué transferencias
        aristas AS (
            SELECT v.origen AS s, v.destino AS d, v.fecha_hora AS x, CAST(v.fecha_hora AS DATE) AS dia, list(v.id) AS ids
            FROM nuevas v
            JOIN contrapartes co ON co.id = v.id AND co.cuenta = v.origen
            JOIN contrapartes cd ON cd.id = v.id AND cd.cuenta = v.destino
            WHERE v.es_nueva AND co.n <= {TOPE} AND cd.n <= {TOPE}
            GROUP BY v.origen, v.destino, v.fecha_hora),
        -- Lo que está a menos de 24 h cae el mismo día o en uno vecino: los cruces se hacen solo ahí
        vecinas AS (SELECT a.*, a.dia + k AS cerca FROM aristas a, (VALUES (-1), (0), (1)) o(k)),
        -- k remitentes distintos que envían al mismo destino nuevo en menos de 24 h
        juntos AS (
            SELECT {lista("e{i}.s AS s{i}")}, e1.d, least({lista("e{i}.x")}) AS desde,
                   greatest({lista("e{i}.x")}) AS hasta, CAST(least({lista("e{i}.x")}) AS DATE) AS dia,
                   {" || ".join(f"e{i}.ids" for i in r)} AS ids
            FROM aristas e1 {unir("JOIN vecinas e{i} ON e{i}.d = e1.d AND e{i}.cerca = e1.dia AND e{i}.s > e{j}.s")}
            WHERE greatest({lista("e{i}.x")}) - least({lista("e{i}.x")}) < INTERVAL 24 HOUR),
        juntos_vecinos AS (SELECT j.*, j.dia + k AS cerca FROM juntos j, (VALUES (-1), (0), (1)) o(k)),
        -- los mismos remitentes con k destinos distintos, todo en menos de 24 h
        grupos AS (
            SELECT [{lista("g1.s{i}")}] AS remitentes, [{lista("g{i}.d")}] AS destinos,
                   least({lista("g{i}.desde")}) AS desde, greatest({lista("g{i}.hasta")}) AS hasta,
                   {" || ".join(f"g{i}.ids" for i in r)} AS ids
            FROM juntos g1 {" ".join(f"JOIN juntos_vecinos g{i} ON {mismos(i)} AND g{i}.cerca = g1.dia AND g{i}.d > g{i - 1}.d" for i in r if i > 1)}
            WHERE greatest({lista("g{i}.hasta")}) - least({lista("g{i}.desde")}) < INTERVAL 24 HOUR),
        -- y que los remitentes no se conocieran: ninguna transferencia entre ellos hasta ese momento
        conocidos AS (
            SELECT least(origen, destino) AS a, greatest(origen, destino) AS b, min(fecha_hora) AS primera
            FROM t GROUP BY 1, 2),
        parejas AS ({parejas}),
        se_conocian AS (
            SELECT DISTINCT p.remitentes, p.destinos FROM parejas p
            JOIN conocidos c ON c.a = p.a AND c.b = p.b AND c.primera <= p.hasta),
        limpios AS (
            SELECT * FROM grupos g
            WHERE NOT EXISTS (SELECT 1 FROM se_conocian s WHERE s.remitentes = g.remitentes AND s.destinos = g.destinos)),
        {final.strip()},
        -- La transferencia que completa el grupo es la última; si hay varias en el mismo minuto, la de más importe
        disparos AS (
            SELECT f.hasta, f.ids, f.cuentas, f.texto, d.id AS disparo
            FROM (SELECT *, unnest(ids) AS marca FROM final) f JOIN t d ON d.id = f.marca AND d.fecha_hora = f.hasta
            QUALIFY row_number() OVER (PARTITION BY f.hasta, f.ids ORDER BY d.importe_usd DESC, d.origen, d.destino) = 1)
        SELECT disparo, hasta AS momento, list_sort(list_distinct(flatten(list(cuentas)))) AS cuentas,
               list_sort(list_distinct(flatten(list(ids)))) AS justifican,
               array_to_string(list_sort(list_distinct(list(texto))), '. ') AS frase
        FROM disparos
        GROUP BY disparo, hasta
    """


# ---------- R13 v2: contagio afinado ----------

def _r13_v2(p):
    # La cuenta que envía la transferencia que dispara una alerta de R01, R03 o R08 queda señalada
    # durante el plazo, y se marcan solo sus envíos a destinos nuevos para ella: la primera vez que
    # esa pareja aparece en la historia. Con dos fuentes, en el plazo tienen que haber saltado dos
    # reglas distintas. Solo el envío, no lo que justificó la alerta de la fuente.
    h = p["horas"]
    codigos = sorted(p["fuentes"])
    senales = ",\n        ".join(
        f"s_{c} AS (SELECT DISTINCT d.origen AS cuenta, f.momento FROM ({REGLAS[c].consulta(p['fuentes'][c])}) f "
        f"JOIN t d ON d.id = f.disparo)" for c in codigos)
    # Para cada envío, la última alerta de cada fuente antes de él; cuenta si cae dentro del plazo
    cruces = " ".join(f"ASOF LEFT JOIN s_{c} ON s_{c}.cuenta = v.origen AND v.fecha_hora > s_{c}.momento" for c in codigos)
    dentro = lambda c: f"s_{c}.momento IS NOT NULL AND v.fecha_hora - s_{c}.momento <= INTERVAL {h} HOUR"
    reglas = " || ".join(f"CASE WHEN {dentro(c)} THEN ['{c}'] ELSE [] END" for c in codigos)
    ultima = ", ".join(f"CASE WHEN {dentro(c)} THEN s_{c}.momento END" for c in codigos)
    return f"""
        WITH t AS ({BASE}),
        {senales},
        nuevos AS (
            SELECT * FROM (SELECT *, min(fecha_hora) OVER (PARTITION BY origen, destino) AS primera FROM t)
            WHERE fecha_hora = primera),
        cruce AS (
            SELECT v.id, v.fecha_hora, v.importe_usd, v.origen, v.destino,
                   {reglas} AS reglas, greatest({ultima}) AS ultima
            FROM nuevos v {cruces})
        SELECT id AS disparo, fecha_hora AS momento, list_sort([origen, destino]) AS cuentas, [id] AS justifican,
               format('{{}} envió {{}} $ a {{}}, a la que nunca había pagado, {{}} después de hacer saltar {{}}',
                      origen, {dolares('importe_usd')}, destino, {plazo('ultima', 'fecha_hora')},
                      array_to_string(reglas, ', ')) AS frase
        FROM cruce
        WHERE len(reglas) >= {p['fuentes_minimas']}
    """


# ---------- R18: cambio de conducta ----------

MINIMOS_R18 = {"destinos": 5, "importe": 10000}


def _r18(p):
    # Ese día la cuenta envía a muchas más cuentas distintas (o mucho más importe) que su media diaria
    # de los 28 días anteriores, en la que los días sin envíos cuentan como 0. Salta con el envío que
    # lo alcanza y marca sus envíos de ese día hasta ahí. El mínimo deja fuera las cuentas que casi no
    # se mueven; una cuenta sin envíos en esos 28 días salta en cuanto llega a él.
    destinos = p["medida"] == "destinos"
    diario = "count(DISTINCT destino)" if destinos else "sum(importe_usd)"
    minimo = MINIMOS_R18[p["medida"]]
    if destinos:
        hecho = "format('{} envió ese día a {} cuentas distintas', a.origen, a.hasta_ahora)"
    else:
        hecho = f"format('{{}} envió ese día {{}} $', a.origen, {dolares('a.hasta_ahora')})"
    return f"""
        WITH t AS ({BASE}),
        envios AS (SELECT *, CAST(fecha_hora AS DATE) AS dia FROM t),
        diario AS (SELECT origen, dia, {diario} AS valor FROM envios GROUP BY origen, dia),
        media AS (
            SELECT origen, dia, coalesce(sum(valor) OVER (PARTITION BY origen ORDER BY dia
                       RANGE BETWEEN INTERVAL 28 DAY PRECEDING AND INTERVAL 1 DAY PRECEDING), 0) / 28 AS media
            FROM diario),
        acumulado AS (
            SELECT e.*, m.media, {diario} OVER (PARTITION BY e.origen, e.dia ORDER BY e.fecha_hora
                       RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS hasta_ahora
            FROM envios e JOIN media m USING (origen, dia)),
        alertas AS (
            SELECT * FROM acumulado
            WHERE hasta_ahora >= greatest({minimo}, {p['veces']} * media)
            QUALIFY row_number() OVER (PARTITION BY origen, dia ORDER BY fecha_hora, importe_usd DESC, destino) = 1)
        SELECT a.id AS disparo, a.fecha_hora AS momento,
               list_sort(list_distinct([a.origen] || list(j.destino))) AS cuentas, list(j.id) AS justifican,
               {hecho} || CASE WHEN a.media = 0 THEN ', sin ningún envío en los 28 días anteriores'
                               ELSE format(', {{}} veces su media diaria de los 28 días anteriores', {decimal('a.hasta_ahora / a.media')}) END
                       || ': ' || array_to_string(list_sort(list_distinct(list(j.destino))), ', ') AS frase
        FROM alertas a
        JOIN envios j ON j.origen = a.origen AND j.dia = a.dia AND j.fecha_hora <= a.fecha_hora
        GROUP BY a.id, a.fecha_hora, a.origen, a.hasta_ahora, a.media
    """


NUEVAS = {
    "R14": ReglaNueva(
        codigo="R14", nombre="Colectora", patron="Fan-in y stack", indicador="Cuenta puente: recibe de muchos y lo pasa enseguida",
        memoria=6, consulta=_r14, variantes=variantes(minimo=[3, 5], saca=[0.8, 0.9]),
    ),
    "R06": ReglaNueva(
        codigo="R06", nombre="Abanico de entrada con un solo filtro", patron="Fan-in", indicador="El mismo que R05",
        memoria=6, consulta=_r06_v2, variantes=variantes(horas=[24, 72], minimo=[3, 5]), version=2,
    ),
    "R16": ReglaNueva(
        codigo="R16", nombre="Ordenantes de un solo uso", patron="Fan-in", indicador="Muchos ordenantes que no se usan para nada más",
        memoria=6, consulta=_r16, variantes=variantes(horas=[24, 72], minimo=[3, 5]),
    ),
    "R10": ReglaNueva(
        codigo="R10", nombre="Reunión y reparto con cambio brusco", patron="Gather-scatter", indicador="Combina los dos anteriores",
        memoria=6, consulta=_r10_v3, variantes=variantes(horas=[24, 72], minimo=[3, 5]), version=3,
    ),
    "R17": ReglaNueva(
        codigo="R17", nombre="Grupo coordinado", patron="Bipartite y stack", indicador="Cuentas sin relación que actúan a la vez",
        memoria=6, consulta=_r17, variantes=variantes(grupo=[2, 3], capas=[False, True]),
    ),
    "R02": ReglaNueva(
        codigo="R02", nombre="Ciclo largo", patron="Ciclo", indicador="No lo recoge",
        memoria=4, consulta=_r02, variantes=variantes(saltos=[8], horas=[48, 96], tolerancia=[0.1, 0.2]),
        version=2, criterio=POCO_VOLUMEN,
    ),
    "R09": ReglaNueva(
        codigo="R09", nombre="Reparto y reunión", patron="Scatter-gather", indicador="Combina los dos anteriores",
        memoria=10, consulta=_r09, variantes=variantes(horas=[72, 120], minimo=[3, 5]),
        version=2, criterio=POCO_VOLUMEN,
    ),
    # Parte de las versiones congeladas de R01, R03 y R08. Memoria: 3 días de plazo más los 6 de R08.
    "R13": ReglaNueva(
        codigo="R13", nombre="Contagio afinado", patron="Ninguno (va a por el blanqueo sin patrón)",
        indicador="Revisar la actividad del cliente después de una alerta",
        memoria=9, consulta=_r13_v2, variantes=variantes(horas=[6, 24, 48, 72], fuentes_minimas=[1, 2]),
        fuentes=("R01", "R03", "R08"), version=2, criterio=MENOS_DEL_1,
    ),
    "R18": ReglaNueva(
        codigo="R18", nombre="Cambio de conducta", patron="Ninguno concreto", indicador="Cuenta inactiva que se despierta de golpe",
        memoria=28, consulta=_r18, variantes=variantes(medida=["destinos", "importe"], veces=[3, 5]),
        criterio=SIN_DISENO,
    ),
}
