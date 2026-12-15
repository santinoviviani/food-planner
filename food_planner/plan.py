"""Arma el plan de la semana sin IA (ver SPEC.md, "Cómo se arma el plan").

Pasos: filtrar recetas, ver qué productos hay, elegir recetas (aprovechando las que rinden
dos comidas), armar la lista de compras con paquetes enteros y ajustar al presupuesto.
"""
import math
from dataclasses import dataclass, field

from .filtros import filtrar_recetas
from .formato import pesos
from .formulario import DIAS_SEMANA
from .precios.eleccion import precio_comparable
from .recetas import adaptar_receta, elegir_para_ingrediente, es_producto_seco, terminos_de_busqueda

NOMBRE_DIA = {"miercoles": "miércoles", "sabado": "sábado"}
REVISA_LA_ETIQUETA = "Revisá la etiqueta de cada producto: cada marca puede tener alérgenos distintos."


# ---------------------------------------------------------------- comidas de la semana

@dataclass(frozen=True)
class Comida:
    dia: str
    comida: str

    @property
    def indice_dia(self):
        return DIAS_SEMANA.index(self.dia)

    def __str__(self):
        return f"{NOMBRE_DIA.get(self.dia, self.dia)} ({self.comida})"


def comidas_de_la_semana(formulario):
    return [Comida(d, c) for d in formulario.dias for c in formulario.comidas]


def agrupar_de_a_dos(comidas):
    """Cocinar una vez, comer dos: agrupa las comidas de a dos, en orden."""
    return [comidas[i:i + 2] for i in range(0, len(comidas), 2)]


def puede_cubrir(receta, grupo):
    """Una receta cubre dos comidas si aguanta en la heladera los días que hay entre las dos."""
    if len(grupo) == 1:
        return True
    dias_entre = grupo[1].indice_dia - grupo[0].indice_dia
    return receta["dias_heladera"] >= max(1, dias_entre)


def porciones(receta, formulario, grupo):
    necesarias = formulario.personas * len(grupo)
    tanda = receta.get("porciones_por_tanda", 1)
    return math.ceil(necesarias / tanda) * tanda


# ---------------------------------------------------------------- precios

class Catalogo:
    """Busca los productos de cada ingrediente en los súper elegidos, guardando lo que ya buscó.

    `supermercados`: objetos con `.nombre` y `.buscar(termino)` (por ejemplo SuperVtex).
    `al_buscar`: función opcional (super, termino, productos) para guardar cada consulta.
    """

    def __init__(self, supermercados, al_buscar=None):
        self.supermercados = list(supermercados)
        self.al_buscar = al_buscar
        self._busquedas = {}
        self._opciones = {}

    def _buscar(self, supermercado, termino):
        clave = (supermercado.nombre, termino)
        if clave not in self._busquedas:
            try:
                productos = supermercado.buscar(termino)
                if self.al_buscar:
                    self.al_buscar(supermercado.nombre, termino, productos)
                self._busquedas[clave] = (productos, None)
            except Exception as error:
                self._busquedas[clave] = ([], f"no se pudo consultar {supermercado.nombre} ({error})")
        return self._busquedas[clave]

    def opciones(self, ingrediente, alergias):
        """Devuelve (productos que sirven en todos los súper, motivo si no hay ninguno)."""
        clave = (ingrediente["nombre"], "gluten" in alergias)
        if clave in self._opciones:
            return self._opciones[clave]
        opciones, errores = [], []
        for supermercado in self.supermercados:
            productos, vistos = [], set()
            for termino in terminos_de_busqueda(ingrediente, alergias):
                encontrados, error = self._buscar(supermercado, termino)
                if error:
                    errores.append(error)
                for p in encontrados:
                    if p.sku not in vistos:
                        vistos.add(p.sku)
                        productos.append(p)
            eleccion = elegir_para_ingrediente(productos, ingrediente, alergias, alternativas=None)
            if eleccion.encontrado:
                opciones += [eleccion.elegido] + eleccion.alternativas
        if opciones:
            motivo = None
        elif errores and len(errores) == len(self.supermercados) * len(terminos_de_busqueda(ingrediente, alergias)):
            motivo = "sin precio (no se pudo consultar)"
        elif "gluten" in alergias and "gluten" in ingrediente.get("trazas", []):
            motivo = "no hay versión sin TACC en el súper"
        else:
            motivo = "no está en el súper"
        self._opciones[clave] = (opciones, motivo)
        return self._opciones[clave]


