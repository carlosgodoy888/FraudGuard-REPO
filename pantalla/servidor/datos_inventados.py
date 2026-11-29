"""Una base pequeña con casos inventados, con el mismo esquema que la del paso 18, para las pruebas de la
pantalla y para enseñarla sin los datos de verdad.

Tres días (del 5 al 7 de septiembre de 2022) y siete casos. Las cuentas tienen el formato de los datos de
IBM y cada frase tiene el formato de su regla y cuadra con sus transferencias, como las de verdad.

Uso: uv run python -m pantalla.servidor.datos_inventados datos/pantalla/inventado.sqlite
"""

import ast
import json
import math
import re
import sqlite3
import sys
from pathlib import Path

PASO_18 = Path(__file__).resolve().parents[2] / "pasos" / "18_preparar_casos.py"
DIAS = ["2022-09-05", "2022-09-06", "2022-09-07"]

# Lo que marcó y acertó cada regla en el examen de HI-Large (experimentos/segunda/hi_large_reglas.csv)
REGLAS = [
    ("R01 v1", "R01", 1, "Ida y vuelta", "Ciclo (de dos cuentas)", "No lo recoge", 10781, 1726),
    ("R03 v1", "R03", 1, "Salto de moneda", "Ninguno concreto", "No lo recoge", 45062, 1400),
    ("R04 v1", "R04", 1, "Paso rápido", "Random y stack", "Cuenta que solo recibe de terceros", 959835, 2619),
    ("R07 v1", "R07", 1, "Abanico de salida", "Fan-out", "Un ordenante, muchos beneficiarios", 2149065, 8079),
    ("R08 v1", "R08", 1, "Abanico de salida con contexto", "Fan-out", "El mismo que R07", 50666, 1866),
    ("R11 v1", "R11", 1, "Cadena", "Stack y random", "Como R04, en cada eslabón", 130713, 208),
    ("R10 v3", "R10", 3, "Reunión y reparto con cambio brusco", "Gather-scatter", "Combina los dos anteriores", 255256, 4033),
    ("R13 v2", "R13", 2, "Contagio afinado", "Ninguno (va a por el blanqueo sin patrón)",
     "Revisar la actividad del cliente después de una alerta", 2498, 274),
    ("R06 v2", "R06", 2, "Abanico de entrada con un solo filtro", "Fan-in", "El mismo que R05", 799833, 13137),
    ("R14 v1", "R14", 1, "Colectora", "Fan-in y stack", "Cuenta puente: recibe de muchos y lo pasa enseguida", None, None),
    ("R09 v2", "R09", 2, "Reparto y reunión", "Scatter-gather", "Combina los dos anteriores", 0, 0),
    ("R02 v2", "R02", 2, "Ciclo largo", "Ciclo", "No lo recoge", 485, 368),
]
EN_OBSERVACION = {
    "R14 v1": "Pasó en LI-Medium. En los conjuntos grandes no se pudo examinar porque no cabía en la memoria.",
    "R09 v2": ("Pasó en LI-Medium, con 60 aciertos de 60. En los conjuntos grandes no salta porque allí los repartos "
               "tardan semanas."),
    "R02 v2": "Pasó en LI-Medium y en HI-Large. En LI-Large no superó al azar.",
}

A, B, C, D, E = "0010/A00000001", "0020/B00000002", "0030/C00000003", "0040/D00000004", "0050/E00000005"
F, G, H1, H2, H3 = "0060/F00000006", "0070/A00000007", "0080/B00000008", "0090/C00000009", "0100/D00000010"
K, L, M, N = "0110/E00000011", "0120/F00000012", "0130/A00000013", "0140/B00000014"
P1, P2, P3 = "0150/C00000015", "0160/D00000016", "0170/E00000017"
Q1, Q2, Q3, R = "0180/F00000018", "0190/A00000019", "0200/B00000020", "0210/C00000021"
S = ["0220/D00000022", "0230/E00000023", "0240/F00000024", "0250/A00000025", "0260/B00000026"]
T, U, V = "0270/C00000027", "0280/D00000028", "0290/E00000029"
USD = ("US Dollar", "US Dollar")

