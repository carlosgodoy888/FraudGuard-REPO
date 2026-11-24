"""Paso 18: preparar los casos de la pantalla, sin etiquetas.

Pasa las 12 reglas de la pantalla por los días que se enseñan: las 9 que han pasado todos sus exámenes, que
deciden el orden de la bandeja, y 3 en observación (R14, R09 v2 y R02 v2), que se enseñan con su motivo
pero no suben un caso. Cada regla va con la versión y los parámetros congelados de "registro/reglas.csv".

Hay dos conjuntos posibles, los dos ya abiertos y del mismo tipo que HI-Large:
- hi_medium: los 12 días de su réplica (del 5 al 16 de septiembre), con los días 1 a 4 como historia. Es lo
  que enseña la pantalla, día a día. Tarda en torno a una hora.
- hi_small: los días 9 y 10, su prueba final. Es pequeño y tarda minutos: sirve para desarrollar.
HI-Large no, porque es el examen con el que se ordena la bandeja.

Un caso son todas las alertas de una misma cuenta: la cuenta de la que habla la frase de la alerta. Su
prioridad es lo fiable que fue su mejor regla aprobada en el examen de HI-Large: de cada cuántas
transferencias que marcó, una era blanqueo. El perfil de cada cuenta es lo que hizo en los 7 días
anteriores a su primera alerta. Nunca se usan etiquetas.

Lo guarda en "datos/pantalla/<conjunto>.sqlite". Si ya existe, no lo toca salvo que se pida con --rehacer,
porque ahí se guarda también el trabajo hecho en la pantalla.

Uso: uv run python pasos/18_preparar_casos.py [--conjunto hi_medium] [--rehacer]
"""

import json
import re
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd

from fraudguard.carga import abrir
from fraudguard.reglas import REGLAS, alertas
from fraudguard.reglas.nuevas import NUEVAS

RAIZ = Path(__file__).resolve().parent.parent
REGISTRO = RAIZ / "registro" / "reglas.csv"
EXAMEN = RAIZ / "experimentos" / "segunda" / "hi_large_reglas.csv"
CARPETA = RAIZ / "datos" / "pantalla"
TEMPORAL = RAIZ / "datos" / "temporal"
PERIODOS = {"hi_small": "prueba", "hi_medium": "réplica"}
DIAS_DE_PERFIL = 7

APROBADAS = ["R01 v1", "R03 v1", "R04 v1", "R07 v1", "R08 v1", "R11 v1", "R10 v3", "R13 v2", "R06 v2"]
EN_OBSERVACION = {
    "R14 v1": "Pasó en LI-Medium. En los conjuntos grandes no se pudo examinar porque no cabía en la memoria.",
    "R09 v2": "Pasó en LI-Medium, con 60 aciertos de 60. En los conjuntos grandes no salta porque allí los "
              "repartos tardan semanas.",
    "R02 v2": "Pasó en LI-Medium y en HI-Large. En LI-Large no superó al azar.",
}
# Una cuenta es "banco/número"
CUENTA = re.compile(r"\b\d+/[0-9A-Za-z_]+")

ESQUEMA = """
CREATE TABLE preparacion (clave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE reglas (nombre TEXT PRIMARY KEY, codigo TEXT, version INTEGER, titulo TEXT, patron TEXT, indicador TEXT,
                     estado TEXT, motivo TEXT, marcadas_examen INTEGER, aciertos_examen INTEGER, de_cada REAL);
CREATE TABLE casos (id INTEGER PRIMARY KEY, cuenta TEXT UNIQUE, entidad TEXT, desde TEXT, hasta TEXT,
                    alertas INTEGER, reglas TEXT, importe REAL, prioridad REAL, de_cada REAL,
                    motivo_prioridad TEXT, apartado TEXT, orden INTEGER, estado TEXT, asignado TEXT);
CREATE TABLE alertas (id INTEGER PRIMARY KEY, caso INTEGER REFERENCES casos(id), regla TEXT REFERENCES reglas(nombre),
                      estado_regla TEXT, fiabilidad REAL, momento TEXT, dia TEXT, frase TEXT, disparo INTEGER,
                      cuentas TEXT);
CREATE TABLE alerta_transferencias (alerta INTEGER REFERENCES alertas(id), transferencia INTEGER, papel TEXT,
                                    PRIMARY KEY (alerta, transferencia));
CREATE TABLE transferencias (id INTEGER PRIMARY KEY, fecha_hora TEXT, origen TEXT, destino TEXT, importe_usd REAL,
                             moneda_pago TEXT, moneda_recibida TEXT, formato_pago TEXT);
CREATE TABLE perfiles (cuenta TEXT PRIMARY KEY, dias_de_historia INTEGER, envios INTEGER, envios_por_dia REAL,
                       importe_medio_envio REAL, destinos_distintos INTEGER, recibos INTEGER, ordenantes_distintos INTEGER,
                       habituales TEXT, formas_de_pago TEXT, monedas TEXT);
CREATE INDEX alertas_caso ON alertas (caso);
CREATE INDEX alertas_dia ON alertas (dia);
CREATE INDEX enlaces_transferencia ON alerta_transferencias (transferencia);
"""


