"""Arma el plan de la semana sin IA (ver SPEC.md, "Cómo se arma el plan").

Pasos: filtrar recetas, ver qué productos hay, elegir recetas (aprovechando las que rinden
dos comidas), armar la lista de compras con paquetes enteros y ajustar al presupuesto.
"""
import math
import random
import time
from dataclasses import dataclass, field

from .filtros import filtrar_recetas, menciona
from .formato import pesos
from .formulario import COMIDAS, DIAS_SEMANA, separar_cosas
from .precios.eleccion import precio_comparable
from .recetas import adaptar_receta, elegir_para_ingrediente, es_producto_seco, guarnicion, proteina, terminos_de_busqueda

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
    """Cocinar una vez, comer dos: lo que sobra se come en la misma comida (almuerzo o cena) del
    siguiente día elegido, nunca el mismo día. Devuelve los grupos ordenados por cuándo se cocinan."""
    grupos = []
    for tipo in COMIDAS:
        de_ese_tipo = [c for c in comidas if c.comida == tipo]
        grupos += [de_ese_tipo[i:i + 2] for i in range(0, len(de_ese_tipo), 2)]
    return sorted(grupos, key=lambda g: (g[0].indice_dia, COMIDAS.index(g[0].comida)))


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

MAXIMO_POR_RECETA = 2        # Veces que se puede cocinar la misma receta en la semana.
UMBRAL_PARA_DIVIDIR = 3000   # La compra se divide entre súper solo si ahorra más que esto.


@dataclass
class ItemCompra:
    ingrediente: str
    producto: object          # Producto
    paquetes: int
    costo: float
    cantidad_necesaria: float
    unidad: str
    recetas: list
    alternativas: list = field(default_factory=list)   # [(producto, paquetes, costo)], 1 o 2 del mismo súper.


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
    aviso_compra: str = None  # Por ejemplo "Si también vas a Día ahorrás $1.200."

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
    comidas: list             # Comidas que quedan sin cocinar.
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
    favoritas: set = field(default_factory=set)                 # Ids de recetas que son favoritas.
    mas_para_variedad: float = None   # Cuánta plata más haría falta para no pasar el límite de variedad.

    @property
    def falta(self):
        return max(0.0, self.total_sin_recortes - self.presupuesto)


# ---------------------------------------------------------------- lista de compras

@dataclass
class ListaDeCompras:
    items: list
    total: float
    ya_tenes: list
    elegidos: dict            # {ingrediente: Producto o None}
    aviso: str = None


def _mejor_por_super(ingrediente, normal, seco, opciones):
    """{súper: (costo, producto, paquetes, cantidad, precio comparable, alternativas)} con la compra más
    barata de cada súper. Las alternativas son las 2 compras que siguen en ese súper: [(producto, paquetes, costo)]."""
    por_super = {}
    for producto in opciones:
        compra = compra_minima(ingrediente, normal, seco, producto)
        if not compra:
            continue
        paquetes, costo, cantidad = compra
        unitario = precio_comparable(producto, ingrediente["unidad"], ingrediente.get("gramos_por_unidad")) or 0
        por_super.setdefault(producto.supermercado, []).append((costo, unitario, producto, paquetes, cantidad))
    mejores = {}
    for supermercado, compras in por_super.items():
        compras.sort(key=lambda c: (c[0], c[1]))
        costo, unitario, producto, paquetes, cantidad = compras[0]
        alternativas = [(p, n, c) for c, _, p, n, _ in compras[1:3]]
        mejores[supermercado] = (costo, producto, paquetes, cantidad, unitario, alternativas)
    return mejores


