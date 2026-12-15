import unittest

from food_planner.formulario import Formulario
from food_planner.plan import REVISA_LA_ETIQUETA, Catalogo, Comida, armar_plan
from food_planner.precios import Producto


def producto(nombre, precio, cantidad, unidad="g", supermercado="Carrefour", sin_tacc=False):
    return Producto(supermercado, f"{supermercado}-{nombre}", nombre, precio, precio, cantidad, unidad, True,
                    "2026-12-14T21:00:00-03:00", "Palermo (CP 1425)", sin_tacc=sin_tacc)


class SuperFalso:
    def __init__(self, nombre, productos_por_termino, falla=False):
        self.nombre = nombre
        self.productos = productos_por_termino
        self.falla = falla
        self.busquedas = 0

    def buscar(self, termino):
        self.busquedas += 1
        if self.falla:
            raise OSError("sin conexión")
        return list(self.productos.get(termino, []))


def ing(nombre, cantidad, unidad="g", **extra):
    return dict({"nombre": nombre, "busqueda": nombre, "cantidad": cantidad, "unidad": unidad, "alergenos": []}, **extra)


def receta(id, ingredientes, dias_heladera=2, **extra):
    return dict({"id": id, "nombre": id.capitalize(), "comidas": ["almuerzo", "cena"], "electrodomesticos": ["hornalla"],
                 "fit": False, "tiempo_minutos": 20, "dias_heladera": dias_heladera,
                 "ingredientes": ingredientes, "pasos": ["Cocinar."]}, **extra)


def formulario(**kwargs):
    base = dict(presupuesto=100000, dias=["lunes", "martes"], comidas=["cena"], electrodomesticos={"hornalla"})
    base.update(kwargs)
    return Formulario(**base)


PRODUCTOS = {
    "arroz": [producto("Arroz 1 kg", 1000, 1000)],
    "fideos": [producto("Fideos 500 g", 800, 500)],
    "huevos": [producto("Huevos 30 un", 6000, 30, "un"), producto("Huevos 6 un", 1500, 6, "un")],
    "lentejas": [producto("Lentejas 400 g", 1600, 400)],
    "aceite": [producto("Aceite 1,5 l", 4000, 1500, "ml")],
    "carne": [producto("Carne 1 kg", 9000, 1000)],
}


def catalogo(*supers):
    return Catalogo(supers or [SuperFalso("Carrefour", PRODUCTOS)])


ARROZ = receta("arroz", [ing("arroz", 100)])
FIDEOS = receta("fideos", [ing("fideos", 100)])


class TestAprovechar(unittest.TestCase):
    def test_una_coccion_cubre_dos_comidas(self):
        r = armar_plan([ARROZ], formulario(), catalogo())
        self.assertEqual(len(r.plan.cocciones), 1)
        coccion = r.plan.cocciones[0]
        self.assertEqual(coccion.comidas, [Comida("lunes", "cena"), Comida("martes", "cena")])
        self.assertEqual(coccion.porciones, 2)
        self.assertEqual(coccion.ingredientes[0]["cantidad"], 200)

    def test_si_no_aguanta_se_cocina_cada_dia(self):
        r = armar_plan([receta("omelette", [ing("huevos", 2, "un")], dias_heladera=0)], formulario(), catalogo())
        self.assertEqual([len(c.comidas) for c in r.plan.cocciones], [1, 1])

    def test_dias_salteados_necesitan_que_aguante_mas(self):
        f = formulario(dias=["lunes", "miercoles"])
        r = armar_plan([receta("arroz", [ing("arroz", 100)], dias_heladera=1)], f, catalogo())
        self.assertEqual(len(r.plan.cocciones), 2)
        r = armar_plan([receta("arroz", [ing("arroz", 100)], dias_heladera=2)], f, catalogo())
        self.assertEqual(len(r.plan.cocciones), 1)

    def test_por_tanda_se_redondea(self):
        tarta = receta("tarta", [ing("huevos", 0.75, "un")], porciones_por_tanda=4)
        r = armar_plan([tarta], formulario(), catalogo())
        self.assertEqual(r.plan.cocciones[0].porciones, 4)
        self.assertEqual(r.plan.cocciones[0].ingredientes[0]["cantidad"], 3)

    def test_no_repite_si_hay_otras(self):
        f = formulario(dias=["lunes", "martes", "miercoles", "jueves"])
        r = armar_plan([ARROZ, FIDEOS], f, catalogo())
        self.assertEqual(sorted(c.receta["id"] for c in r.plan.cocciones), ["arroz", "fideos"])
        self.assertEqual(r.plan.sin_comida, [])

    def test_varias_personas(self):
        r = armar_plan([ARROZ], formulario(personas=3), catalogo())
        self.assertEqual(r.plan.cocciones[0].porciones, 6)


