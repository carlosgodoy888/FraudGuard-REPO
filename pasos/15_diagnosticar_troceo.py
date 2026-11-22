"""Paso 15: por qué R14 v1 y R18 importe x3 y x5 no dieron lo mismo por semanas en el troceo de la
réplica de HI-Medium (paso 14 --troceo). Sin etiquetas. Para cada una compara la pasada de una vez
con la de por semanas en tres niveles: las marcas, las alertas sin su frase y las frases. Después
repite la pasada de una vez, para ver si sin trocear sale siempre igual.

Uso: uv run python pasos/15_diagnosticar_troceo.py
"""

import importlib.util
import sys
import time
from pathlib import Path

from fraudguard.carga import abrir
from fraudguard.reglas import alertas, marcadas

RAIZ = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("paso14", RAIZ / "pasos" / "14_examinar_segunda_ronda.py")
paso14 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paso14)

CONJUNTO, PERIODO = "hi_medium", "réplica"
DISTINTAS = ["R18 importe x3", "R18 importe x5", "R14 v1"]


def de_una_vez(regla, p):
    with paso14.conectar() as con:
        abrir(con, CONJUNTO, PERIODO, regla.memoria, abrir_prueba=True)
        return alertas(con, regla, p)


def por_semanas(regla, p):
    with paso14.conectar() as con:
        return paso14.por_trozos(con, CONJUNTO, PERIODO, regla, p, paso14.DIAS, True)


def frases(tabla):
    # Cada alerta sin su frase (la transferencia que la dispara, el momento y las que la justifican) y su frase
    return {(a.disparo, a.momento, tuple(sorted(a.justifican))): a.frase for a in tabla.itertuples()}


def lo_que_cambia(x, y):
    a, b = x.split(" "), y.split(" ")
    if len(a) != len(b):
        return f"{x[:150]} | {y[:150]}"
    return ", ".join(f"{p} frente a {q}" for p, q in zip(a, b) if p != q)


def comparar(titulo, a, b):
    fa, fb = frases(a), frases(b)
    solo_a, solo_b = sorted(fa.keys() - fb.keys()), sorted(fb.keys() - fa.keys())
    cambian = sorted(k for k in fa.keys() & fb.keys() if fa[k] != fb[k])
    marcas_a, marcas_b = set(marcadas(a)), set(marcadas(b))
    print(f"  {titulo}: {len(a)} y {len(b)} alertas", flush=True)
    print(f"    marcas iguales: {'sí' if marcas_a == marcas_b else 'NO'} "
          f"({len(marcas_a - marcas_b)} solo en la primera, {len(marcas_b - marcas_a)} solo en la segunda)", flush=True)
    print(f"    alertas sin la frase iguales: {'sí' if not solo_a and not solo_b else 'NO'} "
          f"({len(solo_a)} solo en la primera, {len(solo_b)} solo en la segunda)", flush=True)
    print(f"    frases distintas: {len(cambian)}", flush=True)
    for k in cambian[:5]:
        print(f"      alerta {k[0]}: {lo_que_cambia(fa[k], fb[k])}", flush=True)
    for k in solo_a[:3]:
        print(f"      solo en la primera: {fa[k][:200]}", flush=True)
    for k in solo_b[:3]:
        print(f"      solo en la segunda: {fb[k][:200]}", flush=True)


def diagnosticar(nombres=DISTINTAS):
    examen = paso14.reglas_del_examen(CONJUNTO, pendientes=True)
    for nombre in nombres:
        regla, p, _ = examen[nombre]
        inicio = time.perf_counter()
        print(nombre, flush=True)
        una = de_una_vez(regla, p)
        comparar("de una vez y por semanas", una, por_semanas(regla, p))
        comparar("de una vez, dos veces", una, de_una_vez(regla, p))
        print(f"  ({time.perf_counter() - inicio:.0f} s)", flush=True)


if __name__ == "__main__":
    diagnosticar(sys.argv[1:] or DISTINTAS)