def _cantidad_en_unidad_del_producto(cantidad, ingrediente, producto):
    unidad, gramos = ingrediente["unidad"], ingrediente.get("gramos_por_unidad")
    if producto.unidad == unidad:
        return cantidad
    if gramos and unidad == "un" and producto.unidad == "g":
        return cantidad * gramos
    if gramos and unidad == "g" and producto.unidad == "un":
        return cantidad / gramos
    return None


def compra_minima(ingrediente, cantidad_normal, cantidad_seco, producto):
    """(paquetes, costo, cantidad que hace falta) para comprar ese producto, o None si no sirve."""
    seco = "pasos_si_es_seco" in ingrediente and es_producto_seco(producto.nombre)
    cantidad = cantidad_seco if seco else cantidad_normal
    en_producto = _cantidad_en_unidad_del_producto(cantidad, ingrediente, producto)
    if en_producto is None or not producto.cantidad or not producto.precio:
        return None
    paquetes = max(1, math.ceil(en_producto / producto.cantidad - 1e-9))
    return paquetes, paquetes * producto.precio, cantidad


def costo_por_porcion(receta, catalogo, formulario):
    """Estimación para ordenar recetas: lo que usa una porción, al mejor precio por kilo/litro/unidad."""
    total = 0.0
    for i in receta["ingredientes"]:
        if i.get("basico") and i["nombre"] in formulario.basicos_en_casa:
            continue
        opciones, _ = catalogo.opciones(i, formulario.alergias)
        precios = [precio_comparable(p, i["unidad"], i.get("gramos_por_unidad")) for p in opciones]
        precios = [p for p in precios if p is not None]
        if precios:
            total += min(precios) * i["cantidad"] / (1000 if i["unidad"] in ("g", "ml") else 1)
    return total


# ---------------------------------------------------------------- resultado

@dataclass
class ItemCompra:
    ingrediente: str
    producto: object          # Producto
    paquetes: int
    costo: float
    cantidad_necesaria: float
    unidad: str
    recetas: list


@dataclass
class Coccion:
    receta: dict              # Receta ya adaptada (sin opcionales prohibidos o que faltan).
    comidas: list             # Comida que cubre: la primera es cuando se cocina.
    porciones: int
    ingredientes: list        # Con "cantidad" total para esas porciones.
    pasos: list
    avisos: list


@dataclass
class Plan:
    cocciones: list
    lista: list
    total: float
    ya_tenes: list            # Básicos que no se compran.
    sin_comida: list          # Comidas que quedaron sin receta.

    def comida_de(self, comida):
        for c in self.cocciones:
            if comida in c.comidas:
                return c
        return None


@dataclass
class Recorte:
    """Sacar estas comidas ahorra `ahorro`. Puede ser más de una receta cuando comparten paquetes
    (sacar una sola no ahorra nada porque el paquete se compra igual)."""
    recetas: list             # Nombres de las recetas que se sacan.
    comidas: list             # Comida que quedan sin cocinar.
    ahorro: float


@dataclass
class Resultado:
    presupuesto: float
    plan: Plan                # Siempre entra en el presupuesto.
    alcanza: bool
    total_sin_recortes: float
    recortes: list = field(default_factory=list)
    recetas_con_faltantes: list = field(default_factory=list)   # (receta, [(ingrediente, motivo)])
    descartadas: list = field(default_factory=list)             # (receta, motivo)
    avisos: list = field(default_factory=list)

    @property
    def falta(self):
        return max(0.0, self.total_sin_recortes - self.presupuesto)


# ---------------------------------------------------------------- armado

