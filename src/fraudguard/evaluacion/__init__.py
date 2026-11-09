"""Medir cómo ordena un modelo (o una regla) y decidir si se puede abrir la prueba final.

Aquí nunca se leen etiquetas: llegan como números desde los pasos.
"""

import subprocess

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score


def pr_auc(y, puntos):
    return float(average_precision_score(y, puntos))


def roc_auc(y, puntos):
    return float(roc_auc_score(y, puntos))


def aciertos_en_k(y, puntos, k):
    """Fraudes que hay entre las k operaciones más sospechosas.

    Si hay empates en el corte, cuenta lo que saldría de media desempatando al azar.
    """
    y, puntos = np.asarray(y), np.asarray(puntos)
    corte = np.sort(puntos)[::-1][k - 1]
    por_encima = puntos > corte
    empatadas = puntos == corte
    sitio = k - por_encima.sum()
    return y[por_encima].sum() + sitio * y[empatadas].mean()


def precision_en_k(y, puntos, k):
    return float(aciertos_en_k(y, puntos, k) / k)


def exhaustividad_en_k(y, puntos, k):
    return float(aciertos_en_k(y, puntos, k) / np.sum(y))


def remuestreos(y, n=1000, semilla=0):
    """Índices de n remuestreos con reposición que mantienen cuántos fraudes y no fraudes hay."""
    azar = np.random.default_rng(semilla)
    fraudes, normales = np.flatnonzero(np.asarray(y) == 1), np.flatnonzero(np.asarray(y) == 0)
    for _ in range(n):
        yield np.concatenate([azar.choice(fraudes, len(fraudes)), azar.choice(normales, len(normales))])


def intervalo(y, puntos, metrica, n=1000, semilla=0):
    """La métrica y su intervalo del 95 %."""
    y, puntos = np.asarray(y), np.asarray(puntos)
    valores = [metrica(y[i], puntos[i]) for i in remuestreos(y, n, semilla)]
    return metrica(y, puntos), float(np.percentile(valores, 2.5)), float(np.percentile(valores, 97.5))


def diferencia(y, puntos_a, puntos_b, metrica, n=1000, semilla=0):
    """Cuánto le saca a a b en la métrica, con su intervalo del 95 %.

    Los dos se miden sobre los mismos remuestreos, así la comparación es justa.
    """
    y, a, b = np.asarray(y), np.asarray(puntos_a), np.asarray(puntos_b)
    valores = [metrica(y[i], a[i]) - metrica(y[i], b[i]) for i in remuestreos(y, n, semilla)]
    return metrica(y, a) - metrica(y, b), float(np.percentile(valores, 2.5)), float(np.percentile(valores, 97.5))


def comprobar_congelacion(raiz, etiqueta_git, eleccion, congelados, resultado):
    """Comprueba que se puede abrir la prueba final y devuelve el commit congelado.

    eleccion: el fichero con lo elegido, que tiene que ser idéntico al de la etiqueta de git.
    congelados: lo que no puede haber cambiado desde la etiqueta, ni subido ni sin subir.
    resultado: el fichero que se escribe al abrir la prueba; si ya existe, no se repite.
    """
    def git(*orden):
        return subprocess.run(["git", *orden], cwd=raiz, capture_output=True, text=True)

    if (raiz / resultado).exists():
        raise PermissionError(f"La prueba ya se abrió una vez: está en {resultado}")

    commit = git("rev-list", "-n", "1", etiqueta_git)
    if commit.returncode != 0:
        raise PermissionError(f"Falta la etiqueta de git {etiqueta_git}: primero hay que congelar la elección")

    congelada = git("show", f"{etiqueta_git}:{eleccion}")
    if congelada.returncode != 0 or congelada.stdout != (raiz / eleccion).read_text(encoding="utf-8"):
        raise PermissionError(f"{eleccion} no es el que se congeló en {etiqueta_git}")

    cambiados = git("diff", "--name-only", etiqueta_git, "--", *congelados).stdout
    nuevos = git("ls-files", "--others", "--exclude-standard", "--", *congelados).stdout
    if cambiados.strip() or nuevos.strip():
        raise PermissionError(f"Algo de {', '.join(congelados)} ha cambiado desde {etiqueta_git}")

    return commit.stdout.strip()