def elegir_conjunto():
    conjunto = sys.argv[sys.argv.index("--conjunto") + 1] if "--conjunto" in sys.argv else "hi_small"
    if conjunto == "hi_large":
        sys.exit("HI-Large no: es el examen con el que se ordena la bandeja, y enseñarlo sería ordenar con los mismos datos.")
    if conjunto not in PERIODOS:
        sys.exit(f"Conjunto desconocido: {conjunto}. Puede ser {' o '.join(PERIODOS)}.")
    return conjunto, PERIODOS[conjunto]


def reglas_de_la_pantalla():
    """{nombre: (regla, parámetros, estado, motivo)}, con las versiones y los parámetros congelados."""
    registro = pd.read_csv(REGISTRO)
    pantalla = {}
    for nombre in APROBADAS + list(EN_OBSERVACION):
        codigo, version = nombre.split(" v")
        fila = registro[(registro["codigo"] == codigo) & (registro["version"] == int(version))]
        if len(fila) != 1 or fila["estado"].iloc[0] != "se queda":
            raise ValueError(f"{nombre} no está en el registro como regla que se queda")
        nueva = codigo in NUEVAS and NUEVAS[codigo].version == int(version)
        regla = NUEVAS[codigo] if nueva else REGLAS[codigo]
        estado = "en observación" if nombre in EN_OBSERVACION else "aprobada"
        pantalla[nombre] = (regla, json.loads(fila["parametros"].iloc[0]), estado, EN_OBSERVACION.get(nombre))
    return pantalla


def examen_de_hi_large():
    """De cada regla, lo que marcó y lo que acertó en el examen de HI-Large."""
    examen = pd.read_csv(EXAMEN).set_index("regla")
    return {r: (int(f["marcadas"]), int(f["aciertos"])) for r, f in examen.iterrows()}


def de_quien(frase, cuentas):
    """La cuenta de la que trata la alerta: la primera que nombra su frase."""
    return next((c for c in CUENTA.findall(frase) if c in cuentas), None)


def mostrar(ruta):
    return ruta.relative_to(RAIZ) if ruta.is_relative_to(RAIZ) else ruta


def con_coma(numero):
    return f"{numero:.1f}".replace(".", ",").replace(",0", "")


def buscar_alertas(con, conjunto, periodo, pantalla, examen):
    partes = []
    for nombre, (regla, p, estado, _) in pantalla.items():
        inicio = time.perf_counter()
        abrir(con, conjunto, periodo, regla.memoria, abrir_prueba=True)
        tabla = alertas(con, regla, p)
        marcadas, aciertos = examen.get(nombre, (0, 0))
        tabla["regla"], tabla["estado_regla"] = nombre, estado
        tabla["fiabilidad"] = aciertos / marcadas if estado == "aprobada" and marcadas else None
        partes.append(tabla)
        print(f"  {nombre:<7} {len(tabla):>8} alertas ({time.perf_counter() - inicio:.0f} s)", flush=True)
    tabla = pd.concat(partes, ignore_index=True)
    if tabla.empty:
        return tabla
    tabla["momento"] = pd.to_datetime(tabla["momento"])
    tabla["disparo"] = tabla["disparo"].astype("int64")
    tabla["cuentas"] = tabla["cuentas"].map(list)
    tabla["justifican"] = tabla["justifican"].map(lambda ids: [int(i) for i in ids])
    tabla["cuenta"] = [de_quien(f, c) for f, c in zip(tabla["frase"], tabla["cuentas"])]
    sin_cuenta = tabla["cuenta"].isna()
    if sin_cuenta.any():
        # No debería pasar: todas las frases empiezan nombrando cuentas de la alerta
        print(f"  Aviso: {int(sin_cuenta.sum())} alertas sin cuenta en la frase; se usa la primera de la alerta")
        tabla.loc[sin_cuenta, "cuenta"] = tabla.loc[sin_cuenta, "cuentas"].map(lambda c: c[0])
    tabla["dia"] = tabla["momento"].dt.strftime("%Y-%m-%d")
    return tabla.sort_values(["momento", "regla", "disparo"]).reset_index(drop=True)