def _lista_de_compras(asignacion, catalogo, formulario):
    """Devuelve (items, total, ya_tenes, elegidos {ingrediente: Producto o None})."""
    necesidades = {}   # nombre -> [ingrediente, normal, seco, recetas]
    for receta, grupo in asignacion:
        p = porciones(receta, formulario, grupo)
        for i in receta["ingredientes"]:
            n = necesidades.setdefault(i["nombre"], [i, 0.0, 0.0, []])
            n[1] += i["cantidad"] * p
            n[2] += i.get("cantidad_si_es_seco", i["cantidad"]) * p
            if receta["nombre"] not in n[3]:
                n[3].append(receta["nombre"])

    items, ya_tenes, elegidos = [], [], {}
    for nombre, (ingrediente, normal, seco, recetas) in necesidades.items():
        if ingrediente.get("basico") and nombre in formulario.basicos_en_casa:
            ya_tenes.append(nombre)
            continue
        opciones, _ = catalogo.opciones(ingrediente, formulario.alergias)
        mejores = []
        for producto in opciones:
            compra = compra_minima(ingrediente, normal, seco, producto)
            if compra:
                paquetes, costo, cantidad = compra
                unitario = precio_comparable(producto, ingrediente["unidad"], ingrediente.get("gramos_por_unidad"))
                mejores.append((costo, unitario or 0, producto, paquetes, cantidad))
        if not mejores:
            elegidos[nombre] = None
            continue
        costo, _, producto, paquetes, cantidad = min(mejores, key=lambda m: (m[0], m[1]))
        elegidos[nombre] = producto
        items.append(ItemCompra(nombre, producto, paquetes, costo, cantidad, ingrediente["unidad"], recetas))
    return items, sum(i.costo for i in items), ya_tenes, elegidos


def _armar_plan(asignacion, catalogo, formulario, avisos_por_receta, comidas):
    items, total, ya_tenes, elegidos = _lista_de_compras(asignacion, catalogo, formulario)
    cocciones = []
    for receta, grupo in asignacion:
        adaptada = adaptar_receta(receta, elegidos)
        p = porciones(receta, formulario, grupo)
        ingredientes = [dict(i, cantidad=i["cantidad"] * p) for i in adaptada.ingredientes]
        avisos = list(avisos_por_receta.get(receta["id"], [])) + adaptada.avisos
        if len(grupo) == 2:
            avisos.append(f"Cociná para {p} porciones y guardá la mitad para {grupo[1]}.")
        cocciones.append(Coccion(receta, list(grupo), p, ingredientes, adaptada.pasos, avisos))
    cubiertas = {c for receta, grupo in asignacion for c in grupo}
    return Plan(cocciones, items, total, ya_tenes, [c for c in comidas if c not in cubiertas])


def _asignar(grupos, candidatas):
    """Elige una receta por grupo: la más barata, sin repetir mientras haya otras."""
    asignacion, usadas, anterior = [], set(), None
    pendientes = list(grupos)
    while pendientes:
        grupo = pendientes.pop(0)
        posibles = [r for r in candidatas if puede_cubrir(r, grupo)]
        if not posibles:
            if len(grupo) == 2:   # Ninguna aguanta: se cocina cada comida por separado.
                pendientes[0:0] = [[grupo[0]], [grupo[1]]]
            continue
        nuevas = [r for r in posibles if r["id"] not in usadas]
        distintas = [r for r in posibles if r["id"] != anterior]
        receta = (nuevas or distintas or posibles)[0]
        asignacion.append((receta, grupo))
        usadas.add(receta["id"])
        anterior = receta["id"]
    return asignacion


def _abaratar(asignacion, candidatas, total_de, presupuesto):
    """Mientras no alcance, cambia la receta que más baja el total por otra que pueda cubrir esas comidas.
    Para apenas entra en el presupuesto (así se cambia lo menos posible) o cuando ya no puede bajar más."""
    total = total_de(asignacion)
    while total > presupuesto:
        mejor = None
        for i, (actual, grupo) in enumerate(asignacion):
            for r in candidatas:
                cambios = []
                if r["id"] != actual["id"] and puede_cubrir(r, grupo):
                    cambios.append([(r, grupo)])
                if len(grupo) == 2:   # También se puede cocinar cada comida por separado.
                    cambios.append([(r, [grupo[0]]), (r, [grupo[1]])])
                for cambio in cambios:
                    prueba = asignacion[:i] + cambio + asignacion[i + 1:]
                    t = total_de(prueba)
                    if t < total - 0.01 and (mejor is None or t < mejor[0]):
                        mejor = (t, prueba)
        if mejor is None:
            break
        total, asignacion = mejor
    return asignacion, total


