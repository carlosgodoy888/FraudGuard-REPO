"""El registro del trabajo, encadenado.

Cada fila dice quién hizo qué, cuándo, sobre qué caso, y qué había antes y después. Lleva además la huella
de la fila anterior y la suya propia, calculada con todo su contenido y con la anterior. Si alguien cambia
o borra una fila antigua, las huellas dejan de cuadrar y la comprobación dice en qué fila se rompe.
Responde a la conservación de la documentación (Ley 10/2010, artículo 25) y al requisito RNF3.
"""

import hashlib
import json
import threading
from contextlib import contextmanager
from datetime import datetime

INICIO = "0" * 64

# Un solo escritor a la vez, para que dos cambios simultáneos no cojan la misma fila anterior
_cerrojo = threading.Lock()


@contextmanager
def escribiendo(db):
    """Hace los cambios y su apunte en el registro de una vez: o se guarda todo o nada."""
    with _cerrojo:
        try:
            yield
            db.commit()
        except BaseException:
            db.rollback()
            raise


def _texto(valor):
    return None if valor is None else json.dumps(valor, ensure_ascii=False, sort_keys=True)


def huella(anterior, espacio, momento, dia, usuario, caso, accion, antes, despues):
    contenido = json.dumps([espacio, momento, dia, usuario, caso, accion, antes, despues], ensure_ascii=False)
    return hashlib.sha256((anterior + contenido).encode("utf-8")).hexdigest()


def apuntar(db, espacio, dia, usuario, caso, accion, antes=None, despues=None):
    """Añade una fila al registro del espacio. Se llama dentro de escribiendo()."""
    ultima = db.execute("SELECT huella FROM registro WHERE espacio = ? ORDER BY id DESC LIMIT 1", (espacio,)).fetchone()
    anterior = ultima[0] if ultima else INICIO
    momento = datetime.now().isoformat(timespec="seconds")
    antes, despues = _texto(antes), _texto(despues)
    db.execute("INSERT INTO registro (espacio, momento, dia, usuario, caso, accion, antes, despues, anterior, huella) "
               "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (espacio, momento, dia, usuario, caso, accion, antes, despues, anterior,
                huella(anterior, espacio, momento, dia, usuario, caso, accion, antes, despues)))


def verificar(db, espacio):
    """Recorre la cadena del espacio. Devuelve si está íntegra, cuántas filas tiene y, si se rompe, dónde."""
    anterior, filas = INICIO, 0
    for f in db.execute("SELECT * FROM registro WHERE espacio = ? ORDER BY id", (espacio,)):
        filas += 1
        if f["anterior"] != anterior:
            return {"integro": False, "filas": filas, "rota_en": f["id"],
                    "motivo": "falta una fila o se ha cambiado el orden justo antes de esta"}
        if f["huella"] != huella(f["anterior"], f["espacio"], f["momento"], f["dia"], f["usuario"], f["caso"],
                                 f["accion"], f["antes"], f["despues"]):
            return {"integro": False, "filas": filas, "rota_en": f["id"], "motivo": "esta fila se ha cambiado"}
        anterior = f["huella"]
    return {"integro": True, "filas": filas, "rota_en": None, "motivo": None}