class TestListaDeCompras(unittest.TestCase):
    def test_paquetes_enteros_y_el_mas_barato_en_total(self):
        # 2 porciones x 2 huevos = 4 huevos: conviene el de 6 ($1.500) y no el de 30 ($6.000).
        r = armar_plan([receta("revuelto", [ing("huevos", 2, "un")])], formulario(), catalogo())
        item = r.plan.lista[0]
        self.assertEqual((item.producto.nombre, item.paquetes, item.costo), ("Huevos 6 un", 1, 1500))
        # 4 personas: 16 huevos. 3 de 6 = $4.500, más barato que el de 30.
        r = armar_plan([receta("revuelto", [ing("huevos", 2, "un")])], formulario(personas=4), catalogo())
        item = r.plan.lista[0]
        self.assertEqual((item.producto.nombre, item.paquetes, item.costo), ("Huevos 6 un", 3, 4500))
        self.assertEqual(r.plan.total, 4500)

    def test_suma_el_mismo_ingrediente_de_varias_recetas(self):
        f = formulario(dias=["lunes", "martes", "miercoles", "jueves"])
        recetas = [receta("a", [ing("arroz", 300)]), receta("b", [ing("arroz", 300), ing("fideos", 100)])]
        r = armar_plan(recetas, f, catalogo())
        arroz = next(i for i in r.plan.lista if i.ingrediente == "arroz")
        self.assertEqual(arroz.cantidad_necesaria, 1200)
        self.assertEqual(arroz.paquetes, 2)
        self.assertEqual(sorted(arroz.recetas), ["A", "B"])

    def test_elige_el_super_que_conviene(self):
        carrefour = SuperFalso("Carrefour", {"arroz": [producto("Arroz 1 kg", 1500, 1000)]})
        dia = SuperFalso("Día", {"arroz": [producto("Arroz Dia 1 kg", 1000, 1000, supermercado="Día")]})
        r = armar_plan([ARROZ], formulario(supermercados=["Carrefour", "Día"]), catalogo(carrefour, dia))
        self.assertEqual(r.plan.lista[0].producto.supermercado, "Día")

    def test_basicos_que_tiene_no_se_compran(self):
        r = armar_plan([receta("arroz", [ing("arroz", 100), ing("aceite", 10, "ml", basico=True)])],
                       formulario(basicos_en_casa={"aceite"}), catalogo())
        self.assertEqual([i.ingrediente for i in r.plan.lista], ["arroz"])
        self.assertEqual(r.plan.ya_tenes, ["aceite"])
        r = armar_plan([receta("arroz", [ing("arroz", 100), ing("aceite", 10, "ml", basico=True)])],
                       formulario(), catalogo())
        self.assertEqual([i.ingrediente for i in r.plan.lista], ["arroz", "aceite"])

    def test_busca_cada_termino_una_sola_vez(self):
        s = SuperFalso("Carrefour", PRODUCTOS)
        armar_plan([ARROZ, receta("arroz2", [ing("arroz", 50)])], formulario(dias=["lunes", "martes", "miercoles"]), catalogo(s))
        self.assertEqual(s.busquedas, 1)

    def test_garbanzos_secos_usan_cantidad_en_seco_y_suman_remojo(self):
        productos = {"garbanzos": [producto("Garbanzos Dia 500 g", 1000, 500)]}
        guiso = receta("guiso", [ing("garbanzos", 120, cantidad_si_es_seco=50, pasos_si_es_seco=["Remojalos."])])
        r = armar_plan([guiso], formulario(), catalogo(SuperFalso("Carrefour", productos)))
        self.assertEqual(r.plan.lista[0].cantidad_necesaria, 100)
        self.assertEqual(r.plan.cocciones[0].pasos[0], "Remojalos.")
        self.assertEqual(r.plan.cocciones[0].ingredientes[0]["cantidad"], 100)


