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


@dataclass
class Eleccion:
    ingrediente: str
    elegido: Producto | None
    alternativas: list[Producto] = field(default_factory=list)

    @property
    def encontrado(self):
        return self.elegido is not None


def elegir_producto(productos, ingrediente, unidad=None, alternativas=2):
    """Devuelve una Eleccion. Si `elegido` es None, el súper no tiene el ingrediente
    (y la app tiene que preguntarle al usuario qué hacer, según el spec).

    `unidad` ("g", "ml" o "un") descarta productos que no se pueden comparar con lo que pide la receta.
    """
    candidatos = [
        p for p in productos
        if p.disponible
        and p.precio_por_unidad is not None
        and (unidad is None or p.unidad == unidad)
        and coincide(p.nombre, ingrediente)
    ]
    candidatos.sort(key=lambda p: (p.precio_por_unidad, p.precio))
    if not candidatos:
        return Eleccion(ingrediente, None, [])
    return Eleccion(ingrediente, candidatos[0], candidatos[1 : 1 + alternativas])
