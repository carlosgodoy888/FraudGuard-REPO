"""Paso 8: medir una regla de blanqueo con señuelos.

- En diseño se miden todas sus variantes y se elige una (ver elegir). Se puede repetir; la
  elegida queda en registro/reglas.csv. Las reglas con contexto (R06 y R08) usan la versión que
  eligió su regla base, y R13 lleva la versión elegida de cada una de sus fuentes.
- En ajuste se mide la versión elegida una sola vez. Después se recalcula Holm con todas las
  versiones medidas en ajuste y se decide cuáles se quedan.
- Las reglas nuevas de la segunda ronda (--nueva) siguen documentacion/plan_evaluacion_v2.md: cada
  una con la versión que le da el pre-registro, R13 v2 solo con variantes que marcan menos del 1 %
  y R02 v2 y R09 v2 con el criterio de las que marcan poco. Su Holm de ajuste es solo entre ellas.
  R18 no se diseña: va tal cual al examen de los Large.

Resultados en experimentos/reglas/ (la segunda ronda, en experimentos/reglas/segunda/).

Uso: uv run python pasos/08_medir_reglas.py --regla R00 --periodo diseño
     uv run python pasos/08_medir_reglas.py --regla R00 --periodo ajuste
     uv run python pasos/08_medir_reglas.py --nueva R14 --periodo diseño
     uv run python pasos/08_medir_reglas.py --nueva R14 --periodo ajuste
"""

import argparse
import json
import math
from datetime import date
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import beta

from fraudguard.carga import abrir
from fraudguard.etiquetas import etiquetas, patrones
from fraudguard.evaluacion import azar
from fraudguard.reglas import REGLAS, alertas, marcadas
from fraudguard.reglas.nuevas import MENOS_DEL_1, NORMAL, NUEVAS, POCO_VOLUMEN, SIN_DISENO

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "experimentos" / "reglas"
REGISTRO = RAIZ / "registro" / "reglas.csv"
SEGUNDA = SALIDA / "segunda"
MINIMO_POR_DIA = 20
SIN_MEDIR = ["elegida en diseño", "descartada en diseño"]


def medir(con, regla, parametros, blanqueo, intentos):
    tabla = alertas(con, regla, parametros)
    ids = marcadas(tabla)
    r = azar.comparar(con, ids, blanqueo)
    por_dia = tabla.groupby(tabla["momento"].dt.date).size()
    return {
        "regla": regla.codigo, "parametros": json.dumps(parametros, ensure_ascii=False),
        "alertas": len(tabla), "alertas_por_dia": " ".join(str(n) for n in por_dia),
        "marcadas": r["marcadas"], "aciertos": r["aciertos"], "esperados": round(r["esperados"], 1),
        "lift": round(r["lift"], 3), "p": r["p"],
        "lift_por_dia": " ".join(f"{d['lift']:.2f}" for d in r["por_dia"]),
        "lift_dia_minimo": peor(r["por_dia"], "lift"),
        "marcadas_dia_minimo": peor(r["por_dia"], "marcadas"),
        "marcadas_por_acierto": round(r["por_acierto"], 1), "cuentas": r["cuentas"],
        "intentos": int(intentos[intentos["id"].isin(ids)]["intento"].nunique()),
    }


def peor(por_dia, campo):
    """El valor más bajo entre los días. Un día sin nada que comparar cuenta como 0."""
    return min((0 if math.isnan(d[campo]) else d[campo] for d in por_dia), default=0)


def leer_registro():
    return pd.read_csv(REGISTRO, dtype={"version": "Int64"})


def variantes_de(regla):
    """Las variantes que se miden en diseño. Una regla con base usa la versión que eligió su base
    y una con fuentes lleva, en cada variante, la última versión elegida de cada fuente."""
    registro = leer_registro()

    def elegida(codigo):
        filas = registro[registro["codigo"] == codigo]
        if filas.empty:
            raise SystemExit(f"Primero hay que medir {codigo} en diseño")
        return json.loads(filas.iloc[-1]["parametros"])

    if regla.base:
        return [elegida(regla.base)]
    if regla.fuentes:
        fuentes = {codigo: elegida(codigo) for codigo in regla.fuentes}
        return [{**variante, "fuentes": fuentes} for variante in regla.variantes]
    return regla.variantes


def resumen(parametros):
    # Para la pantalla, sin los parámetros de las fuentes, que ya quedan en el registro
    return json.dumps({k: v for k, v in parametros.items() if k != "fuentes"}, ensure_ascii=False)


