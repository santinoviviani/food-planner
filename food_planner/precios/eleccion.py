"""Regla para elegir producto (ver SPEC.md, "De dónde salen los precios").

Entre los productos que coinciden con el ingrediente, se elige el más barato por kilo,
por litro o por unidad, y se devuelven además 1 o 2 alternativas.
"""
import unicodedata
from dataclasses import dataclass, field

from .modelo import Producto


def _normalizar(texto):
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return " ".join(sin_tildes.lower().replace(".", " ").replace(",", " ").split())


def _misma_palabra(a, b):
    """Iguales o una es el plural de la otra: huevo/huevos, limon/limones, aceite/aceites."""
    corta, larga = sorted((a, b), key=len)
    return larga in (corta, corta + "s", corta + "es")


def coincide(nombre_producto, ingrediente):
    """El nombre del producto empieza con las palabras del ingrediente (sin importar plural ni tildes).

    Se pide que empiece, y no solo que contenga, para no confundir "huevos" con
    "Fideo al huevo" ni "arroz" con "Arrocera eléctrica".
    """
    palabras_producto = _normalizar(nombre_producto).split()
    palabras_ingrediente = _normalizar(ingrediente).split()
    if not palabras_ingrediente or len(palabras_producto) < len(palabras_ingrediente):
        return False
    return all(_misma_palabra(a, b) for a, b in zip(palabras_producto, palabras_ingrediente))


def coincide_con_otro_nombre(nombre_producto, otros_nombres):
    """Otras formas en que se vende lo mismo: el producto empieza con la primera palabra y tiene todas las demás,
    en cualquier lugar. "lomito atun natural" acepta "Lomito de atún Carrefour al natural 170 g"."""
    producto = _normalizar(nombre_producto).split()
    for otro in otros_nombres:
        palabras = _normalizar(otro).split()
        if producto and palabras and _misma_palabra(producto[0], palabras[0]) and all(
                any(_misma_palabra(p, q) for q in producto) for p in palabras):
            return True
    return False


@dataclass
class Eleccion:
    ingrediente: str
    elegido: Producto | None
    alternativas: list[Producto] = field(default_factory=list)

    @property
    def encontrado(self):
        return self.elegido is not None


def es_sin_tacc(nombre_producto):
    """El nombre dice "sin TACC" (también "Sin T.A.C.C.")."""
    return "sintacc" in _normalizar(nombre_producto).replace(" ", "")


def tiene_palabra_excluida(nombre_producto, excluir):
    palabras = _normalizar(nombre_producto).split()
    return any(_misma_palabra(p, _normalizar(e)) for e in excluir for p in palabras)


def precio_comparable(producto, unidad=None, gramos_por_unidad=None):
    """Precio por kilo, litro o unidad en la unidad que pide la receta, o None si no se puede comparar.

    Con `gramos_por_unidad` se pueden comparar productos que se venden por unidad con
    productos que se venden por peso (por ejemplo, tapas de tarta).
    """
    if producto.precio_por_unidad is None:
        return None
    if unidad is None or producto.unidad == unidad:
        return producto.precio_por_unidad
    if gramos_por_unidad:
        if unidad == "un" and producto.unidad == "g":
            return producto.precio / (producto.cantidad / gramos_por_unidad)
        if unidad == "g" and producto.unidad == "un":
            return producto.precio / (producto.cantidad * gramos_por_unidad) * 1000
    return None


def elegir_producto(productos, ingrediente, unidad=None, alternativas=2, excluir=(), gramos_por_unidad=None,
                    solo_sin_tacc=False, tambien=()):
    """Devuelve una Eleccion. Si `elegido` es None, el súper no tiene el ingrediente
    (y la app tiene que preguntarle al usuario qué hacer, según el spec).

    `unidad` ("g", "ml" o "un") descarta productos que no se pueden comparar con lo que pide la receta.
    `excluir` descarta productos con alguna de esas palabras (por ejemplo "fritas" para papa).
    `tambien`: otros nombres con que se vende el mismo ingrediente (ver `coincide_con_otro_nombre`).
    `solo_sin_tacc` deja solo los productos sin TACC (por el nombre o por la colección del súper).
    `alternativas=None` devuelve todos los demás candidatos como alternativas.
    """
    candidatos = []
    for p in productos:
        if not (coincide(p.nombre, ingrediente) or coincide_con_otro_nombre(p.nombre, tambien)):
            continue
        if not p.disponible or tiene_palabra_excluida(p.nombre, excluir):
            continue
        if solo_sin_tacc and not (p.sin_tacc or es_sin_tacc(p.nombre)):
            continue
        precio = precio_comparable(p, unidad, gramos_por_unidad)
        if precio is not None:
            candidatos.append((precio, p.precio, p))
    candidatos.sort(key=lambda c: (c[0], c[1]))
    if not candidatos:
        return Eleccion(ingrediente, None, [])
    resto = candidatos[1:] if alternativas is None else candidatos[1 : 1 + alternativas]
    return Eleccion(ingrediente, candidatos[0][2], [c[2] for c in resto])
