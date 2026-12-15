"""Lee la cantidad de un producto a partir de su nombre ("Arroz 1 Kg.", "Huevos 30 Un.").

Todo se pasa a gramos ("g"), mililitros ("ml") o unidades ("un").
"""
import re

# Cada unidad del súper -> (unidad nuestra, factor para convertir).
_UNIDADES = {
    "kg": ("g", 1000), "kgs": ("g", 1000), "kilo": ("g", 1000), "kilos": ("g", 1000),
    "g": ("g", 1), "gr": ("g", 1), "grs": ("g", 1), "grm": ("g", 1), "gramos": ("g", 1),
    "l": ("ml", 1000), "lt": ("ml", 1000), "lts": ("ml", 1000), "litro": ("ml", 1000), "litros": ("ml", 1000),
    "ml": ("ml", 1), "cc": ("ml", 1), "cm3": ("ml", 1),
    "u": ("un", 1), "un": ("un", 1), "uni": ("un", 1), "unid": ("un", 1), "ud": ("un", 1),
    "uds": ("un", 1), "unidad": ("un", 1), "unidades": ("un", 1),
}

# Un número (con coma o punto decimal) seguido de una unidad conocida, como palabra suelta.
_PATRON = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(" + "|".join(sorted(map(re.escape, _UNIDADES), key=len, reverse=True)) + r")\.?(?![a-z])",
    re.IGNORECASE,
)
# "x 6", "x6": paquetes de varias unidades. No cuenta si después del número viene
# una unidad ("X 135 Gr." es el peso, no un paquete de 135).
_PACK = re.compile(
    r"\bx\s*(\d+)\b(?!\s*(?:" + "|".join(sorted(map(re.escape, _UNIDADES), key=len, reverse=True)) + r")\.?(?![a-z]))",
    re.IGNORECASE,
)
# "x unidad", "por unidad", "x un.": se vende de a uno.
_POR_UNIDAD = re.compile(r"\b(?:x|por)\s*(?:unidad|un|u)\b\.?", re.IGNORECASE)


def leer_cantidad(nombre):
    """Devuelve (cantidad, unidad) o None si el nombre no dice cuánto trae.

    Si aparecen varias cantidades, se usa la última (suele ser el contenido total).
    """
    coincidencias = _PATRON.findall(nombre)
    if coincidencias:
        numero, unidad = coincidencias[-1]
        nuestra, factor = _UNIDADES[unidad.lower()]
        cantidad = float(numero.replace(",", ".")) * factor
        pack = _PACK.search(nombre)
        if pack and nuestra != "un":
            cantidad *= int(pack.group(1))
        return cantidad, nuestra
    pack = _PACK.search(nombre)
    if pack:
        return float(pack.group(1)), "un"
    if _POR_UNIDAD.search(nombre):
        return 1.0, "un"
    return None


def cantidad_por_medida(unidad_medida, multiplicador):
    """Cantidad para productos que VTEX vende por peso (measurementUnit "kg", "g", "l")."""
    if not unidad_medida or not multiplicador:
        return None
    convertida = _UNIDADES.get(unidad_medida.lower())
    if convertida is None or convertida[0] == "un":
        return None
    nuestra, factor = convertida
    return multiplicador * factor, nuestra