def armar_plan(recetas, formulario, catalogo):
    """Arma el plan de la semana. Devuelve un Resultado cuyo plan nunca pasa el presupuesto."""
    avisos = [REVISA_LA_ETIQUETA] if formulario.alergias or formulario.otras_alergias else []
    comidas = comidas_de_la_semana(formulario)
    aptas, descartadas = filtrar_recetas(recetas, formulario)
    avisos_por_receta = {r["id"]: a for r, a in aptas}

    # Recetas con algún producto obligatorio que no está: no se eligen solas, se pregunta.
    candidatas, con_faltantes = [], []
    for receta, _ in aptas:
        faltan = []
        for i in receta["ingredientes"]:
            if i.get("opcional") or (i.get("basico") and i["nombre"] in formulario.basicos_en_casa):
                continue
            opciones, motivo = catalogo.opciones(i, formulario.alergias)
            if not opciones:
                faltan.append((i["nombre"], motivo))
        if faltan:
            con_faltantes.append((receta, faltan))
        else:
            candidatas.append(receta)

    costos = {r["id"]: costo_por_porcion(r, catalogo, formulario) for r in candidatas}
    candidatas.sort(key=lambda r: (costos[r["id"]], r["id"]))

    def total_de(asignacion):
        return _lista_de_compras(asignacion, catalogo, formulario)[1]

    if not candidatas:
        avisos.append("No hay recetas que cumplan con todo lo que elegiste y tengan todos sus productos en el súper.")
        plan = Plan([], [], 0.0, [], comidas)
        return Resultado(formulario.presupuesto, plan, True, 0.0, [], con_faltantes, descartadas, avisos)

    asignacion = _asignar(agrupar_de_a_dos(comidas), candidatas)
    asignacion, total = _abaratar(asignacion, candidatas, total_de, formulario.presupuesto)
    total_sin_recortes = total

    # Si igual no alcanza, se proponen recortes: sacar las comidas que más ahorran hasta entrar.
    recortes, pendientes, ahorro_pendiente = [], [], 0.0
    while total > formulario.presupuesto and asignacion:
        opciones = []
        for i, (receta, grupo) in enumerate(asignacion):
            resto = asignacion[:i] + asignacion[i + 1:]
            # Si ninguna ahorra por sí sola, se saca primero la que más gasta. Si empatan,
            # la más tarde en la semana, para que el principio de la semana quede cubierto.
            estimado = costos[receta["id"]] * porciones(receta, formulario, grupo)
            opciones.append((round(total - total_de(resto), 2), estimado, i, resto))
        ahorro, _, i, resto = max(opciones, key=lambda o: o[:3])
        pendientes.append(asignacion[i])
        ahorro_pendiente += ahorro
        asignacion, total = resto, total_de(resto)
        if ahorro_pendiente > 0.01:
            recortes.append(Recorte([r["nombre"] for r, _ in pendientes],
                                    [c for _, grupo in pendientes for c in grupo], ahorro_pendiente))
            pendientes, ahorro_pendiente = [], 0.0

    plan = _armar_plan(asignacion, catalogo, formulario, avisos_por_receta, comidas)
    assert plan.total <= formulario.presupuesto + 1e-6
    alcanza = not recortes
    if not alcanza:
        avisos.append(f"Con {pesos(formulario.presupuesto)} no alcanza para toda la semana: faltan "
                      f"{pesos(total_sin_recortes - formulario.presupuesto)}. Abajo están los recortes que proponemos.")
    return Resultado(formulario.presupuesto, plan, alcanza, total_sin_recortes, recortes, con_faltantes,
                     descartadas, avisos)