def elegir(tabla):
    """La variante que pasa a ajuste, con su estado y el motivo.

    Solo valen las que marcan al menos 20 transferencias cada día; si ninguna llega, la regla se
    descarta en diseño. De las que valen, la de más lift entre las que superan 1 cada día, igual
    que se pide en ajuste. Si ninguna lo supera, pasa la de más lift y ajuste decide.
    """
    probadas = f"variantes probadas: {len(tabla)}"
    validas = tabla[tabla["marcadas_dia_minimo"] >= MINIMO_POR_DIA]
    estables = validas[validas["lift_dia_minimo"] > 1]
    if validas.empty:
        motivo = f"ninguna variante marca {MINIMO_POR_DIA} transferencias cada día ({probadas})"
        return tabla.loc[tabla["marcadas"].idxmax()], "descartada en diseño", motivo
    if estables.empty:
        motivo = f"ninguna supera lift 1 cada día, pasa la de más lift ({probadas})"
        return validas.loc[validas["lift"].idxmax()], "elegida en diseño", motivo
    motivo = f"la de más lift entre las que superan 1 cada día ({probadas})"
    return estables.loc[estables["lift"].idxmax()], "elegida en diseño", motivo


def disenar(con, regla, blanqueo, intentos):
    filas = []
    for variante in variantes_de(regla):
        parametros = regla.fijar(con, variante) if regla.fijar else variante
        filas.append(medir(con, regla, parametros, blanqueo, intentos))
        f = filas[-1]
        print(f"  {resumen(parametros):50} alertas {f['alertas']:>7}  lift {f['lift']:.2f} ({f['lift_por_dia']})  p {f['p']:.2g}")
    tabla = pd.DataFrame(filas)
    elegida, estado, motivo = elegir(tabla)

    # Lo que aún no se ha medido en ajuste se sustituye; lo medido se queda para siempre
    registro = leer_registro()
    sin_medir = registro["estado"].isin(["elegida en diseño", "descartada en diseño"])
    medidas = registro[(registro["codigo"] == regla.codigo) & ~sin_medir]
    registro = registro[(registro["codigo"] != regla.codigo) | ~sin_medir]
    version = int(medidas["version"].max()) + 1 if len(medidas) else 1
    nueva = {
        "codigo": regla.codigo, "version": version, "nombre": regla.nombre,
        "patron_simulador": regla.patron, "indicador_catalogo": regla.indicador,
        "parametros": elegida["parametros"], "memoria_dias": regla.memoria,
        "fecha_alta": date.today().isoformat(), "estado": estado, "motivo": motivo,
    }
    pd.concat([registro, pd.DataFrame([nueva])]).sort_values(["codigo", "version"]).to_csv(REGISTRO, index=False)
    print(f"{estado.capitalize()}: {resumen(json.loads(elegida['parametros']))} (versión {version}). {motivo.capitalize()}")
    tabla.insert(1, "version", version)
    return tabla.assign(elegida=tabla.index == elegida.name)


def pendiente(regla):
    """La versión elegida en diseño que falta medir en ajuste. Si no hay, se para antes de pedir nada."""
    registro = leer_registro()
    elegidas = registro[(registro["codigo"] == regla.codigo) & (registro["estado"] == "elegida en diseño")]
    if elegidas.empty:
        raise SystemExit(f"{regla.codigo} no tiene ninguna versión elegida en diseño pendiente de medir en ajuste")
    return elegidas.iloc[-1]


def medir_ajuste(con, regla, version, blanqueo, intentos):
    registro = leer_registro()
    fichero = SALIDA / "ajuste.csv"
    anteriores = pd.read_csv(fichero) if fichero.exists() else pd.DataFrame()

    fila = {"regla": regla.codigo, "version": int(version["version"]),
            **medir(con, regla, json.loads(version["parametros"]), blanqueo, intentos)}
    tabla = pd.concat([anteriores, pd.DataFrame([fila])], ignore_index=True)

    # Holm con todas las versiones medidas en ajuste, también las descartadas
    tabla["p_holm"] = azar.holm(tabla["p"])
    tabla["se_queda"] = (tabla["lift"] > 1) & (tabla["p_holm"] < 0.05) & (tabla["lift_dia_minimo"] > 1)
    tabla.to_csv(fichero, index=False)

    estados = {(f["regla"], f["version"]): "se queda" if f["se_queda"] else "descartada" for _, f in tabla.iterrows()}
    registro["estado"] = [estados.get((c, v), e) for c, v, e in zip(registro["codigo"], registro["version"], registro["estado"])]
    registro.to_csv(REGISTRO, index=False)
    print(tabla[["regla", "version", "alertas", "lift", "lift_por_dia", "p_holm", "se_queda"]].to_string(index=False))


