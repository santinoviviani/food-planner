import unittest

from food_planner.decisiones import aplicar_decisiones, opciones_de_reemplazo, puede_buscar_en_otro_super
from food_planner.formulario import Formulario
from food_planner.plan import Catalogo, armar_plan
from tests.test_plan import SuperFalso, ing, producto, receta


def formulario(**kwargs):
    base = dict(presupuesto=50000, dias=["lunes", "martes"], comidas=["cena"], electrodomesticos={"hornalla"},
                supermercados=["Carrefour"])
    base.update(kwargs)
    return Formulario(**base)


GUISO = receta("guiso", [ing("lentejas", 80), ing("cebolla", 40)], pasos=["Cociná las lentejas."])
ARROZ = receta("arroz", [ing("arroz", 100), ing("cebolla", 40)])
HUEVOS = receta("tortilla", [ing("huevo", 2, "un"), ing("papa", 200), ing("ajo", 6)])
MANI = receta("mani", [ing("maní", 30, alergenos=["mani"])])
RECETAS = [GUISO, ARROZ, HUEVOS, MANI]


class TestOpcionesDeReemplazo(unittest.TestCase):
    def test_misma_unidad_que_no_tenga_ya_y_que_pueda_comer(self):
        opciones = opciones_de_reemplazo(GUISO, "lentejas", RECETAS, formulario(alergias={"mani"}))
        self.assertEqual(opciones, ["arroz", "papa"])   # Sin huevo (unidades), sin cebolla (ya está), sin maní.

    def test_solo_cantidades_parecidas(self):
        opciones = opciones_de_reemplazo(HUEVOS, "papa", RECETAS, formulario())
        self.assertNotIn("ajo", opciones)          # 6 g no reemplaza 200 g.
        self.assertIn("lentejas", opciones)        # 80 g está entre un tercio y el triple de 200 g.

    def test_respeta_lo_que_no_le_gusta(self):
        opciones = opciones_de_reemplazo(GUISO, "lentejas", RECETAS, formulario(no_le_gusta=["papas"]))
        self.assertNotIn("papa", opciones)


class TestAplicarDecisiones(unittest.TestCase):
    def test_sacar(self):
        recetas, _ = aplicar_decisiones(RECETAS, formulario(), {"guiso": {"accion": "sacar"}})
        self.assertNotIn("guiso", [r["id"] for r in recetas])

    def test_otro_super(self):
        f = formulario()
        self.assertTrue(puede_buscar_en_otro_super(f))
        _, nuevo = aplicar_decisiones(RECETAS, f, {"guiso": {"accion": "otro_super"}})
        self.assertEqual(nuevo.supermercados, ["Carrefour", "Día"])
        self.assertEqual(f.supermercados, ["Carrefour"])   # El original no se toca.

    def test_otro_super_si_ya_estan_los_dos(self):
        with self.assertRaises(ValueError):
            aplicar_decisiones(RECETAS, formulario(supermercados=["Carrefour", "Día"]), {"guiso": {"accion": "otro_super"}})

    def test_reemplazar(self):
        recetas, _ = aplicar_decisiones(RECETAS, formulario(),
                                        {"guiso": {"accion": "reemplazar", "reemplazos": {"lentejas": "arroz"}}})
        guiso = next(r for r in recetas if r["id"] == "guiso")
        arroz = guiso["ingredientes"][0]
        self.assertEqual((arroz["nombre"], arroz["cantidad"], arroz["reemplaza_a"]), ("arroz", 80, "lentejas"))
        self.assertEqual(guiso["pasos"][0], "En esta receta reemplazamos lentejas por arroz: donde diga lentejas, usá arroz.")
        self.assertEqual(GUISO["ingredientes"][0]["nombre"], "lentejas")   # La original no se toca.

    def test_no_deja_reemplazar_por_algo_prohibido(self):
        for por in ("maní", "huevo", "cebolla", "inventado"):
            with self.subTest(por=por), self.assertRaises(ValueError):
                aplicar_decisiones(RECETAS, formulario(alergias={"mani"}),
                                   {"guiso": {"accion": "reemplazar", "reemplazos": {"lentejas": por}}})

    def test_respuestas_invalidas(self):
        for decisiones in ({"no-existe": {"accion": "sacar"}}, {"guiso": {"accion": "volar"}},
                           {"guiso": {"accion": "reemplazar", "reemplazos": {}}},
                           {"guiso": {"accion": "reemplazar", "reemplazos": {"arroz": "papa"}}}):
            with self.subTest(decisiones=decisiones), self.assertRaises(ValueError):
                aplicar_decisiones(RECETAS, formulario(), decisiones)

    def test_con_el_reemplazo_la_receta_puede_entrar_al_plan(self):
        # No hay lentejas: el guiso no entra y se pregunta. Con arroz en lugar de lentejas, entra.
        productos = {"arroz": [producto("Arroz 1 kg", 1000, 1000)], "cebolla": [producto("Cebolla 1 kg", 500, 1000)]}
        catalogo = lambda: Catalogo([SuperFalso("Carrefour", productos)])
        f = formulario()
        r = armar_plan([GUISO], f, catalogo())
        self.assertEqual(r.recetas_con_faltantes[0][1], [("lentejas", "no está en el súper")])
        recetas, f2 = aplicar_decisiones([GUISO, ARROZ], f,
                                         {"guiso": {"accion": "reemplazar", "reemplazos": {"lentejas": "arroz"}}})
        r = armar_plan([x for x in recetas if x["id"] == "guiso"], f2, catalogo())
        self.assertEqual([c.receta["id"] for c in r.plan.cocciones], ["guiso"])
        self.assertEqual(r.recetas_con_faltantes, [])


if __name__ == "__main__":
    unittest.main()