def pares_cuenta_transferencia(tabla):
    """Cada transferencia marcada por las alertas de cada cuenta, una vez."""
    dispara = tabla[["cuenta", "disparo"]].rename(columns={"disparo": "id"})
    justifica = tabla[["cuenta", "justifican"]].explode("justifican").rename(columns={"justifican": "id"})
    pares = pd.concat([dispara, justifica.dropna()], ignore_index=True)
    return pares.astype({"id": "int64"}).drop_duplicates()


def transferencias_marcadas(con, pares):
    con.register("ids", pares[["id"]].drop_duplicates())
    return con.execute("""
        SELECT t.id, t.fecha_hora, t.banco_origen || '/' || t.cuenta_origen AS origen,
               t.banco_destino || '/' || t.cuenta_destino AS destino, t.importe_usd, t.moneda_pago,
               t.moneda_recibida, t.formato_pago
        FROM transferencias t JOIN ids USING (id) ORDER BY t.id""").df()


def perfiles(con, primeras):
    """Lo que hizo cada cuenta en los 7 días anteriores a su primera alerta, sin etiquetas."""
    con.register("de_los_casos", primeras)
    return con.execute(f"""
        WITH primeras AS (SELECT cuenta, CAST(dia AS DATE) AS dia FROM de_los_casos),
        t AS (
            SELECT banco_origen || '/' || cuenta_origen AS origen, banco_destino || '/' || cuenta_destino AS destino,
                   importe_usd, formato_pago, moneda_pago, fecha_hora
            FROM transferencias
            WHERE NOT (banco_origen = banco_destino AND cuenta_origen = cuenta_destino)),
        fechas AS (SELECT DISTINCT CAST(fecha_hora AS DATE) AS dia FROM transferencias),
        dias AS (
            SELECT c.cuenta, count(f.dia) AS n FROM primeras c
            LEFT JOIN fechas f ON f.dia >= c.dia - {DIAS_DE_PERFIL} AND f.dia < c.dia
            GROUP BY c.cuenta),
        sale AS (
            SELECT c.cuenta, t.destino, t.importe_usd, t.formato_pago, t.moneda_pago
            FROM t JOIN primeras c ON t.origen = c.cuenta
            WHERE t.fecha_hora >= c.dia - INTERVAL {DIAS_DE_PERFIL} DAY AND t.fecha_hora < c.dia),
        entra AS (
            SELECT c.cuenta, t.origen
            FROM t JOIN primeras c ON t.destino = c.cuenta
            WHERE t.fecha_hora >= c.dia - INTERVAL {DIAS_DE_PERFIL} DAY AND t.fecha_hora < c.dia),
        envios AS (
            SELECT cuenta, count(*) AS envios, avg(importe_usd) AS importe_medio, count(DISTINCT destino) AS destinos,
                   list(DISTINCT formato_pago ORDER BY formato_pago) AS formas,
                   list(DISTINCT moneda_pago ORDER BY moneda_pago) AS monedas
            FROM sale GROUP BY cuenta),
        habituales AS (
            SELECT cuenta, list(destino ORDER BY veces DESC, destino) AS habituales FROM (
                SELECT cuenta, destino, count(*) AS veces,
                       row_number() OVER (PARTITION BY cuenta ORDER BY count(*) DESC, destino) AS puesto
                FROM sale GROUP BY cuenta, destino)
            WHERE puesto <= 5 GROUP BY cuenta),
        recibos AS (SELECT cuenta, count(*) AS recibos, count(DISTINCT origen) AS ordenantes FROM entra GROUP BY cuenta)
        SELECT c.cuenta, d.n AS dias_de_historia, coalesce(e.envios, 0) AS envios,
               coalesce(e.envios, 0) / greatest(d.n, 1) AS envios_por_dia, e.importe_medio AS importe_medio_envio,
               coalesce(e.destinos, 0) AS destinos_distintos, coalesce(r.recibos, 0) AS recibos,
               coalesce(r.ordenantes, 0) AS ordenantes_distintos, coalesce(h.habituales, []) AS habituales,
               coalesce(e.formas, []) AS formas_de_pago, coalesce(e.monedas, []) AS monedas
        FROM primeras c JOIN dias d USING (cuenta) LEFT JOIN envios e USING (cuenta)
        LEFT JOIN recibos r USING (cuenta) LEFT JOIN habituales h USING (cuenta)
        ORDER BY c.cuenta""").df()