# ---------- Segunda ronda ----------

def de_la_segunda(registro):
    """Qué filas del registro son de las reglas nuevas: el código y la versión que les da el pre-registro."""
    return pd.Series([c in NUEVAS and v == NUEVAS[c].version for c, v in zip(registro["codigo"], registro["version"])],
                     index=registro.index)


def variantes_nueva(regla):
    """Las variantes de una regla nueva. Si parte de otras reglas (R13 v2), lleva sus versiones de
    freeze-v1: las que se quedaron en la primera ronda."""
    if not regla.fuentes:
        return regla.variantes
    registro = leer_registro()
    primera = registro[~de_la_segunda(registro) & (registro["estado"] == "se queda")]
    quedan = primera.sort_values("version").groupby("codigo").tail(1).set_index("codigo")
    fuentes = {codigo: json.loads(quedan.loc[codigo, "parametros"]) for codigo in regla.fuentes}
    return [{**variante, "fuentes": fuentes} for variante in regla.variantes]


def elegir_nueva(tabla, regla, transferencias):
    """La variante de una regla nueva que pasa a ajuste, con su estado, el motivo y el criterio con el
    que se juzgará en ajuste (apartado "Cómo se elige cada regla" del pre-registro)."""
    probadas = f"variantes probadas: {len(tabla)}"
    if regla.criterio == MENOS_DEL_1:
        # Solo valen las que marcan menos del 1 % de las transferencias del diseño
        validas = tabla[tabla["marcadas"] < 0.01 * transferencias]
        if validas.empty:
            return tabla.loc[tabla["marcadas"].idxmin()], "descartada en diseño", \
                f"ninguna variante marca menos del 1 % de las transferencias ({probadas})", NORMAL
        elegida, estado, motivo = elegir(validas)
        return elegida, estado, f"{motivo}, entre las {len(validas)} de {len(tabla)} que marcan menos del 1 %", NORMAL
    if regla.criterio == POCO_VOLUMEN and (tabla["marcadas_dia_minimo"] < MINIMO_POR_DIA).all():
        # Si ninguna llega a 20 cada día, en vez de descartarse pasa la de más lift entre las que marcan algo
        marcan = tabla[tabla["marcadas"] > 0]
        if marcan.empty:
            return tabla.iloc[0], "descartada en diseño", f"ninguna variante marca nada ({probadas})", POCO_VOLUMEN
        motivo = (f"ninguna marca {MINIMO_POR_DIA} transferencias cada día: pasa la de más lift entre las que "
                  f"marcan algo y se juzga como las que marcan poco ({probadas})")
        return marcan.loc[marcan["lift"].fillna(0).idxmax()], "elegida en diseño", motivo, POCO_VOLUMEN
    elegida, estado, motivo = elegir(tabla)
    return elegida, estado, motivo, NORMAL


def comprobar_diseno_nueva(regla):
    """Se para antes de pedir nada si esa versión ya se midió en ajuste."""
    registro = leer_registro()
    misma = registro[(registro["codigo"] == regla.codigo) & (registro["version"] == regla.version)]
    if len(misma) and not misma["estado"].isin(SIN_MEDIR).all():
        raise SystemExit(f"{regla.codigo} v{regla.version} ya se midió en ajuste: su diseño no se repite")


def apuntar_nueva(regla, parametros, estado, motivo):
    """Deja en el registro la versión elegida en diseño, con el número que le da el pre-registro."""
    registro = leer_registro()
    misma = (registro["codigo"] == regla.codigo) & (registro["version"] == regla.version)
    nueva = {
        "codigo": regla.codigo, "version": regla.version, "nombre": regla.nombre,
        "patron_simulador": regla.patron, "indicador_catalogo": regla.indicador,
        "parametros": parametros, "memoria_dias": regla.memoria,
        "fecha_alta": date.today().isoformat(), "estado": estado, "motivo": motivo,
    }
    pd.concat([registro[~misma], pd.DataFrame([nueva])]).sort_values(["codigo", "version"]).to_csv(REGISTRO, index=False)