# (id, fecha y hora, origen, destino, importe en dólares, (moneda pagada, recibida), forma de pago)
TRANSFERENCIAS = [
    (1, "2022-09-05 04:00", A, B, 1000.40, USD, "ACH"),
    (2, "2022-09-05 10:12", B, A, 950.10, USD, "ACH"),
    (3, "2022-09-07 08:00", P1, A, 300.00, USD, "Cheque"),
    (4, "2022-09-07 09:00", P2, A, 400.00, USD, "Cheque"),
    (5, "2022-09-07 10:30", P3, A, 500.00, USD, "Cheque"),
    (6, "2022-09-05 08:00", D, C, 2000.00, USD, "ACH"),
    (7, "2022-09-05 09:30", C, E, 1900.00, USD, "ACH"),
    (8, "2022-09-06 01:00", Q1, F, 1000.00, USD, "Wire"),
    (9, "2022-09-06 02:00", Q2, F, 1500.00, USD, "Wire"),
    (10, "2022-09-06 03:00", Q3, F, 2500.00, USD, "Wire"),
    (11, "2022-09-06 05:00", F, R, 4600.00, USD, "Wire"),
    (12, "2022-09-06 10:00", G, H1, 800.00, USD, "Credit Card"),
    (13, "2022-09-06 12:00", H1, H2, 790.00, USD, "Credit Card"),
    (14, "2022-09-06 14:30", H2, H3, 780.00, USD, "Credit Card"),
    (15, "2022-09-07 09:00", G, K, 300.00, USD, "Credit Card"),
    (16, "2022-09-07 06:00", L, S[0], 100.00, USD, "Cash"),
    (17, "2022-09-07 07:00", L, S[1], 200.00, USD, "Cash"),
    (18, "2022-09-07 08:00", L, S[2], 300.00, USD, "Cash"),
    (19, "2022-09-07 09:00", L, S[3], 400.00, USD, "Cash"),
    (20, "2022-09-07 10:00", L, S[4], 500.00, USD, "Cash"),
    (21, "2022-09-05 12:00", M, T, 5000.00, USD, "ACH"),
    (22, "2022-09-05 20:00", T, M, 4800.00, USD, "ACH"),
    (23, "2022-09-07 06:00", M, T, 6000.00, USD, "ACH"),
    (24, "2022-09-07 18:30", T, M, 5900.00, USD, "ACH"),
    (25, "2022-09-06 07:00", U, N, 1200.00, USD, "ACH"),
    (26, "2022-09-06 09:00", N, V, 1150.00, ("Euro", "Euro"), "Wire"),
]

# (regla, momento, frase, transferencia que dispara, las que justifican, cuentas)
ALERTAS = [
    ("R01 v1", "2022-09-05 10:12", f"{A} envió 1.000 $ a {B} y {B} le devolvió 950 $ 6,2 h después", 2, [1], [A, B]),
    ("R06 v2", "2022-09-07 10:30", f"{A} recibió de 3 cuentas distintas en 24 h, más del doble que en las 24 h anteriores, "
                                   f"la mayoría por primera vez: {P1}, {P2}, {P3}", 5, [3, 4], [A, P1, P2, P3]),
    ("R04 v1", "2022-09-05 09:30", f"{C} recibió 2.000 $ de {D} y 1,5 h después reenvió 1.900 $ a {E}", 7, [6], [C, D, E]),
    ("R14 v1", "2022-09-06 05:00", f"{F} recibió 5.000 $ de 3 cuentas en 30 h, 3 por primera vez ({Q1}, {Q2}, {Q3}), y en 6 h "
                                   f"sacó 4.600 $, el 92 %, hacia {R}", 11, [8, 9, 10], [F, Q1, Q2, Q3, R]),
    ("R11 v1", "2022-09-06 14:30", f"Cadena de 3 saltos, cada uno en menos de 6 h: {G} → {H1} → {H2} → {H3}, de 800 $ a 780 $",
     14, [12, 13], [G, H1, H2, H3]),
    ("R13 v2", "2022-09-07 09:00", f"{G} envió 300 $ a {K}, a la que nunca había pagado, 5,0 h después de hacer saltar R01",
     15, [], [G, K]),
    ("R07 v1", "2022-09-07 10:00", f"{L} envió a 5 cuentas distintas en 72 h, más del doble que en las 72 h anteriores: "
                                   f"{', '.join(S)}", 20, [16, 17, 18, 19], [L, *S]),
    ("R01 v1", "2022-09-05 20:00", f"{M} envió 5.000 $ a {T} y {T} le devolvió 4.800 $ 8,0 h después", 22, [21], [M, T]),
    ("R01 v1", "2022-09-07 18:30", f"{M} envió 6.000 $ a {T} y {T} le devolvió 5.900 $ 12,5 h después", 24, [23], [M, T]),
    ("R03 v1", "2022-09-06 09:00", f"{N} recibió 1.200 $ en US Dollar y 2,0 h después envió 1.150 $ en Euro a {V}", 26, [25],
     [N, U, V]),
]
TITULARES = {A: "1AA0000000A", C: "1AA0000000C", F: "1AA0000000F", G: "1AA00000007", L: "1AA0000000L", M: "1AA0000000M",
             N: "1AA0000000N"}
HABITUALES = {A: [B, P1], C: [E], F: [], G: [H1], L: [S[0]], M: [T], N: [V]}


def esquema():
    """El esquema de la base, leído del propio paso 18 para que sea siempre el mismo."""
    for nodo in ast.parse(PASO_18.read_text(encoding="utf-8")).body:
        if isinstance(nodo, ast.Assign) and getattr(nodo.targets[0], "id", None) == "ESQUEMA":
            return ast.literal_eval(nodo.value)
    raise RuntimeError("No encuentro ESQUEMA en el paso 18")


