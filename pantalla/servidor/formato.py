"""Cómo se escriben las cifras, las fechas, las monedas y las formas de pago en la pantalla.

Siempre con el mismo formato, porque el comprobador del asistente las lee de vuelta: "12.345 $",
"09/09 a las 10:42", "3,5 h".
"""

from datetime import date

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
SEMANA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

MONEDAS = {
    "US Dollar": "dólares estadounidenses", "Euro": "euros", "UK Pound": "libras esterlinas", "Yuan": "yuanes",
    "Yen": "yenes", "Rupee": "rupias", "Ruble": "rublos", "Canadian Dollar": "dólares canadienses",
    "Australian Dollar": "dólares australianos", "Swiss Franc": "francos suizos", "Mexican Peso": "pesos mexicanos",
    "Brazil Real": "reales brasileños", "Saudi Riyal": "riales saudíes", "Shekel": "séqueles", "Bitcoin": "bitcoines",
}
FORMAS_DE_PAGO = {
    "ACH": "ACH", "Cheque": "cheque", "Credit Card": "tarjeta de crédito", "Cash": "efectivo",
    "Wire": "transferencia", "Reinvestment": "reinversión", "Bitcoin": "bitcoin",
}


def numero(n, decimales=0):
    texto = f"{n:,.{decimales}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return texto


def dinero(importe):
    """12345.67 → "12.346 $", redondeado al dólar como en las frases de las reglas."""
    return f"{numero(round(importe))} $"


def horas(h):
    return f"{numero(h, 1)} h"


def momento(texto):
    """"2022-09-09 10:42" → "09/09 a las 10:42"."""
    return f"{texto[8:10]}/{texto[5:7]} a las {texto[11:16]}"


def dia_corto(texto):
    return f"{texto[8:10]}/{texto[5:7]}"


def dia_largo(texto):
    """"2022-09-05" → "lunes 5 de septiembre"."""
    d = date.fromisoformat(texto[:10])
    return f"{SEMANA[d.weekday()]} {d.day} de {MESES[d.month - 1]}"


def moneda(nombre):
    return MONEDAS.get(nombre, nombre)


def forma_de_pago(nombre):
    return FORMAS_DE_PAGO.get(nombre, nombre)


def lista(elementos):
    """["a", "b", "c"] → "a, b y c"."""
    elementos = list(elementos)
    if len(elementos) <= 1:
        return "".join(elementos)
    return ", ".join(elementos[:-1]) + " y " + elementos[-1]


def letra(i):
    """0 → A, 25 → Z, 26 → AA..."""
    letras = ""
    i += 1
    while i:
        i, resto = divmod(i - 1, 26)
        letras = chr(65 + resto) + letras
    return letras
