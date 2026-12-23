"""Respuestas del usuario cuando falta un producto (ver SPEC.md, "Cómo se arma el plan", punto 9).

Para cada receta que no entró por un faltante, el usuario puede:
- "otro_super": buscar también en el otro súper de la versión 1.
- "reemplazar": cambiar cada ingrediente que falta por otro de la base que se mida igual.
- "sacar": no volver a proponer la receta.
"""
import copy
import dataclasses

from .filtros import motivo_prohibido
from .formulario import SUPERMERCADOS_V1


def ingredientes_conocidos(recetas):
    """Todos los ingredientes de la base, por nombre (son iguales en todas las recetas: hay un test)."""
    conocidos = {}
    for r in recetas:
        for i in r["ingredientes"]:
            conocidos.setdefault(i["nombre"], i)
    return conocidos


def puede_buscar_en_otro_super(formulario):
    return any(s not in formulario.supermercados for s in SUPERMERCADOS_V1)


def opciones_de_reemplazo(receta, nombre_ingrediente, recetas, formulario):
    """Ingredientes de la base que se miden igual, en cantidades parecidas, que la receta no tiene ya y que el usuario puede comer."""
    original = next(i for i in receta["ingredientes"] if i["nombre"] == nombre_ingrediente)
    ya_tiene = {i["nombre"] for i in receta["ingredientes"]}
    opciones = []
    cantidades = {}
    for r in recetas:
        for i in r["ingredientes"]:
            cantidades.setdefault(i["nombre"], []).append(i["cantidad"])
    for nombre, i in ingredientes_conocidos(recetas).items():
        if nombre in ya_tiene or i.get("basico") or i["unidad"] != original["unidad"]:
            continue
        if not any(original["cantidad"] / 3 <= c <= original["cantidad"] * 3 for c in cantidades[nombre]):
            continue   # En ninguna receta se usa en cantidades parecidas: no es un reemplazo razonable (papa por ajo).
        if motivo_prohibido(i, formulario):
            continue
        opciones.append(nombre)
    return sorted(opciones)


def _reemplazar(receta, original, nuevo, conocidos, reescribir=None):
    """Cambia el ingrediente (los datos salen siempre de la base). Si hay IA (`reescribir`), los pasos se
    reescriben con el reemplazo; si no, o si la IA falla, se suma al principio "donde diga X, usá Y"."""
    anterior = receta
    receta = copy.deepcopy(receta)
    viejo = next(i for i in receta["ingredientes"] if i["nombre"] == original)
    reemplazo = copy.deepcopy(conocidos[nuevo])
    if "cantidad_si_es_seco" in reemplazo:
        proporcion = reemplazo["cantidad_si_es_seco"] / reemplazo["cantidad"]
        reemplazo["cantidad_si_es_seco"] = round(viejo["cantidad"] * proporcion, 1)
    reemplazo["cantidad"] = viejo["cantidad"]
    reemplazo.pop("como_se_mide", None)
    reemplazo["reemplaza_a"] = original
    receta["ingredientes"][receta["ingredientes"].index(viejo)] = reemplazo
    pasos, problema = None, None
    if reescribir is not None:
        from .ia import ErrorIA, pasos_reescritos_validos
        try:
            pasos = reescribir(anterior, original, nuevo)
        except ErrorIA as error:
            pasos, problema = None, str(error)
        if not pasos_reescritos_validos(pasos, nuevo, receta, conocidos):
            pasos = None
    if pasos:
        receta["pasos"] = [p.strip() for p in pasos]
        receta["pasos_de_la_ia"] = True
        receta["aviso_reemplazo"] = f"Reemplazamos {original} por {nuevo}: la IA ajustó los pasos."
    else:
        receta["pasos"] = [f"En esta receta reemplazamos {original} por {nuevo}: donde diga {original}, usá {nuevo}."] \
            + receta["pasos"]
        if problema:
            receta["aviso_reemplazo"] = f"No pudimos usar la IA para ajustar los pasos: {problema}"
    return receta


def aplicar_decisiones(recetas, formulario, decisiones, reescribir=None):
    """Devuelve (recetas, formulario) con las respuestas aplicadas.

    `decisiones`: {id de receta: {"accion": "otro_super" | "sacar"}
                   o {"accion": "reemplazar", "reemplazos": {ingrediente que falta: ingrediente nuevo}}}.
    Si una respuesta no es válida, tira ValueError con un mensaje para el usuario.
    `reescribir(receta, original, nuevo) -> pasos`: opcional, la IA que ajusta los pasos de un reemplazo.
    """
    por_id = {r["id"]: r for r in recetas}
    conocidos = ingredientes_conocidos(recetas)
    sacar, cambiadas, otro_super = set(), {}, False
    for receta_id, decision in (decisiones or {}).items():
        if receta_id not in por_id:
            raise ValueError(f"No conozco la receta \"{receta_id}\".")
        receta = por_id[receta_id]
        accion = decision.get("accion")
        if accion == "sacar":
            sacar.add(receta_id)
        elif accion == "otro_super":
            if not puede_buscar_en_otro_super(formulario):
                raise ValueError("Ya estás buscando en todos los súper disponibles.")
            otro_super = True
        elif accion == "reemplazar":
            reemplazos = decision.get("reemplazos") or {}
            if not reemplazos:
                raise ValueError(f"Elegí por qué reemplazar el ingrediente de \"{receta['nombre']}\".")
            for original, nuevo in reemplazos.items():
                if original not in {i["nombre"] for i in receta["ingredientes"]}:
                    raise ValueError(f"\"{receta['nombre']}\" no lleva {original}.")
                if nuevo not in opciones_de_reemplazo(receta, original, recetas, formulario):
                    raise ValueError(f"No se puede reemplazar {original} por {nuevo}.")
                receta = _reemplazar(receta, original, nuevo, conocidos, reescribir)
            cambiadas[receta_id] = receta
        else:
            raise ValueError(f"No entiendo qué hacer con \"{receta['nombre']}\".")

    nuevas = [cambiadas.get(r["id"], r) for r in recetas if r["id"] not in sacar]
    if otro_super:
        formulario = dataclasses.replace(formulario, supermercados=list(SUPERMERCADOS_V1))
    return nuevas, formulario