def _lista_de_compras(asignacion, catalogo, formulario):
    necesidades = {}   # nombre -> [ingrediente, normal, seco, recetas]
    for receta, grupo in asignacion:
        p = porciones(receta, formulario, grupo)
        for i in receta["ingredientes"]:
            n = necesidades.setdefault(i["nombre"], [i, 0.0, 0.0, []])
            n[1] += i["cantidad"] * p
            n[2] += i.get("cantidad_si_es_seco", i["cantidad"]) * p
            if receta["nombre"] not in n[3]:
                n[3].append(receta["nombre"])

    ya_tenes, elegidos, a_comprar = [], {}, {}
    for nombre, (ingrediente, normal, seco, recetas) in necesidades.items():
        if ingrediente.get("basico") and nombre in formulario.basicos_en_casa:
            ya_tenes.append(nombre)
            continue
        clave = (nombre, round(normal, 6), round(seco, 6), "gluten" in formulario.alergias)
        cache = catalogo.__dict__.setdefault("_compras", {})
        if clave not in cache:
            opciones, _ = catalogo.opciones(ingrediente, formulario.alergias)
            cache[clave] = _mejor_por_super(ingrediente, normal, seco, opciones)
        mejores = cache[clave]
        if mejores:
            a_comprar[nombre] = (ingrediente, recetas, mejores)
        else:
            elegidos[nombre] = None

    def elegir(nombre, supermercado=None):
        mejores = a_comprar[nombre][2]
        if supermercado is None:
            return min(mejores.values(), key=lambda m: (m[0], m[4]))
        return mejores[supermercado]

    # Todo en un solo súper (el más barato en total), salvo que dividir ahorre más que el umbral.
    nombres_supers = [s.nombre for s in catalogo.supermercados]
    dividido = sum(elegir(n)[0] for n in a_comprar)
    en_uno = {s: sum(elegir(n, s)[0] for n in a_comprar) for s in nombres_supers
              if all(s in a_comprar[n][2] for n in a_comprar)}
    aviso = None
    if en_uno:
        principal = min(en_uno, key=lambda s: (en_uno[s], nombres_supers.index(s)))
        ahorro = en_uno[principal] - dividido
        if ahorro > UMBRAL_PARA_DIVIDIR:
            supermercado = None
            otros = sorted({elegir(n)[1].supermercado for n in a_comprar} - {principal})
            todos = sorted({elegir(n)[1].supermercado for n in a_comprar})
            aviso = (f"Dividimos la compra entre {' y '.join(todos)} porque ahorrás {pesos(ahorro)} "
                     f"frente a comprar todo en {principal}.")
        else:
            supermercado = principal
            if ahorro > 0.5:
                otros = sorted({elegir(n)[1].supermercado for n in a_comprar} - {principal})
                aviso = f"Si también vas a {' y '.join(otros)} ahorrás {pesos(ahorro)}."
    else:
        supermercado = None
        if a_comprar and len(nombres_supers) > 1:
            aviso = "Ningún súper tiene todo, así que la compra se divide."

    items = []
    for nombre, (ingrediente, recetas, _) in a_comprar.items():
        costo, producto, paquetes, cantidad, _, alternativas = elegir(nombre, supermercado)
        elegidos[nombre] = producto
        items.append(ItemCompra(nombre, producto, paquetes, costo, cantidad, ingrediente["unidad"], recetas,
                                alternativas))
    return ListaDeCompras(items, sum(i.costo for i in items), ya_tenes, elegidos, aviso)


# ---------------------------------------------------------------- armado

def _armar_plan(asignacion, catalogo, formulario, avisos_por_receta, comidas):
    lista = _lista_de_compras(asignacion, catalogo, formulario)
    cocciones = []
    for receta, grupo in asignacion:
        adaptada = adaptar_receta(receta, lista.elegidos)
        p = porciones(receta, formulario, grupo)
        ingredientes = [dict(i, cantidad=i["cantidad"] * p) for i in adaptada.ingredientes]
        avisos = list(avisos_por_receta.get(receta["id"], [])) + adaptada.avisos
        if receta.get("aviso_reemplazo"):
            avisos.insert(0, receta["aviso_reemplazo"])
        if len(grupo) == 2:
            avisos.append(f"Cociná para {p} porciones y guardá la mitad para {grupo[1]}.")
        cocciones.append(Coccion(receta, list(grupo), p, ingredientes, adaptada.pasos, avisos))
    cubiertas = {c for receta, grupo in asignacion for c in grupo}
    return Plan(cocciones, lista.items, lista.total, lista.ya_tenes,
                [c for c in comidas if c not in cubiertas], lista.aviso)


def _veces(asignacion):
    veces = {}
    for receta, _ in asignacion:
        veces[receta["id"]] = veces.get(receta["id"], 0) + 1
    return veces


def _mismo_dia(receta, grupo, asignacion):
    """True si la receta ya se come alguno de los días de `grupo` (en otra comida de ese día)."""
    dias = {c.dia for c in grupo}
    return any(r["id"] == receta["id"] and dias & {c.dia for c in g} for r, g in asignacion)