class TestFaltantes(unittest.TestCase):
    def test_receta_con_producto_obligatorio_que_falta_no_se_elige_y_se_pregunta(self):
        con_quinoa = receta("quinoa", [ing("quinoa", 80)])
        r = armar_plan([con_quinoa, ARROZ], formulario(), catalogo())
        self.assertEqual([c.receta["id"] for c in r.plan.cocciones], ["arroz"])
        receta_faltante, faltan = r.recetas_con_faltantes[0]
        self.assertEqual(receta_faltante["id"], "quinoa")
        self.assertEqual(faltan, [("quinoa", "no está en el súper")])

    def test_opcional_que_falta_se_saca_y_se_avisa(self):
        r = armar_plan([receta("arroz", [ing("arroz", 100), ing("morron", 30, opcional=True)])], formulario(), catalogo())
        coccion = r.plan.cocciones[0]
        self.assertEqual([i["nombre"] for i in coccion.ingredientes], ["arroz"])
        self.assertTrue(any("morron" in a for a in coccion.avisos))

    def test_si_falla_la_consulta_queda_sin_precio(self):
        r = armar_plan([ARROZ], formulario(), catalogo(SuperFalso("Carrefour", PRODUCTOS, falla=True)))
        self.assertEqual(r.plan.cocciones, [])
        self.assertEqual(r.recetas_con_faltantes[0][1], [("arroz", "sin precio (no se pudo consultar)")])
        self.assertEqual(r.plan.total, 0)

    def test_celiaco_usa_sin_tacc_y_si_no_hay_pregunta(self):
        lentejas = receta("guiso", [ing("lentejas", 80, trazas=["gluten"])])
        productos = {"lentejas": [producto("Lentejas 400 g", 1600, 400)],
                     "lentejas sin tacc": [producto("Lentejas Cuisine 400 g", 2500, 400, sin_tacc=True)]}
        r = armar_plan([lentejas], formulario(alergias={"gluten"}), catalogo(SuperFalso("Carrefour", productos)))
        self.assertEqual(r.plan.lista[0].producto.nombre, "Lentejas Cuisine 400 g")
        r = armar_plan([lentejas], formulario(alergias={"gluten"}), catalogo())
        self.assertEqual(r.recetas_con_faltantes[0][1], [("lentejas", "no hay versión sin TACC en el súper")])

    def test_con_alergias_se_avisa_revisar_la_etiqueta(self):
        self.assertIn(REVISA_LA_ETIQUETA, armar_plan([ARROZ], formulario(alergias={"mani"}), catalogo()).avisos)
        self.assertNotIn(REVISA_LA_ETIQUETA, armar_plan([ARROZ], formulario(), catalogo()).avisos)


CARA = receta("carne", [ing("carne", 250)])          # 2 porciones: 500 g -> $9.000
BARATA = receta("arroz", [ing("arroz", 100)])        # $1.000