def crear(ruta):
    ruta = Path(ruta)
    ruta.unlink(missing_ok=True)
    examen = {r[0]: r for r in REGLAS}

    def fiable(nombre):
        return None if nombre in EN_OBSERVACION or not examen[nombre][7] else examen[nombre][7] / examen[nombre][6]

    alertas = sorted(ALERTAS, key=lambda a: (a[1], a[0], a[3]))
    # Como en el paso 18: el caso es la primera cuenta que nombra la frase
    de_quien = {i: re.search(r"\b\d+/[0-9A-Za-z_]+", a[2]).group(0) for i, a in enumerate(alertas, 1)}
    importe = {t[0]: t[4] for t in TRANSFERENCIAS}
    casos = {}
    for i, (regla, momento, frase, disparo, justifican, cuentas) in enumerate(alertas, 1):
        c = casos.setdefault(de_quien[i], {"alertas": [], "transferencias": set()})
        c["alertas"].append((regla, momento, fiable(regla)))
        c["transferencias"].update([disparo, *justifican])
    filas = []
    for cuenta, c in casos.items():
        aprobadas = [(f, r) for r, _, f in c["alertas"] if f is not None]
        prioridad, regla = max(aprobadas) if aprobadas else (None, None)
        filas.append({"cuenta": cuenta, "desde": min(m for _, m, _ in c["alertas"]), "hasta": max(m for _, m, _ in c["alertas"]),
                      "alertas": len(c["alertas"]), "reglas": sorted({r for r, _, _ in c["alertas"]}),
                      "importe": math.fsum(importe[t] for t in c["transferencias"]), "prioridad": prioridad, "regla": regla})
    # El mismo orden que el paso 18: con regla aprobada, por precisión, reglas distintas, importe y cuenta
    filas.sort(key=lambda f: (f["prioridad"] is None, -(f["prioridad"] or 0), -len(f["reglas"]), -f["importe"], f["cuenta"]))
    with sqlite3.connect(ruta) as db:
        db.executescript(esquema())
        db.executemany("INSERT INTO preparacion VALUES (?, ?)", [
            ("conjunto", "inventado"), ("periodo", "prueba"), ("preparado", "2026-11-24T12:00:00"), ("dias", json.dumps(DIAS))])
        for nombre, codigo, version, titulo, patron, indicador, marcadas, aciertos in REGLAS:
            db.execute("INSERT INTO reglas VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (
                nombre, codigo, version, titulo, patron, indicador,
                "en observación" if nombre in EN_OBSERVACION else "aprobada", EN_OBSERVACION.get(nombre), marcadas, aciertos,
                round(marcadas / aciertos, 1) if aciertos else None))
        caso_de = {}
        for orden, f in enumerate(filas, 1):
            caso_de[f["cuenta"]] = orden
            de_cada = round(1 / f["prioridad"], 1) if f["prioridad"] else None
            motivo = (f"{f['regla']}: en el examen de HI-Large, 1 de cada {str(de_cada).replace('.', ',')} transferencias que "
                      "marcó era blanqueo") if de_cada else None
            db.execute("INSERT INTO casos VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (
                orden, f["cuenta"], TITULARES[f["cuenta"]], f["desde"], f["hasta"], f["alertas"], json.dumps(f["reglas"]),
                round(f["importe"], 2), f["prioridad"], de_cada, motivo, "bandeja" if f["prioridad"] else "observación",
                orden, "nuevo", None))
        for i, (regla, momento, frase, disparo, justifican, cuentas) in enumerate(alertas, 1):
            db.execute("INSERT INTO alertas VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (
                i, caso_de[de_quien[i]], regla, "en observación" if regla in EN_OBSERVACION else "aprobada", fiable(regla),
                momento, momento[:10], frase, disparo, json.dumps(sorted(cuentas))))
            db.executemany("INSERT INTO alerta_transferencias VALUES (?, ?, ?)",
                           [(i, disparo, "dispara")] + [(i, t, "justifica") for t in sorted(justifican)])
        db.executemany("INSERT INTO transferencias VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       [(t[0], t[1], t[2], t[3], t[4], t[5][0], t[5][1], t[6]) for t in TRANSFERENCIAS])
        for cuenta in casos:
            db.execute("INSERT INTO perfiles VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (
                cuenta, 4, 3, 0.75, 750.0, 2, 2, 1, json.dumps(HABITUALES[cuenta]), json.dumps(["ACH"]),
                json.dumps(["US Dollar"])))
    return ruta


if __name__ == "__main__":
    print(f"Creada {crear(sys.argv[1] if len(sys.argv) > 1 else 'datos/pantalla/inventado.sqlite')}")