def _valida(asignacion):
    """Nunca más de MAXIMO_POR_RECETA veces la misma receta, ni la misma receta dos veces el mismo día."""
    if asignacion and max(_veces(asignacion).values()) > MAXIMO_POR_RECETA:
        return False
    vistas = set()
    for receta, grupo in asignacion:
        for c in grupo:
            if (receta["id"], c.dia) in vistas:
                return False
            vistas.add((receta["id"], c.dia))
    return True


def _asignar(grupos, candidatas):
    """Elige una receta por grupo: la más barata, sin repetir mientras haya otras,
    nunca más de MAXIMO_POR_RECETA veces la misma ni la misma dos veces el mismo día."""
    asignacion, veces, anterior = [], {}, None
    pendientes = list(grupos)
    while pendientes:
        grupo = pendientes.pop(0)
        posibles = [r for r in candidatas if puede_cubrir(r, grupo) and veces.get(r["id"], 0) < MAXIMO_POR_RECETA
                    and not _mismo_dia(r, grupo, asignacion)]
        if not posibles:
            if len(grupo) == 2:   # Se prueba cocinar cada comida por separado.
                pendientes[0:0] = [[grupo[0]], [grupo[1]]]
            continue              # Si no, esa comida queda sin receta.
        nuevas = [r for r in posibles if r["id"] not in veces]
        distintas = [r for r in posibles if r["id"] != anterior]
        receta = (nuevas or distintas or posibles)[0]
        asignacion.append((receta, grupo))
        veces[receta["id"]] = veces.get(receta["id"], 0) + 1
        anterior = receta["id"]
    return asignacion


def _abaratar(asignacion, candidatas, total_de, presupuesto):
    """Mientras no alcance, cambia la receta que más baja el total por otra que pueda cubrir esas comidas
    (sin pasar de MAXIMO_POR_RECETA veces la misma). Para apenas entra en el presupuesto o cuando
    ya no puede bajar más."""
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
                    if not _valida(prueba):
                        continue
                    t = total_de(prueba)
                    if t < total - 0.01 and (mejor is None or t < mejor[0]):
                        mejor = (t, prueba)
        if mejor is None:
            break
        total, asignacion = mejor
    return asignacion, total


def recetas_favoritas(recetas, favoritos):
    """{favorito: ids de las recetas que lo mencionan en el nombre o en un ingrediente}."""
    def ids(f):
        return {r["id"] for r in recetas if _receta_menciona(r, f)}
    favoritas = {}
    for f in favoritos:
        partes = [f] if ids(f) else separar_cosas([f])   # "milanesa y pizza" son dos; "jamón y queso", uno.
        favoritas.update({parte: ids(parte) for parte in partes or [f]})
    return favoritas


def _receta_menciona(receta, cosa):
    return menciona(receta["nombre"], cosa) or any(menciona(i["nombre"], cosa) for i in receta["ingredientes"])


def popularidad(receta, fit=False):
    """Popularidad de 1 a 3. Si el usuario pidió fit, las recetas fit poco comunes cuentan como 2."""
    valor = receta.get("popularidad", 2)
    return 2 if fit and receta.get("fit") and valor < 2 else valor


MAXIMO_POR_PROTEINA_O_GUARNICION = 2   # Comidas por semana, si se puede.


def variedad(asignacion):
    """(cuánto se pasa del límite de 2 comidas por proteína y por guarnición, tipos distintos)."""
    veces = {}
    for receta, grupo in asignacion:
        for tipo in (("proteina", proteina(receta)), ("guarnicion", guarnicion(receta))):
            if tipo[1] is not None:
                veces[tipo] = veces.get(tipo, 0) + len(grupo)
    exceso = sum(max(0, n - MAXIMO_POR_PROTEINA_O_GUARNICION) for n in veces.values())
    return exceso, len(veces)


def puntaje(asignacion, favoritas_por_favorito, fit=False):
    """Qué tan bueno es un plan, sin contar la plata (más es mejor, en este orden):
    favoritos incluidos; menos comidas de popularidad 1 (la popularidad es un filtro); menos exceso de
    proteína o guarnición repetida; más proteínas y guarniciones distintas; más recetas distintas; nivel;
    y, si todo lo demás empata, popularidad 3 antes que 2. Nivel y popularidad suman por cada comida."""
    ids = {r["id"] for r, _ in asignacion}
    favoritos = sum(1 for ids_favorito in favoritas_por_favorito.values() if ids_favorito & ids)
    poco_comunes = sum(len(g) for r, g in asignacion if popularidad(r, fit) < 2)
    exceso, tipos = variedad(asignacion)
    nivel = sum(r.get("nivel", 1) * len(g) for r, g in asignacion)
    populares = sum(popularidad(r, fit) * len(g) for r, g in asignacion)
    return favoritos, -poco_comunes, -exceso, tipos, len(ids), nivel, populares