def entidades(con, cuentas):
    hay = con.execute("SELECT count(*) FROM duckdb_views() WHERE view_name = 'entidades'").fetchall()[0][0]
    if not hay:
        return {}
    con.register("de_los_casos", pd.DataFrame({"cuenta": sorted(cuentas)}))
    filas = con.execute("""
        SELECT e.cuenta, min(CAST(e.entidad AS VARCHAR)) FROM entidades e JOIN de_los_casos USING (cuenta)
        GROUP BY e.cuenta""").fetchall()
    return dict(filas)


def casos(tabla, pares, transferencias, examen, entidad):
    """Un caso por cuenta, con su prioridad y su puesto en la bandeja."""
    importe = pares.merge(transferencias[["id", "importe_usd"]], on="id").groupby("cuenta")["importe_usd"].sum()
    lista = tabla.groupby("cuenta").agg(desde=("momento", "min"), hasta=("momento", "max"), alertas=("regla", "size"),
                                        reglas=("regla", lambda r: sorted(set(r))))
    lista["importe"] = importe.reindex(lista.index).fillna(0.0)
    lista["entidad"] = [entidad.get(c) for c in lista.index]
    # La mejor regla aprobada de cada caso decide su prioridad
    aprobadas = tabla[tabla["estado_regla"] == "aprobada"]
    mejor = aprobadas.loc[aprobadas.groupby("cuenta")["fiabilidad"].idxmax(), ["cuenta", "regla", "fiabilidad"]]
    mejor = mejor.set_index("cuenta").reindex(lista.index)
    lista["prioridad"] = mejor["fiabilidad"]
    lista["de_cada"] = (1 / mejor["fiabilidad"]).round(1)
    lista["motivo_prioridad"] = [
        None if pd.isna(r) else f"{r}: en el examen de HI-Large, 1 de cada {con_coma(1 / f)} transferencias que marcó era blanqueo"
        for r, f in zip(mejor["regla"], mejor["fiabilidad"])]
    lista["apartado"] = ["observación" if pd.isna(p) else "bandeja" for p in lista["prioridad"]]
    lista["estado"] = "nuevo"
    lista["distintas"] = lista["reglas"].map(len)
    lista["en_bandeja"] = lista["apartado"] == "bandeja"
    lista = lista.reset_index().sort_values(["en_bandeja", "prioridad", "distintas", "importe", "cuenta"],
                                            ascending=[False, False, False, False, True], na_position="last")
    lista["orden"] = range(1, len(lista) + 1)
    lista["id"] = lista["orden"]
    return lista.drop(columns=["en_bandeja", "distintas"]).reset_index(drop=True)