def disenar_nueva(con, regla, blanqueo, intentos):
    transferencias = con.execute("SELECT count(*) FROM transferencias WHERE medir").fetchall()[0][0]
    filas = []
    for variante in variantes_nueva(regla):
        filas.append(medir(con, regla, variante, blanqueo, intentos))
        f = filas[-1]
        print(f"  {resumen(variante):50} alertas {f['alertas']:>7}  marcadas {f['marcadas']:>8}  "
              f"lift {f['lift']:.2f} ({f['lift_por_dia']})  p {f['p']:.2g}")
    tabla = pd.DataFrame(filas)
    elegida, estado, motivo, criterio = elegir_nueva(tabla, regla, transferencias)
    apuntar_nueva(regla, elegida["parametros"], estado, motivo)
    print(f"{estado.capitalize()}: {resumen(json.loads(elegida['parametros']))} (versión {regla.version}). {motivo.capitalize()}")
    tabla.insert(1, "version", regla.version)
    # Lo del periodo se guarda para el criterio de las que marcan poco, que junta diseño y ajuste
    return tabla.assign(criterio=criterio, transferencias=transferencias, blanqueo=len(blanqueo),
                        elegida=tabla.index == elegida.name)


def pendiente_nueva(regla):
    """La versión de la regla nueva elegida en diseño y aún sin medir en ajuste. Si no hay, se para antes de pedir nada."""
    registro = leer_registro()
    fila = registro[(registro["codigo"] == regla.codigo) & (registro["version"] == regla.version)]
    if fila.empty or fila.iloc[0]["estado"] != "elegida en diseño":
        raise SystemExit(f"{regla.codigo} v{regla.version} no tiene una versión elegida en diseño pendiente de medir en ajuste")
    return fila.iloc[0]


def limite_inferior(aciertos, marcadas):
    """El límite inferior del intervalo de confianza al 95 % (Clopper-Pearson) de la parte de las marcas que es blanqueo."""
    return float(beta.ppf(0.025, aciertos, marcadas - aciertos + 1)) if aciertos > 0 else 0.0


def juntar(diseno, fila, blanqueo, transferencias):
    """Diseño y ajuste juntos, para el criterio de las que marcan poco: marcas, aciertos, la proporción
    de blanqueo de esos días y el límite inferior de la parte de las marcas que es blanqueo."""
    marcadas = int(diseno["marcadas"]) + int(fila["marcadas"])
    aciertos = int(diseno["aciertos"]) + int(fila["aciertos"])
    return {"marcadas_juntas": marcadas, "aciertos_juntos": aciertos,
            "proporcion_blanqueo": (int(diseno["blanqueo"]) + blanqueo) / (int(diseno["transferencias"]) + transferencias),
            "limite_inferior": limite_inferior(aciertos, marcadas)}


def se_queda(tabla):
    """Las normales se quedan con lift mayor que 1, p de Holm menor que 0,05 y lift mayor que 1 cada día.
    Las que marcan poco, con lo mismo sin pedir lift cada día, y además, contando diseño y ajuste, al
    menos 5 marcas y un límite inferior de al menos 10 veces la proporción de blanqueo."""
    comun = (tabla["lift"] > 1) & (tabla["p_holm"] < 0.05)
    normal = comun & (tabla["lift_dia_minimo"] > 1)
    poco = comun & (tabla["marcadas_juntas"] >= 5) & (tabla["limite_inferior"] >= 10 * tabla["proporcion_blanqueo"])
    return np.where(tabla["criterio"] == POCO_VOLUMEN, poco, normal)


def medir_ajuste_nueva(con, regla, version, blanqueo, intentos):
    fichero = SEGUNDA / "ajuste.csv"
    anteriores = pd.read_csv(fichero) if fichero.exists() else pd.DataFrame()
    diseno = pd.read_csv(SEGUNDA / "diseño.csv")
    d = diseno[(diseno["regla"] == regla.codigo) & (diseno["version"] == regla.version) & diseno["elegida"]].iloc[0]
    transferencias = con.execute("SELECT count(*) FROM transferencias WHERE medir").fetchall()[0][0]

    fila = {"regla": regla.codigo, "version": regla.version,
            **medir(con, regla, json.loads(version["parametros"]), blanqueo, intentos), "criterio": d["criterio"]}
    fila.update(juntar(d, fila, len(blanqueo), transferencias))
    tabla = pd.concat([anteriores, pd.DataFrame([fila])], ignore_index=True)

    # Holm con todas las versiones de la segunda ronda medidas en ajuste, también las descartadas
    tabla["p_holm"] = azar.holm(tabla["p"])
    tabla["se_queda"] = se_queda(tabla)
    tabla.to_csv(fichero, index=False)

    registro = leer_registro()
    estados = {(f["regla"], f["version"]): "se queda" if f["se_queda"] else "descartada" for _, f in tabla.iterrows()}
    registro["estado"] = [estados.get((c, v), e) for c, v, e in zip(registro["codigo"], registro["version"], registro["estado"])]
    registro.to_csv(REGISTRO, index=False)
    print(tabla[["regla", "version", "criterio", "alertas", "lift", "lift_por_dia", "p_holm", "se_queda"]].to_string(index=False))