def _mejorar(asignacion, candidatas, total_de, presupuesto, puntaje_de):
    """El presupuesto es un tope: mientras sobre plata, cambia recetas de a una quedándose con el
    mejor cambio (ver `puntaje`; a igual puntaje, el más barato)."""
    total = total_de(asignacion)
    actual = (puntaje_de(asignacion), -total)
    while True:
        mejor = None
        for i, (anterior, grupo) in enumerate(asignacion):
            for r in candidatas:
                if r["id"] == anterior["id"] or not puede_cubrir(r, grupo):
                    continue
                prueba = asignacion[:i] + [(r, grupo)] + asignacion[i + 1:]
                p = puntaje_de(prueba)
                if p < actual[0] or not _valida(prueba):
                    continue
                t = total_de(prueba)
                clave = (p, -t)
                if t <= presupuesto + 1e-6 and clave > actual and (mejor is None or clave > mejor[0]):
                    mejor = (clave, prueba, t)
        if mejor is None:
            return asignacion, total
        actual, asignacion, total = mejor


# Búsqueda con cambios de varias recetas a la vez (ver SPEC.md, punto 5).
INTENTOS_DE_BUSQUEDA = 40
SEGUNDOS_DE_BUSQUEDA = 2.0


def _buscar(asignacion, candidatas, total_de, presupuesto, puntaje_de, segundos=SEGUNDOS_DE_BUSQUEDA):
    """Mejora de a una (`_mejorar`) y después prueba cambiar 2, 3 o 4 recetas juntas al azar (con semilla
    fija, para que dé siempre lo mismo) y vuelve a mejorar desde ahí. Devuelve el mejor plan encontrado."""
    mejor, total = _mejorar(asignacion, candidatas, total_de, presupuesto, puntaje_de)
    if len(mejor) < 2:
        return mejor, total
    clave = (puntaje_de(mejor), -total)
    azar, fin = random.Random(0), time.monotonic() + segundos
    for _ in range(INTENTOS_DE_BUSQUEDA):
        if time.monotonic() > fin:
            break
        prueba = list(mejor)
        for i in azar.sample(range(len(prueba)), min(len(prueba), azar.choice((2, 3, 4)))):
            grupo = prueba[i][1]
            opciones = [r for r in candidatas if puede_cubrir(r, grupo)]
            if opciones:
                prueba[i] = (azar.choice(opciones), grupo)
        if not _valida(prueba):
            continue
        prueba, t = _abaratar(prueba, candidatas, total_de, presupuesto)
        if t > presupuesto + 1e-6:
            continue
        prueba, t = _mejorar(prueba, candidatas, total_de, presupuesto, puntaje_de)
        nueva = (puntaje_de(prueba), -t)
        if nueva > clave:
            mejor, total, clave = prueba, t, nueva
    return mejor, total


def _mas_para_variedad(asignacion, candidatas, total_de, presupuesto, puntaje_de):
    """Si el plan se pasa del límite de variedad: (plata que faltaría, plan más barato que no se pasa), con
    los mismos favoritos y sin sumar recetas de popularidad 1. (None, None) si ni con más plata se puede."""
    def sin_pasarse(a):   # (favoritos, -comidas de popularidad 1, -exceso de variedad)
        return puntaje_de(a)[:3]
    plan, total = _buscar(asignacion, candidatas, total_de, math.inf, sin_pasarse)
    if variedad(plan)[0] > 0 or sin_pasarse(plan)[:2] < puntaje_de(asignacion)[:2]:
        return None, None
    return total - presupuesto, plan


def _aviso_favorito(favorito, ids, en_plan, candidatas, con_faltantes, descartadas):
    if ids & en_plan:
        return None
    if any(r["id"] in ids for r in candidatas):
        return f"Tu favorito \"{favorito}\" no entró en el presupuesto."
    if any(r["id"] in ids for r, _ in con_faltantes):
        return f"A tu favorito \"{favorito}\" le falta un producto en el súper: mirá las preguntas de abajo."
    motivos = [m for r, m in descartadas if r["id"] in ids]
    if motivos:
        return f"Tu favorito \"{favorito}\" no entra: {motivos[0]}."
    return f"Todavía no tenemos recetas con \"{favorito}\"."


