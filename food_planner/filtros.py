"""Filtros de recetas según el formulario. Se hacen en código, nunca solo con IA (ver AGENTS.md)."""
import copy
import re

from .formulario import normalizar


def _palabras(texto):
    return normalizar(texto).replace(",", " ").split()


def _misma_palabra(a, b):
    corta, larga = sorted((a, b), key=len)
    return larga in (corta, corta + "s", corta + "es")


def menciona(nombre_ingrediente, cosa):
    """True si el nombre del ingrediente contiene `cosa` como palabras seguidas (sin importar plural ni tildes).
    Ejemplo: "suprema de pollo" menciona "pollo"; "cebolla" menciona "cebollas"."""
    nombre, buscado = _palabras(nombre_ingrediente), _palabras(cosa)
    if not buscado:
        return False
    for i in range(len(nombre) - len(buscado) + 1):
        if all(_misma_palabra(a, b) for a, b in zip(nombre[i:], buscado)):
            return True
    return False


def menciona_en_texto(texto, cosa):
    """Como `menciona`, pero para un texto con puntuación (los pasos de una receta)."""
    return menciona(re.sub(r"[^\w]+", " ", normalizar(texto)), cosa)


# El microondas no está: las recetas lo nombran para recalentar.
PALABRAS_DE_ELECTRODOMESTICOS = {
    "horno": r"horno|hornea\w*|horneo|hornear\w*", "freidora de aire": r"freidora|air ?fryer",
    "licuadora": r"licuadora|licua\w*", "procesadora": r"procesadora", "olla a presión": r"olla a presion"}


def electrodomesticos_sin_declarar(texto, declarados):
    """Los que nombra el texto y no están en `declarados`. "horno microondas" no cuenta como horno."""
    texto = re.sub(r"\bhorno (de )?microondas\b", "microondas", normalizar(texto))
    return [e for e, palabras in PALABRAS_DE_ELECTRODOMESTICOS.items()
            if e not in declarados and re.search(rf"\b({palabras})\b", texto)]


def prohibido_en_el_texto(receta, conocidos, formulario):
    """Algo que el usuario no puede o no quiere comer y que la receta nombra en el texto, o None.
    `conocidos`: los ingredientes de la base, por nombre."""
    texto = texto_de(receta)
    permitidos = [i["nombre"] for i in receta["ingredientes"] if not motivo_prohibido(i, formulario)]
    cosas = [n for n, i in conocidos.items() if motivo_prohibido(i, formulario)]
    # "gluten" y "lácteos" no: aparecen en frases como "sin gluten". Sus ingredientes ya están en la lista.
    cosas += [a.replace("_", " ") for a in formulario.alergias - {"gluten", "lacteos"}]
    cosas += formulario.otras_alergias + formulario.no_le_gusta
    for cosa in cosas:
        # Si forma parte de un ingrediente permitido de la receta ("fideos" en "fideos sin tacc"), no cuenta.
        if menciona_en_texto(texto, cosa) and not any(menciona(p, cosa) for p in permitidos):
            return cosa
    return None


def texto_de(receta):
    return " . ".join([receta["nombre"], receta.get("descripcion") or "", *receta["pasos"]])


def falta_electrodomestico(receta, tiene):
    """Devuelve el motivo si la receta usa algo que no tiene, o None."""
    faltan = [e for e in receta["electrodomesticos"] if e not in tiene]
    return f"necesita {', '.join(faltan)}" if faltan else None


def no_es_fit(receta, quiere_fit):
    return "no es fit" if quiere_fit and not receta["fit"] else None


def motivo_prohibido(ingrediente, formulario):
    """Por qué el usuario no puede o no quiere este ingrediente, o None."""
    alergenos = set(ingrediente["alergenos"]) & formulario.alergias
    if alergenos:
        return f"{ingrediente['nombre']} tiene {', '.join(sorted(alergenos))}"
    for otra in formulario.otras_alergias:
        if menciona(ingrediente["nombre"], otra):
            return f"{ingrediente['nombre']} (alergia: {otra})"
    for cosa in formulario.no_le_gusta:
        if menciona(ingrediente["nombre"], cosa):
            return f"{ingrediente['nombre']} (no te gusta)"
    return None


def plato_prohibido(receta, formulario):
    """Motivo si el nombre del plato es algo que no le gusta o a lo que es alérgico ("sopa", "tarta"), o None.
    Los ingredientes se miran aparte, en `adaptar_a_gustos_y_alergias`."""
    for otra in formulario.otras_alergias:
        if menciona(receta["nombre"], otra):
            return f"el plato es con {otra} (alergia)"
    for cosa in formulario.no_le_gusta:
        if menciona(receta["nombre"], cosa):
            return f"\"{cosa}\" no te gusta"
    return None


def adaptar_a_gustos_y_alergias(receta, formulario):
    """Devuelve (receta, avisos, motivo).

    Si un ingrediente obligatorio está prohibido, la receta no sirve: motivo con el porqué.
    Si es opcional, se saca de la receta y se avisa.
    """
    avisos, quedan = [], []
    for ingrediente in receta["ingredientes"]:
        motivo = motivo_prohibido(ingrediente, formulario)
        if motivo is None:
            quedan.append(ingrediente)
        elif ingrediente.get("opcional"):
            avisos.append(f"Sacamos {ingrediente['nombre']} de \"{receta['nombre']}\": {motivo}.")
        else:
            return receta, [], motivo
    if len(quedan) == len(receta["ingredientes"]):
        return receta, [], None
    adaptada = copy.deepcopy(receta)
    adaptada["ingredientes"] = quedan
    return adaptada, avisos, None


def filtrar_recetas(recetas, formulario):
    """Devuelve (aptas, descartadas).

    aptas: lista de (receta, avisos). descartadas: lista de (receta, motivo).
    """
    aptas, descartadas = [], []
    for receta in recetas:
        motivo = (falta_electrodomestico(receta, formulario.electrodomesticos)
                  or no_es_fit(receta, formulario.fit)
                  or plato_prohibido(receta, formulario))
        if motivo is None and not set(formulario.comidas) & set(receta["comidas"]):
            motivo = "no es para esas comidas"
        if motivo is None:
            receta, avisos, motivo = adaptar_a_gustos_y_alergias(receta, formulario)
        if motivo is None:
            aptas.append((receta, avisos))
        else:
            descartadas.append((receta, motivo))
    return aptas, descartadas