def segunda_ronda(regla, periodo):
    nombre = f"{regla.codigo} v{regla.version}"
    # Lo que puede parar el paso se comprueba antes de pedir nada
    if periodo == "diseño":
        comprobar_diseno_nueva(regla)
        version = None
    else:
        version = pendiente_nueva(regla)
    motivo = f"medir {nombre} en {periodo}, segunda ronda"

    marcas = etiquetas("hi_small", periodo, motivo=motivo)
    intentos = patrones("hi_small", periodo, motivo=motivo)
    blanqueo = marcas.loc[marcas["es_blanqueo"] == 1, "id"]
    SEGUNDA.mkdir(parents=True, exist_ok=True)

    with duckdb.connect() as con:
        abrir(con, "hi_small", periodo, regla.memoria)
        azar.agrupar(con, "(SELECT * FROM transferencias WHERE medir)")
        print(f"{nombre} ({regla.nombre}) en {periodo}: {len(blanqueo)} transferencias de blanqueo")
        if periodo == "diseño":
            tabla = disenar_nueva(con, regla, blanqueo, intentos)
            fichero = SEGUNDA / "diseño.csv"
            if fichero.exists():
                # Si se repite el diseño de una regla, sus filas se sustituyen
                anteriores = pd.read_csv(fichero)
                tabla = pd.concat([anteriores[anteriores["regla"] != regla.codigo], tabla]).sort_values("regla", kind="stable")
            tabla.to_csv(fichero, index=False)
        else:
            medir_ajuste_nueva(con, regla, version, blanqueo, intentos)


def main():
    argumentos = argparse.ArgumentParser()
    cual = argumentos.add_mutually_exclusive_group(required=True)
    cual.add_argument("--regla", choices=sorted(REGLAS), help="una regla de la primera ronda")
    cual.add_argument("--nueva", choices=sorted(c for c, r in NUEVAS.items() if r.criterio != SIN_DISENO),
                      help="una regla nueva de la segunda ronda, con la versión del pre-registro")
    argumentos.add_argument("--periodo", required=True, choices=["diseño", "ajuste"])
    args = argumentos.parse_args()
    if args.nueva:
        segunda_ronda(NUEVAS[args.nueva], args.periodo)
        return
    regla, periodo = REGLAS[args.regla], args.periodo
    motivo = f"medir {regla.codigo} en {periodo}"
    version = pendiente(regla) if periodo == "ajuste" else None

    marcas = etiquetas("hi_small", periodo, motivo=motivo)
    intentos = patrones("hi_small", periodo, motivo=motivo)
    blanqueo = marcas.loc[marcas["es_blanqueo"] == 1, "id"]
    SALIDA.mkdir(parents=True, exist_ok=True)

    with duckdb.connect() as con:
        abrir(con, "hi_small", periodo, regla.memoria)
        azar.agrupar(con, "(SELECT * FROM transferencias WHERE medir)")
        print(f"{regla.codigo} ({regla.nombre}) en {periodo}: {len(blanqueo)} transferencias de blanqueo")
        if periodo == "diseño":
            tabla = disenar(con, regla, blanqueo, intentos)
            fichero = SALIDA / "diseño.csv"
            if fichero.exists():
                # Las versiones ya medidas en ajuste se quedan; la que se repite se sustituye
                anteriores = pd.read_csv(fichero)
                repetida = (anteriores["regla"] == regla.codigo) & (anteriores["version"] == tabla["version"].iloc[0])
                tabla = pd.concat([anteriores[~repetida], tabla]).sort_values(["regla", "version"], kind="stable")
            tabla.to_csv(fichero, index=False)
        else:
            medir_ajuste(con, regla, version, blanqueo, intentos)


if __name__ == "__main__":
    main()