class TestPresupuesto(unittest.TestCase):
    def test_si_alcanza_elige_las_mas_baratas(self):
        r = armar_plan([CARA, BARATA], formulario(), catalogo())
        self.assertTrue(r.alcanza)
        self.assertEqual(r.plan.cocciones[0].receta["id"], "arroz")

    def test_cambia_por_recetas_mas_baratas_para_entrar(self):
        # Solo la carne puede cubrir dos comidas; el arroz no aguanta. Con poco presupuesto,
        # conviene cambiar la carne por arroz dos veces.
        arroz = receta("arroz", [ing("arroz", 100)], dias_heladera=0)
        r = armar_plan([CARA, arroz], formulario(presupuesto=2000), catalogo())
        self.assertTrue(r.alcanza)
        self.assertLessEqual(r.plan.total, 2000)
        self.assertTrue(all(c.receta["id"] == "arroz" for c in r.plan.cocciones))

    def test_si_no_alcanza_dice_cuanto_falta_y_propone_recortes(self):
        f = formulario(dias=["lunes", "martes", "miercoles", "jueves"], presupuesto=5000)
        r = armar_plan([CARA, receta("carne2", [ing("carne", 200)])], f, catalogo())
        self.assertFalse(r.alcanza)
        self.assertGreater(r.falta, 0)
        self.assertEqual(r.falta, r.total_sin_recortes - 5000)
        self.assertTrue(r.recortes and all(x.ahorro > 0 for x in r.recortes))
        # Las dos recetas comparten el paquete de carne: sacar una sola no ahorra, se sacan juntas.
        self.assertEqual(sorted(r.recortes[0].recetas), ["Carne", "Carne2"])
        self.assertEqual(r.recortes[0].ahorro, 9000)
        self.assertLessEqual(r.plan.total, 5000)
        self.assertTrue(r.plan.sin_comida)
        self.assertTrue(any("no alcanza" in a for a in r.avisos))

    def test_el_total_nunca_pasa_el_presupuesto(self):
        recetas = [CARA, BARATA, FIDEOS, receta("revuelto", [ing("huevos", 3, "un")])]
        for presupuesto in (1, 500, 1000, 2500, 5000, 12000, 50000):
            for dias in (["lunes"], ["lunes", "martes", "miercoles"], ["lunes", "martes", "miercoles", "jueves", "viernes"]):
                for personas in (1, 3):
                    with self.subTest(presupuesto=presupuesto, dias=dias, personas=personas):
                        r = armar_plan(recetas, formulario(presupuesto=presupuesto, dias=dias, personas=personas), catalogo())
                        self.assertLessEqual(r.plan.total, presupuesto)
                        self.assertEqual(r.plan.total, sum(i.costo for i in r.plan.lista))


def dos_supers(precios_carrefour, precios_dia):
    """Cada súper con arroz y fideos a los precios dados (paquetes de 1 kg)."""
    def productos(precios, supermercado):
        return {t: [producto(f"{t.capitalize()} {supermercado} 1 kg", precio, 1000, supermercado=supermercado)]
                for t, precio in precios.items()}
    return catalogo(SuperFalso("Carrefour", productos(precios_carrefour, "Carrefour")),
                    SuperFalso("Día", productos(precios_dia, "Día")))


ARROZ_Y_FIDEOS = receta("mezcla", [ing("arroz", 100), ing("fideos", 100)])
AMBOS = dict(supermercados=["Carrefour", "Día"])


