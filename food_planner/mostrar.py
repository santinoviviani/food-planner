"""Muestra un Resultado como texto (la interfaz web viene después)."""
from datetime import datetime

from .formato import pesos


def numero(valor):
    texto = f"{valor:.2f}".rstrip("0").rstrip(".")
    return texto.replace(".", ",")


def cantidad(valor, unidad):
    if unidad == "un":
        return f"{numero(valor)} {'unidad' if valor == 1 else 'unidades'}"
    return f"{numero(round(valor))} {unidad}"


def fecha(iso):
    return datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M")


def texto_resultado(r):
    lineas = []
    plan = r.plan
    for aviso in r.avisos:
        lineas.append(f"⚠ {aviso}")
    if r.avisos:
        lineas.append("")

    lineas.append("MENÚ DE LA SEMANA")
    comidas = [c for coccion in plan.cocciones for c in coccion.comidas] + plan.sin_comida
    for comida in sorted(comidas, key=lambda c: (c.indice_dia, c.comida != "almuerzo")):
        coccion = plan.comida_de(comida)
        if coccion is None:
            lineas.append(f"  {comida}: (sin receta)")
        elif coccion.comidas[0] == comida:
            lineas.append(f"  {comida}: {coccion.receta['nombre']} (se cocina)")
        else:
            lineas.append(f"  {comida}: {coccion.receta['nombre']} (lo que sobró de {coccion.comidas[0]})")

    lineas += ["", "LISTA DE COMPRAS"]
    for supermercado in sorted({i.producto.supermercado for i in plan.lista}):
        lineas.append(f"  {supermercado}:")
        for i in [i for i in plan.lista if i.producto.supermercado == supermercado]:
            p = i.producto
            oferta = f" (oferta, antes {pesos(p.precio_lista)})" if p.en_oferta else ""
            lineas.append(f"    {i.paquetes} × {p.nombre} — {pesos(p.precio)} c/u{oferta} = {pesos(i.costo)}")
            lineas.append(f"        para {i.ingrediente}: necesitás {cantidad(i.cantidad_necesaria, i.unidad)}"
                          f" · precio del {fecha(p.fecha_consulta)}, {p.zona}")
    if plan.ya_tenes:
        lineas.append(f"  Ya tenés en casa: {', '.join(plan.ya_tenes)}")
    lineas.append(f"  TOTAL: {pesos(plan.total)} de {pesos(r.presupuesto)} (te sobran {pesos(r.presupuesto - plan.total)})")
    if plan.aviso_compra:
        lineas.append(f"  {plan.aviso_compra}")

    if r.recortes:
        lineas += ["", f"NO ALCANZA: faltan {pesos(r.falta)} para la semana completa ({pesos(r.total_sin_recortes)})."]
        lineas.append("Para entrar en el presupuesto, proponemos sacar los últimos días:")
        for x in r.recortes:
            lineas.append(f"  - {', '.join(map(str, x.comidas))}: el resto de la semana se reorganiza y ahorrás {pesos(x.ahorro)}")

    if r.recetas_con_faltantes:
        lineas += ["", "RECETAS QUE NO ENTRARON PORQUE FALTA ALGO (¿querés buscarlo en otro súper, reemplazarlo o dejarla afuera?):"]
        for receta, faltan in r.recetas_con_faltantes:
            lineas.append(f"  - {receta['nombre']}: " + "; ".join(f"{n} ({m})" for n, m in faltan))

    lineas += ["", "RECETAS"]
    for c in plan.cocciones:
        lineas.append(f"\n  {c.receta['nombre'].upper()} — {c.porciones} {'porción' if c.porciones == 1 else 'porciones'}, {c.receta['tiempo_minutos']} minutos")
        lineas.append(f"  Para: {', '.join(map(str, c.comidas))}")
        for aviso in c.avisos:
            lineas.append(f"  ⚠ {aviso}")
        lineas.append("  Ingredientes:")
        for i in c.ingredientes:
            lineas.append(f"    - {i['nombre']}: {cantidad(i['cantidad'], i['unidad'])}")
        lineas.append("  Paso a paso:")
        for n, paso in enumerate(c.pasos, 1):
            lineas.append(f"    {n}. {paso}")
    return "\n".join(lineas)
