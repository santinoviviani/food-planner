"""Reglas que unen las recetas con los productos del súper (ver SPEC.md, "De dónde salen las recetas").

- Trazas de gluten: si el usuario es alérgico al gluten, se busca la versión "sin TACC".
- Ingredientes opcionales: si no están en el súper, la receta sigue sin ellos y se avisa.
- Ingredientes que pueden venir secos: si el producto elegido es seco, se usa la cantidad en seco
  y se suman los pasos de remojo al principio.
"""
import json
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .precios.eleccion import elegir_producto

ARCHIVO_RECETAS = Path(__file__).resolve().parents[1] / "data" / "recetas.json"

# Si el nombre del producto tiene alguna de estas palabras, se considera ya cocido.
PALABRAS_YA_COCIDO = ("remojad", "cocid", "lata", "tetra", "frasco")


def cargar_recetas(archivo=ARCHIVO_RECETAS):
    return json.loads(Path(archivo).read_text(encoding="utf-8"))["recetas"]


def _normalizar(texto):
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii").lower()


def necesita_sin_tacc(ingrediente, alergias):
    """True si el usuario es alérgico al gluten y el ingrediente puede tener trazas."""
    return "gluten" in alergias and "gluten" in ingrediente.get("trazas", [])


def terminos_de_busqueda(ingrediente, alergias):
    """Qué buscar en el súper. Si hace falta "sin TACC", también se busca con esas palabras,
    porque el buscador puede no mostrar la versión sin TACC entre los primeros resultados."""
    terminos = [ingrediente["busqueda"]]
    if necesita_sin_tacc(ingrediente, alergias):
        terminos.append(ingrediente["busqueda"] + " sin tacc")
    return terminos


# Proteína principal de una receta, para medir la variedad del plan. Va en orden: la primera que aparece manda
# (una tarta de jamón y huevo cuenta como "embutido"; unas hamburguesas con carne y huevo, como "vaca").
PROTEINAS = [
    ("vaca", {"bife de chorizo", "carne para milanesa", "roast beef", "carne picada", "hamburguesas de carne", "matambre"}),
    ("pollo", {"suprema de pollo", "muslo de pollo"}),
    ("cerdo", {"carré de cerdo"}),
    ("pescado", {"filet de merluza", "atún al natural"}),
    ("embutido", {"salchichas", "jamón cocido", "chorizo parrillero"}),
    ("legumbre", {"lentejas secas", "garbanzos", "porotos"}),
    ("huevo", {"huevo"}),
]


GUARNICIONES = {"puré", "arroz", "ensalada", "fideos", "verduras", "papas", "ninguna"}


def guarnicion(receta):
    """La guarnición de la receta, o None si no tiene ("ninguna": tartas, empanadas, guisos...)."""
    valor = receta.get("guarnicion", "ninguna")
    return None if valor == "ninguna" else valor


def proteina(receta):
    """La proteína principal de la receta (ver PROTEINAS), o None si no tiene."""
    nombres = {i["nombre"] for i in receta["ingredientes"]}
    return next((tipo for tipo, ingredientes in PROTEINAS if ingredientes & nombres), None)


def elegir_para_ingrediente(productos, ingrediente, alergias=(), alternativas=2):
    """Aplica la regla de elección con todos los datos del ingrediente y las alergias del usuario."""
    return elegir_producto(
        productos,
        ingrediente["busqueda"],
        ingrediente["unidad"],
        alternativas=alternativas,
        excluir=ingrediente.get("excluir", ()),
        tambien=ingrediente.get("tambien", ()),
        gramos_por_unidad=ingrediente.get("gramos_por_unidad"),
        solo_sin_tacc=necesita_sin_tacc(ingrediente, alergias),
    )


def es_producto_seco(nombre_producto):
    nombre = _normalizar(nombre_producto)
    return not any(palabra in nombre for palabra in PALABRAS_YA_COCIDO)


@dataclass
class RecetaAdaptada:
    receta: dict
    ingredientes: list             # Ingredientes que van, con la cantidad ajustada.
    pasos: list
    avisos: list = field(default_factory=list)
    faltantes: list = field(default_factory=list)   # Ingredientes obligatorios sin producto: hay que preguntar.

    @property
    def hay_que_preguntar(self):
        return bool(self.faltantes)


def adaptar_receta(receta, elegidos):
    """Adapta la receta a los productos elegidos.

    `elegidos` es un diccionario {nombre del ingrediente: Producto o None}. None quiere decir
    que el súper no lo tiene. Si un ingrediente no está en el diccionario (por ejemplo, un básico
    que el usuario ya tiene en casa), se deja como está.
    """
    ingredientes, avisos, faltantes, pasos_previos = [], [], [], []
    for ingrediente in receta["ingredientes"]:
        if ingrediente["nombre"] not in elegidos:
            ingredientes.append(dict(ingrediente))
            continue
        producto = elegidos[ingrediente["nombre"]]
        if producto is None:
            if ingrediente.get("opcional"):
                avisos.append(f"No encontramos {ingrediente['nombre']} en el súper. La receta sale igual sin eso.")
            else:
                faltantes.append(ingrediente)
                ingredientes.append(dict(ingrediente))
            continue
        ingrediente = dict(ingrediente)
        if "pasos_si_es_seco" in ingrediente and es_producto_seco(producto.nombre):
            ingrediente["cantidad"] = ingrediente["cantidad_si_es_seco"]
            ingrediente.pop("como_se_mide", None)
            pasos_previos.extend(ingrediente["pasos_si_es_seco"])
            avisos.append(f"Compraste {ingrediente['nombre']} secos: hay que dejarlos en remojo la noche anterior.")
        ingredientes.append(ingrediente)
    return RecetaAdaptada(receta, ingredientes, pasos_previos + list(receta["pasos"]), avisos, faltantes)