class _Armado:
    """Lo que comparten armar el plan y cambiar una receta: filtros, faltantes, precios y puntaje."""

    def __init__(self, recetas, formulario, catalogo):
        self.formulario, self.catalogo = formulario, catalogo
        self.avisos = [REVISA_LA_ETIQUETA] if formulario.alergias or formulario.otras_alergias else []
        for cosa in formulario.no_le_gusta + formulario.otras_alergias:
            if not any(_receta_menciona(r, cosa) for r in recetas):
                self.avisos.append(f"Ninguna receta nombra \"{cosa}\", así que no sacamos nada por eso. "
                                   "Si esperabas otra cosa, fijate cómo está escrito.")
        self.comidas = comidas_de_la_semana(formulario)
        aptas, self.descartadas = filtrar_recetas(recetas, formulario)
        self.avisos_por_receta = {r["id"]: a for r, a in aptas}

        # Recetas con algún producto obligatorio que no está: no se eligen solas, se pregunta.
        self.candidatas, self.con_faltantes = [], []
        for receta, _ in aptas:
            faltan = []
            for i in receta["ingredientes"]:
                if i.get("opcional") or (i.get("basico") and i["nombre"] in formulario.basicos_en_casa):
                    continue
                opciones, motivo = catalogo.opciones(i, formulario.alergias)
                if not opciones:
                    faltan.append((i["nombre"], motivo))
            if faltan:
                self.con_faltantes.append((receta, faltan))
            else:
                self.candidatas.append(receta)
        costos = {r["id"]: costo_por_porcion(r, catalogo, formulario) for r in self.candidatas}
        self.candidatas.sort(key=lambda r: (costos[r["id"]], r["id"]))

        self.favoritas_por_favorito = recetas_favoritas(recetas, formulario.favoritos)
        self.favoritas = set().union(*self.favoritas_por_favorito.values()) if formulario.favoritos else set()

    def total_de(self, asignacion):
        return _lista_de_compras(asignacion, self.catalogo, self.formulario).total

    def puntaje_de(self, asignacion):
        return puntaje(asignacion, self.favoritas_por_favorito, self.formulario.fit)

    def resultado(self, asignacion, alcanza=True, total_sin_recortes=None, recortes=(), avisos=(),
                  mas_para_variedad=None):
        plan = _armar_plan(asignacion, self.catalogo, self.formulario, self.avisos_por_receta, self.comidas)
        assert plan.total <= self.formulario.presupuesto + 1e-6
        todos = list(self.avisos) + list(avisos)
        en_plan = {r["id"] for r, _ in asignacion}
        for favorito, ids in self.favoritas_por_favorito.items():
            aviso = _aviso_favorito(favorito, ids, en_plan, self.candidatas, self.con_faltantes, self.descartadas)
            if aviso:
                todos.append(aviso)
        total = plan.total if total_sin_recortes is None else total_sin_recortes
        return Resultado(self.formulario.presupuesto, plan, alcanza, total, list(recortes), self.con_faltantes,
                         self.descartadas, todos, self.favoritas, mas_para_variedad)


class SinOtraReceta(ValueError):
    """Al tocar "cambiar" no hay otra receta válida que entre en el presupuesto."""


def cambiar_receta(recetas, formulario, catalogo, asignacion, indice, descartar=()):
    """Botón "cambiar" (ver SPEC.md, "Interfaz web"): reemplaza la receta de la cocción `indice` por la mejor
    otra receta válida que entre en el presupuesto, sin tocar las demás.

    `asignacion`: [(id de receta, [Comida, ...]), ...] como está el plan ahora.
    `descartar`: ids que el usuario ya cambió en esa comida (no vuelven a salir).
    Tira SinOtraReceta si no hay ninguna, o ValueError si la asignación no es válida.
    """
    armado = _Armado(recetas, formulario, catalogo)
    por_id = {r["id"]: r for r in armado.candidatas}
    try:
        actual = [(por_id[receta_id], list(grupo)) for receta_id, grupo in asignacion]
    except KeyError as error:
        raise ValueError(f"La receta {error} ya no se puede elegir. Volvé a armar el plan.") from None
    if not 0 <= indice < len(actual):
        raise ValueError("No encuentro esa comida en el plan. Volvé a armar el plan.")
    anterior, grupo = actual[indice]
    afuera = set(descartar) | {anterior["id"]}
    mejor = None
    for r in armado.candidatas:
        if r["id"] in afuera or not puede_cubrir(r, grupo):
            continue
        prueba = actual[:indice] + [(r, grupo)] + actual[indice + 1:]
        if not _valida(prueba):
            continue
        t = armado.total_de(prueba)
        if t > formulario.presupuesto + 1e-6:
            continue
        clave = (armado.puntaje_de(prueba), -t)
        if mejor is None or clave > mejor[0]:
            mejor = (clave, prueba)
    if mejor is None:
        cuando = " y ".join(str(c) for c in grupo)
        raise SinOtraReceta(f"No hay otra receta para {cuando} que entre en el presupuesto. La dejamos como estaba.")
    return armado.resultado(mejor[1])


