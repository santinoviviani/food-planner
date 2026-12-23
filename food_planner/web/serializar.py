"""Pasa un Resultado a JSON para la página."""
from ..decisiones import opciones_de_reemplazo, puede_buscar_en_otro_super
from ..formulario import SUPERMERCADOS_V1
from ..formato import pesos
from ..mostrar import cantidad
from ..plan import NOMBRE_DIA


def _comida(c):
    return {"dia": c.dia, "dia_texto": NOMBRE_DIA.get(c.dia, c.dia), "comida": c.comida, "texto": str(c)}


def _precio_por_medida(p):
    """"$6.445 el litro", para comparar envases. En productos por unidad, solo si trae más de una."""
    if p.precio_por_unidad is None or (p.unidad == "un" and p.cantidad == 1):
        return None
    return f"{pesos(p.precio_por_unidad)} {({'g': 'el kilo', 'ml': 'el litro'}).get(p.unidad, 'cada unidad')}"


def _producto(p):
    return {"supermercado": p.supermercado, "nombre": p.nombre, "precio": p.precio, "precio_lista": p.precio_lista,
            "en_oferta": p.en_oferta, "por_medida": _precio_por_medida(p), "contenido": cantidad(p.cantidad, p.unidad) if p.cantidad else None, "fecha_consulta": p.fecha_consulta, "zona": p.zona, "url": p.url}


def resultado_a_json(resultado, formulario, recetas):
    plan = resultado.plan
    menu = []
    todas = [c for coccion in plan.cocciones for c in coccion.comidas] + plan.sin_comida
    for comida in sorted(todas, key=lambda c: (c.indice_dia, c.comida != "almuerzo")):
        coccion = plan.comida_de(comida)
        menu.append(dict(_comida(comida),
                         receta=coccion.receta["nombre"] if coccion else None,
                         receta_id=coccion.receta["id"] if coccion else None,
                         coccion=plan.cocciones.index(coccion) if coccion else None,
                         favorita=bool(coccion) and coccion.receta["id"] in resultado.favoritas,
                         de_la_ia=bool(coccion) and bool(coccion.receta.get("de_la_ia")),
                         se_cocina=bool(coccion) and coccion.comidas[0] == comida,
                         sobra_de=str(coccion.comidas[0]) if coccion and coccion.comidas[0] != comida else None))

    por_super = {}
    for item in plan.lista:
        por_super.setdefault(item.producto.supermercado, []).append({
            "ingrediente": item.ingrediente, "producto": _producto(item.producto), "paquetes": item.paquetes,
            "costo": item.costo, "necesitas": cantidad(item.cantidad_necesaria, item.unidad), "recetas": item.recetas,
            "alternativas": [{"producto": _producto(p), "paquetes": n, "costo": c} for p, n, c in item.alternativas]})
    fechas = sorted(item.producto.fecha_consulta for item in plan.lista)

    faltantes = []
    for receta, faltan in resultado.recetas_con_faltantes:
        faltantes.append({
            "receta_id": receta["id"], "receta": receta["nombre"],
            "faltan": [{"ingrediente": n, "motivo": m,
                        "reemplazos": opciones_de_reemplazo(receta, n, recetas, formulario)} for n, m in faltan],
            "otro_super": [s for s in SUPERMERCADOS_V1 if s not in formulario.supermercados]
                          if puede_buscar_en_otro_super(formulario) else [],
        })

    cocciones = []
    for c in plan.cocciones:
        cocciones.append({
            "id": c.receta["id"], "nombre": c.receta["nombre"], "descripcion": c.receta.get("descripcion", ""),
            "favorita": c.receta["id"] in resultado.favoritas, "nivel": c.receta.get("nivel", 1),
            "de_la_ia": bool(c.receta.get("de_la_ia")), "pasos_de_la_ia": bool(c.receta.get("pasos_de_la_ia")),
            "porciones": c.porciones, "tiempo_minutos": c.receta["tiempo_minutos"],
            "electrodomesticos": c.receta["electrodomesticos"], "comidas": [_comida(x) for x in c.comidas],
            "ingredientes": [{"nombre": i["nombre"], "cantidad": cantidad(i["cantidad"], i["unidad"]),
                              "por_porcion": i.get("como_se_mide"), "opcional": bool(i.get("opcional"))}
                             for i in c.ingredientes],
            "pasos": c.pasos, "avisos": c.avisos,
        })

    return {
        "presupuesto": resultado.presupuesto,
        "alcanza": resultado.alcanza,
        "falta": resultado.falta,
        "mas_para_variedad": resultado.mas_para_variedad,
        "total_sin_recortes": resultado.total_sin_recortes,
        "avisos": resultado.avisos,
        "menu": menu,
        "compras": {
            "por_super": [{"supermercado": s, "items": items, "subtotal": sum(i["costo"] for i in items)}
                          for s, items in sorted(por_super.items())],
            "total": plan.total,
            "sobra": resultado.presupuesto - plan.total,
            "ya_tenes": plan.ya_tenes,
            "aviso": plan.aviso_compra,
            "fecha_desde": fechas[0] if fechas else None,
            "fecha_hasta": fechas[-1] if fechas else None,
        },
        "recortes": [{"comidas": [_comida(c) for c in x.comidas], "ahorro": x.ahorro} for x in resultado.recortes],
        "faltantes": faltantes,
        "recetas": cocciones,
        "asignacion": [{"receta_id": c.receta["id"], "comidas": [{"dia": x.dia, "comida": x.comida} for x in c.comidas]}
                       for c in plan.cocciones],
    }