def guardar(destino, conjunto, periodo, pantalla, examen, tabla, lista, transferencias, perfil):
    destino.parent.mkdir(parents=True, exist_ok=True)
    nulo = lambda v: None if v is None or (isinstance(v, float) and pd.isna(v)) else v
    fecha = lambda v: pd.Timestamp(v).strftime("%Y-%m-%d %H:%M")
    caso_de = dict(zip(lista["cuenta"], lista["id"]))
    tabla = tabla.assign(id=range(1, len(tabla) + 1), caso=tabla["cuenta"].map(caso_de))
    with sqlite3.connect(destino) as db:
        db.executescript(ESQUEMA)
        db.executemany("INSERT INTO preparacion VALUES (?, ?)", [
            ("conjunto", conjunto), ("periodo", periodo), ("preparado", datetime.now().isoformat(timespec="seconds")),
            ("dias", json.dumps(sorted(tabla["dia"].unique().tolist())))])
        for nombre, (regla, _, estado, motivo) in pantalla.items():
            hechas, aciertos = examen.get(nombre, (None, None))
            db.execute("INSERT INTO reglas VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (
                nombre, regla.codigo, int(nombre.split(" v")[1]), regla.nombre, regla.patron, regla.indicador,
                estado, motivo, hechas, aciertos, round(hechas / aciertos, 1) if aciertos else None))
        db.executemany("INSERT INTO casos VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            (int(c.id), c.cuenta, nulo(c.entidad), fecha(c.desde), fecha(c.hasta), int(c.alertas), json.dumps(c.reglas),
             round(float(c.importe), 2), nulo(c.prioridad), nulo(c.de_cada), nulo(c.motivo_prioridad), c.apartado,
             int(c.orden), c.estado, None) for c in lista.itertuples()])
        db.executemany("INSERT INTO alertas VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            (int(a.id), int(a.caso), a.regla, a.estado_regla, nulo(a.fiabilidad), fecha(a.momento), a.dia, a.frase,
             int(a.disparo), json.dumps(a.cuentas)) for a in tabla.itertuples()])
        db.executemany("INSERT INTO alerta_transferencias VALUES (?, ?, ?)", (
            enlace for a in tabla.itertuples()
            for enlace in [(int(a.id), int(a.disparo), "dispara")]
            + [(int(a.id), i, "justifica") for i in sorted(set(a.justifican) - {a.disparo})]))
        db.executemany("INSERT INTO transferencias VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
            (int(t.id), fecha(t.fecha_hora), t.origen, t.destino, float(t.importe_usd), t.moneda_pago,
             t.moneda_recibida, t.formato_pago) for t in transferencias.itertuples()])
        db.executemany("INSERT INTO perfiles VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            (p.cuenta, int(p.dias_de_historia), int(p.envios), float(p.envios_por_dia), nulo(p.importe_medio_envio),
             int(p.destinos_distintos), int(p.recibos), int(p.ordenantes_distintos), json.dumps(list(p.habituales)),
             json.dumps(list(p.formas_de_pago)), json.dumps(list(p.monedas))) for p in perfil.itertuples()])


def main():
    conjunto, periodo = elegir_conjunto()
    destino = CARPETA / f"{conjunto}.sqlite"
    if destino.exists() and "--rehacer" not in sys.argv:
        sys.exit(f"{mostrar(destino)} ya existe y guarda el trabajo de la pantalla. "
                 "Para prepararla de nuevo, y perder ese trabajo, usa --rehacer.")
    pantalla, examen = reglas_de_la_pantalla(), examen_de_hi_large()
    print(f"Preparando los casos de {conjunto}, periodo {periodo}, con {len(pantalla)} reglas", flush=True)
    empieza = time.perf_counter()
    TEMPORAL.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(config={"temp_directory": str(TEMPORAL)}) as con:
        tabla = buscar_alertas(con, conjunto, periodo, pantalla, examen)
        if tabla.empty:
            sys.exit("Ninguna regla ha dado alertas: no hay casos que preparar.")
        print("Transferencias, perfiles y entidades de los casos...", flush=True)
        # Con la historia más larga, para tener todas las transferencias y el perfil de cada cuenta
        abrir(con, conjunto, periodo, max(r.memoria for r, *_ in pantalla.values()), abrir_prueba=True)
        pares = pares_cuenta_transferencia(tabla)
        transferencias = transferencias_marcadas(con, pares)
        primeras = tabla.groupby("cuenta")["momento"].min().dt.normalize().rename("dia").reset_index()
        perfil = perfiles(con, primeras)
        entidad = entidades(con, set(tabla["cuenta"]))
    lista = casos(tabla, pares, transferencias, examen, entidad)
    print("Guardando...", flush=True)
    nuevo = destino.with_suffix(".nuevo")
    nuevo.unlink(missing_ok=True)
    guardar(nuevo, conjunto, periodo, pantalla, examen, tabla, lista, transferencias, perfil)
    nuevo.replace(destino)
    en_bandeja = int((lista["apartado"] == "bandeja").sum())
    print(f"\n{len(tabla)} alertas en {len(lista)} casos: {en_bandeja} en la bandeja y "
          f"{len(lista) - en_bandeja} solo con reglas en observación.")
    print("Alertas por día: " + ", ".join(f"{d[8:]}/{d[5:7]}: {n}" for d, n in tabla["dia"].value_counts().sort_index().items()))
    print("Los 10 primeros de la bandeja:")
    for c in lista.head(10).itertuples():
        print(f"  {c.orden:>3}. {c.cuenta}: {c.alertas} alertas de {', '.join(c.reglas)}; {c.motivo_prioridad}")
    print(f"Guardado en {mostrar(destino)} en {(time.perf_counter() - empieza) / 60:.0f} minutos")


if __name__ == "__main__":
    main()