def armar_plan(recetas, formulario, catalogo):
    """Arma el plan de la semana. Devuelve un Resultado cuyo plan nunca pasa el presupuesto."""
    armado = _Armado(recetas, formulario, catalogo)
    avisos, comidas = [], armado.comidas
    candidatas, con_faltantes, descartadas = armado.candidatas, armado.con_faltantes, armado.descartadas
    total_de, puntaje_de = armado.total_de, armado.puntaje_de

    if not candidatas:
        avisos = armado.avisos + [
            "No hay recetas que cumplan con todo lo que elegiste y tengan todos sus productos en el súper."]
        plan = Plan([], [], 0.0, [], comidas)
        return Resultado(formulario.presupuesto, plan, True, 0.0, [], con_faltantes, descartadas, avisos,
                         armado.favoritas)

    def mejor_para(primeras):
        """El plan más barato posible para las primeras comidas de la semana."""
        asignacion = _asignar(agrupar_de_a_dos(primeras), candidatas)
        return _abaratar(asignacion, candidatas, total_de, formulario.presupuesto)

    asignacion, total = mejor_para(comidas)
    if sum(len(g) for _, g in asignacion) < len(comidas):
        avisos.append(f"No hay suficientes recetas distintas para todas las comidas (cada receta se cocina "
                      f"como máximo {MAXIMO_POR_RECETA} veces por semana).")
    total_sin_recortes = total

    # Si igual no alcanza, se recorta desde el final de la semana: se arma el mejor plan para
    # las primeras comidas, sacando de a una desde la última, hasta que entra. Nunca quedan huecos.
    recortes = []
    if total > formulario.presupuesto:
        completa = asignacion
        for cuantas in range(len(comidas) - 1, -1, -1):
            asignacion, total = mejor_para(comidas[:cuantas]) if cuantas else ([], 0.0)
            if total <= formulario.presupuesto:
                break
        sacadas = comidas[cuantas:]
        recetas_sacadas = []
        for receta, grupo in completa:
            if any(c in sacadas for c in grupo) and receta["nombre"] not in recetas_sacadas:
                recetas_sacadas.append(receta["nombre"])
        recortes.append(Recorte(recetas_sacadas, sacadas, total_sin_recortes - total))

    # El presupuesto es un tope: con la plata que sobra, el plan mejora.
    asignacion, total = _buscar(asignacion, candidatas, total_de, formulario.presupuesto, puntaje_de)

    alcanza = not recortes
    mas = None
    if not alcanza:
        avisos.append(f"Con {pesos(formulario.presupuesto)} no alcanza para toda la semana: faltan "
                      f"{pesos(total_sin_recortes - formulario.presupuesto)}. Abajo están los recortes que proponemos.")
    elif variedad(asignacion)[0] > 0:
        mas, sin_pasarse = _mas_para_variedad(asignacion, candidatas, total_de, formulario.presupuesto, puntaje_de)
        if mas is not None and mas <= 0:
            # Había un plan sin pasarse del límite dentro del presupuesto: se mejora desde ahí.
            otra, t = _mejorar(sin_pasarse, candidatas, total_de, formulario.presupuesto, puntaje_de)
            if (puntaje_de(otra), -t) > (puntaje_de(asignacion), -total):
                asignacion, total = otra, t
            mas = None
        elif mas is not None:
            mas = math.ceil(mas / 1000) * 1000
            avisos.append(f"Con {pesos(mas)} más, el plan no repite ninguna proteína ni guarnición más de "
                          f"{MAXIMO_POR_PROTEINA_O_GUARNICION} veces por semana.")
    return armado.resultado(asignacion, alcanza, total_sin_recortes, recortes, avisos, mas)