class TestUnSoloSuper(unittest.TestCase):
    def test_todo_en_el_mas_barato_si_dividir_ahorra_poco(self):
        # Carrefour: 5.000 + 3.000 = 8.000. Día: 4.000 + 5.000 = 9.000. Dividido: 4.000 + 3.000 = 7.000.
        r = armar_plan([ARROZ_Y_FIDEOS], formulario(**AMBOS), dos_supers({"arroz": 5000, "fideos": 3000},
                                                                          {"arroz": 4000, "fideos": 5000}))
        self.assertEqual({i.producto.supermercado for i in r.plan.lista}, {"Carrefour"})
        self.assertEqual(r.plan.total, 8000)
        self.assertEqual(r.plan.aviso_compra, "Si también vas a Día ahorrás $1.000.")

    def test_divide_si_ahorra_mas_de_3000(self):
        # Carrefour: 9.000 + 1.000 = 10.000. Día: 2.000 + 6.000 = 8.000. Dividido: 2.000 + 1.000 = 3.000.
        r = armar_plan([ARROZ_Y_FIDEOS], formulario(**AMBOS), dos_supers({"arroz": 9000, "fideos": 1000},
                                                                          {"arroz": 2000, "fideos": 6000}))
        self.assertEqual({i.ingrediente: i.producto.supermercado for i in r.plan.lista},
                         {"arroz": "Día", "fideos": "Carrefour"})
        self.assertEqual(r.plan.total, 3000)
        self.assertEqual(r.plan.aviso_compra,
                         "Dividimos la compra entre Carrefour y Día porque ahorrás $5.000 frente a comprar todo en Día.")

    def test_ahorro_justo_de_3000_no_divide(self):
        # Carrefour: 4.000 + 4.000 = 8.000. Día: 1.000 + 9.000 = 10.000. Dividido: 1.000 + 4.000 = 5.000.
        r = armar_plan([ARROZ_Y_FIDEOS], formulario(**AMBOS), dos_supers({"arroz": 4000, "fideos": 4000},
                                                                          {"arroz": 1000, "fideos": 9000}))
        self.assertEqual({i.producto.supermercado for i in r.plan.lista}, {"Carrefour"})
        self.assertEqual(r.plan.aviso_compra, "Si también vas a Día ahorrás $3.000.")

    def test_sin_ahorro_no_hay_aviso(self):
        r = armar_plan([ARROZ_Y_FIDEOS], formulario(**AMBOS), dos_supers({"arroz": 1000, "fideos": 1000},
                                                                          {"arroz": 2000, "fideos": 2000}))
        self.assertIsNone(r.plan.aviso_compra)

    def test_si_ningun_super_tiene_todo_se_divide(self):
        r = armar_plan([ARROZ_Y_FIDEOS], formulario(**AMBOS), dos_supers({"arroz": 1000}, {"fideos": 1000}))
        self.assertEqual({i.producto.supermercado for i in r.plan.lista}, {"Carrefour", "Día"})
        self.assertIn("Ningún súper tiene todo", r.plan.aviso_compra)


class TestRepeticiones(unittest.TestCase):
    def test_una_receta_como_maximo_dos_veces(self):
        # 6 cenas y una sola receta que rinde dos: 3 cocciones harían falta, pero se cocina 2 veces.
        f = formulario(dias=["lunes", "martes", "miercoles", "jueves", "viernes", "sabado"])
        r = armar_plan([ARROZ], f, catalogo())
        self.assertEqual(len(r.plan.cocciones), 2)
        self.assertEqual(r.plan.sin_comida, [Comida("viernes", "cena"), Comida("sabado", "cena")])
        self.assertTrue(any("como máximo 2 veces" in a for a in r.avisos))

    def test_tampoco_repite_mas_de_dos_cuando_no_alcanza(self):
        # La carne es cara; el arroz no aguanta en la heladera. Abaratando, el arroz no puede pasar de 2.
        arroz = receta("arroz", [ing("arroz", 100)], dias_heladera=0)
        f = formulario(dias=["lunes", "martes", "miercoles", "jueves"], presupuesto=2000)
        r = armar_plan([CARA, receta("carne2", [ing("carne", 200)]), arroz], f, catalogo())
        veces = {}
        for c in r.plan.cocciones:
            veces[c.receta["id"]] = veces.get(c.receta["id"], 0) + 1
        self.assertLessEqual(max(veces.values()), 2)
        for x in r.recortes:
            self.assertTrue(x.recetas)
        self.assertLessEqual(r.plan.total, 2000)


