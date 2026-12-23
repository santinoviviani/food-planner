"""Cuándo y cómo se suman recetas de la IA al plan (ver SPEC.md, "Versión 2", parte 1).

Se piden solo si el usuario tildó la casilla y el plan sin IA se pasa del límite de variedad o le falta
algún favorito. Como máximo MAXIMO_RECETAS_IA. Las recetas vuelven validadas por `receta_de_la_ia`
y después compiten con las de la base en `armar_plan`, con los mismos filtros y el mismo puntaje.
"""
from .decisiones import ingredientes_conocidos
from .filtros import motivo_prohibido, prohibido_en_el_texto
from .formato import pesos
from .ia import MAXIMO_RECETAS_IA, receta_de_la_ia
from .plan import MAXIMO_POR_PROTEINA_O_GUARNICION, recetas_favoritas, variedad
from .precios.eleccion import precio_comparable
from .recetas import guarnicion, proteina

POR = {"g": "kg", "ml": "litro", "un": "unidad"}


def que_le_falta(resultado, recetas, formulario):
    """(proteínas y guarniciones que se repiten de más, favoritos que no están en el plan)."""
    asignacion = [(c.receta, c.comidas) for c in resultado.plan.cocciones]
    veces = {}
    for receta, grupo in asignacion:
        for tipo in (proteina(receta), guarnicion(receta)):
            if tipo:
                veces[tipo] = veces.get(tipo, 0) + len(grupo)
    repetidas = sorted(t for t, n in veces.items() if n > MAXIMO_POR_PROTEINA_O_GUARNICION)
    if variedad(asignacion)[0] == 0:
        repetidas = []
    en_plan = {r["id"] for r, _ in asignacion}
    faltan = [f for f, ids in recetas_favoritas(recetas, formulario.favoritos).items() if not ids & en_plan]
    return repetidas, faltan


def armar_pedido(recetas, formulario, catalogo, resultado, repetidas, favoritos_faltan):
    """Lo que se le manda a la IA: qué puede usar (con precios reales) y qué le falta al plan."""
    ingredientes = []
    for nombre, i in sorted(ingredientes_conocidos(recetas).items()):
        if motivo_prohibido(i, formulario):
            continue   # Ni siquiera se le ofrece; igual el código vuelve a filtrar.
        opciones, _ = catalogo.opciones(i, formulario.alergias)
        precios = [p for p in (precio_comparable(o, i["unidad"], i.get("gramos_por_unidad")) for o in opciones) if p]
        if not precios:
            continue   # Si no está en el súper, no sirve proponerlo.
        ingredientes.append({"nombre": nombre, "unidad": i["unidad"],
                             "precio": f"{pesos(min(precios))} por {POR[i['unidad']]}"})
    comidas = len(formulario.dias) * len(formulario.comidas)
    return {
        "cuantas_recetas": MAXIMO_RECETAS_IA,
        "comidas": formulario.comidas,
        "electrodomesticos": sorted(formulario.electrodomesticos),
        "personas": formulario.personas,
        "fit": formulario.fit,
        "presupuesto_por_porcion": pesos(formulario.presupuesto / max(1, comidas * formulario.personas)),
        "que_falta": ([f"El plan repite de más: {', '.join(repetidas)}. Proponé recetas con otras proteínas y "
                       f"guarniciones."] if repetidas else [])
                     + [f"Al usuario le gusta \"{f}\" y la base no tiene una receta que entre: proponé una."
                        for f in favoritos_faltan],
        "plan_actual": sorted({c.receta["nombre"] for c in resultado.plan.cocciones}),
        "recetas_de_la_base": sorted(r["nombre"] for r in recetas),
        "ingredientes": ingredientes,
    }


def sumar_recetas_ia(asistente, recetas, formulario, catalogo, resultado):
    """Devuelve (recetas nuevas validadas, avisos). Puede tirar ErrorIA."""
    repetidas, faltan = que_le_falta(resultado, recetas, formulario)
    if not repetidas and not faltan:
        return [], ["El plan ya tiene variedad y todos tus favoritos: no hizo falta sumar recetas de la IA."]
    pedido = armar_pedido(recetas, formulario, catalogo, resultado, repetidas, faltan)
    conocidos = ingredientes_conocidos(recetas)
    nuevas, descartadas = [], []
    for cruda in asistente.proponer_recetas(pedido):
        receta, motivo = receta_de_la_ia(cruda, conocidos, recetas + nuevas)
        if receta is not None:
            prohibido = prohibido_en_el_texto(receta, conocidos, formulario)
            if prohibido:
                receta, motivo = None, f"nombra {prohibido}, que no podés o no querés comer"
        if receta is None:
            nombre = cruda.get("nombre") if isinstance(cruda, dict) else None
            descartadas.append(f"\"{nombre}\" ({motivo})" if nombre else motivo)
        elif len(nuevas) < MAXIMO_RECETAS_IA:
            nuevas.append(receta)
    avisos = []
    if descartadas:
        avisos.append(f"Descartamos {len(descartadas)} receta{'s' if len(descartadas) > 1 else ''} de la IA "
                      f"que no cumplía{'n' if len(descartadas) > 1 else ''} las reglas: {'; '.join(descartadas)}.")
    if not nuevas:
        avisos.append("La IA no propuso recetas que sirvan, así que el plan quedó con las de la base.")
    return nuevas, avisos


def aviso_de_las_que_entraron(nuevas, resultado):
    """Qué recetas de la IA quedaron en el menú (pasaron filtros y presupuesto) y cuáles no."""
    en_plan = {c.receta["id"] for c in resultado.plan.cocciones}
    entraron = [r["nombre"] for r in nuevas if r["id"] in en_plan]
    afuera = [r["nombre"] for r in nuevas if r["id"] not in en_plan]
    avisos = []
    if entraron:
        avisos.append(f"Sumamos {len(entraron)} receta{'s' if len(entraron) > 1 else ''} nueva"
                      f"{'s' if len(entraron) > 1 else ''} propuesta{'s' if len(entraron) > 1 else ''} por la IA: "
                      f"{' y '.join(entraron)}. Están marcadas en el menú; revisá que te gusten.")
    if afuera:
        avisos.append(f"La IA también propuso {' y '.join(afuera)}, pero no mejoraba el plan o no entraba en el "
                      f"presupuesto.")
    return avisos