class TestRecortesDesdeElFinal(unittest.TestCase):
    def test_sacan_los_ultimos_dias_sin_huecos(self):
        dias = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado"]
        recetas = [receta("carne", [ing("carne", 250)]), receta("arroz", [ing("arroz", 300)]),
                   receta("fideos", [ing("fideos", 500)])]
        for presupuesto in (1000, 2000, 5000, 9500, 11000, 20000):
            with self.subTest(presupuesto=presupuesto):
                f = formulario(dias=dias, presupuesto=presupuesto)
                r = armar_plan(recetas, f, catalogo())
                cubiertas = [c for c in [Comida(d, "cena") for d in dias] if r.plan.comida_de(c)]
                # Las comidas con receta son siempre las primeras de la semana.
                self.assertEqual(cubiertas, [Comida(d, "cena") for d in dias[:len(cubiertas)]])
                self.assertLessEqual(r.plan.total, presupuesto)
                if r.recortes:
                    recortadas = [c for x in r.recortes for c in x.comidas]
                    self.assertEqual(recortadas, [Comida(d, "cena") for d in dias[len(cubiertas):]])
                    self.assertGreater(r.recortes[0].ahorro, 0)
                    self.assertEqual(r.recortes[0].ahorro, r.total_sin_recortes - r.plan.total)


class SuperDeTodo:
    """Tiene cualquier producto que se busque, en paquetes de 1 kg, 1 l y 12 unidades."""
    nombre = "Carrefour"

    def buscar(self, termino):
        return [producto(f"{termino} 1 kg", 2000, 1000), producto(f"{termino} 1 l", 2000, 1000, "ml"),
                producto(f"{termino} x 12 un", 3000, 12, "un")]


class TestCasoDelSpec(unittest.TestCase):
    """"Cómo sé que la versión 1 está terminada", con las recetas reales y precios de mentira."""

    def test_caso_v1(self):
        from pathlib import Path
        from food_planner.recetas import cargar_recetas
        f = Formulario.desde_json(Path(__file__).resolve().parents[1] / "ejemplos" / "caso_v1.json")
        r = armar_plan(cargar_recetas(), f, Catalogo([SuperDeTodo()]))
        self.assertTrue(r.alcanza)
        self.assertLessEqual(r.plan.total, f.presupuesto)
        self.assertEqual(r.plan.sin_comida, [])
        self.assertEqual(sum(len(c.comidas) for c in r.plan.cocciones), 5)
        for c in r.plan.cocciones:
            self.assertLessEqual(set(c.receta["electrodomesticos"]), {"hornalla", "microondas"})
            self.assertTrue(c.pasos)
            for i in c.ingredientes:
                self.assertNotIn("mani", i["alergenos"])
                self.assertNotIn("cebolla", i["nombre"])
        self.assertIn(REVISA_LA_ETIQUETA, r.avisos)


if __name__ == "__main__":
    unittest.main()



class TestAlternativas(unittest.TestCase):
    """En la lista de compras se muestran 1 o 2 alternativas del mismo súper (ver SPEC.md, "De dónde salen los precios")."""

    def test_muestra_las_dos_que_siguen(self):
        productos = {"arroz": [producto("Arroz A 1 kg", 1000, 1000), producto("Arroz B 1 kg", 1200, 1000),
                               producto("Arroz C 500 g", 700, 500), producto("Arroz D 1 kg", 3000, 1000)]}
        f = Formulario(presupuesto=100000, dias=["lunes", "martes"], comidas=["cena"], electrodomesticos={"hornalla"})
        r = armar_plan([receta("arroz", [ing("arroz", 100)])], f, Catalogo([SuperFalso("Carrefour", productos)]))
        item = r.plan.lista[0]
        # Hacen falta 200 g: conviene el de 500 g; siguen el A y el B (el D queda afuera).
        self.assertEqual(item.producto.nombre, "Arroz C 500 g")
        self.assertEqual([(p.nombre, n, c) for p, n, c in item.alternativas],
                         [("Arroz A 1 kg", 1, 1000), ("Arroz B 1 kg", 1, 1200)])

    def test_sin_otras_opciones_no_hay_alternativas(self):
        productos = {"arroz": [producto("Arroz A 1 kg", 1000, 1000)]}
        f = Formulario(presupuesto=100000, dias=["lunes"], comidas=["cena"], electrodomesticos={"hornalla"})
        r = armar_plan([receta("arroz", [ing("arroz", 100)])], f, Catalogo([SuperFalso("Carrefour", productos)]))
        self.assertEqual(r.plan.lista[0].alternativas, [])
