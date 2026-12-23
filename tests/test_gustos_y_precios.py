"""Lo que no le gusta (ingredientes y platos) y los distintos nombres de un mismo producto."""
import unittest

from food_planner.filtros import filtrar_recetas
from food_planner.formulario import Formulario, separar_cosas
from food_planner.plan import Catalogo, armar_plan, recetas_favoritas
from food_planner.recetas import cargar_recetas, elegir_para_ingrediente
from food_planner.web.serializar import _precio_por_medida
from tests.test_plan import SuperFalso, producto

RECETAS = cargar_recetas()
INGREDIENTES = {i["nombre"]: i for r in RECETAS for i in r["ingredientes"]}


def formulario(**k):
    return Formulario(**dict(dict(presupuesto=50000, dias=["lunes"], comidas=["almuerzo", "cena"],
                                  electrodomesticos={"hornalla", "horno", "microondas", "licuadora"}), **k))


class TestNoLeGusta(unittest.TestCase):
    def nombres(self, **k):
        return [r["nombre"].lower() for r, _ in filtrar_recetas(RECETAS, formulario(**k))[0]]

    def test_un_plato_que_no_le_gusta_no_entra(self):
        for escrito in (["sopa", "choclo"], ["el choclo y la sopa"], ["Sopas; CHOCLO"], ["no me gusta la sopa ni el choclo"]):
            with self.subTest(escrito=escrito):
                aptas, _ = filtrar_recetas(RECETAS, formulario(no_le_gusta=escrito))
                self.assertGreater(len(aptas), 20)
                for r, _ in aptas:
                    self.assertNotIn("sopa", r["nombre"].lower())
                    self.assertNotIn("choclo", r["nombre"].lower())
                    self.assertFalse([i for i in r["ingredientes"] if "choclo" in i["nombre"]])
        self.assertTrue(any("sopa" in n for n in self.nombres()))   # Sin decir nada, las sopas pueden entrar.

    def test_vale_tambien_para_otras_alergias(self):
        self.assertFalse(any("sopa" in n for n in self.nombres(otras_alergias=["sopa"])))

    def test_separar_cosas(self):
        self.assertEqual(separar_cosas(["la cebolla, el morrón", "yerba", "puré de papa"]),
                         ["cebolla", "morrón", "yerba", "puré de papa"])

    def test_avisa_si_no_coincide_con_nada(self):
        r = armar_plan(RECETAS, formulario(no_le_gusta=["sopaa"]), Catalogo([SuperFalso("Carrefour", {})]))
        self.assertTrue(any('"sopaa"' in a for a in r.avisos))

    def test_favoritos_separados_con_y(self):
        self.assertEqual(set(recetas_favoritas(RECETAS, ["milanesa y tarta"])), {"milanesa", "tarta"})
        self.assertEqual(set(recetas_favoritas(RECETAS, ["jamón y queso"])), {"jamón y queso"})


class TestNombresDeProductos(unittest.TestCase):
    def elegido(self, ingrediente, *productos):
        e = elegir_para_ingrediente([producto(*p) for p in productos], INGREDIENTES[ingrediente])
        return e.elegido.nombre if e.elegido else None

    def test_atun(self):
        self.assertEqual(self.elegido(
            "atún al natural", ("Atún al natural La Campagnola 170 g", 6470, 170), ("Atún en aceite 170 g", 1000, 170),
            ("Lomitos de Atún al Natural Dia 170 Gr.", 3280, 170)), "Lomitos de Atún al Natural Dia 170 Gr.")

    def test_leche(self):
        self.assertEqual(self.elegido(
            "leche", ("Leche entera Las 3 Niñas brick 200 ml", 1289, 200, "ml"),
            ("Leche liviana UAT clásica Bulnez 1 lt", 1000, 1000, "ml"),
            ("Leche ultra entera Carrefour classic sachet 1 lt.", 1776, 1000, "ml")),
            "Leche ultra entera Carrefour classic sachet 1 lt.")

    def test_muzzarella_con_zz_y_tomate_fresco(self):
        self.assertEqual(self.elegido("muzzarella", ("Queso mozzarella Silvia 500 g.", 10029, 500)),
                         "Queso mozzarella Silvia 500 g.")
        self.assertIsNone(self.elegido("tomate", ("Tomate Cubeteado alco 400 Gr.", 1600, 400)))

    def test_no_acepta_rebozados_ni_al_huevo(self):
        """Traen gluten o huevo que el ingrediente de la base no tiene marcado."""
        for ingrediente, nombre in (("suprema de pollo", "Supremas de pollo Granja del Sol bolsa 360 g."),
                                    ("filet de merluza", "Filet de Merluza Rebozado Dia 500 Gr."),
                                    ("filet de merluza", "Filet de merluza Congelados Articos romana provenzal 500 g."),
                                    ("fideos secos", "Fideos al huevo Don Felipe tallarines 550 grs"),
                                    ("fideos mostachol", "Fideos mostacholes al huevo 500 g."),
                                    ("lentejas secas", "Lentejas de Chocolate Dia 80 Gr.")):
            with self.subTest(nombre=nombre):
                self.assertIsNone(self.elegido(ingrediente, (nombre, 1000, 500)))

    def test_precio_por_medida(self):
        self.assertEqual(_precio_por_medida(producto("Leche 200 ml", 1289, 200, "ml")), "$6.445 el litro")
        self.assertIsNone(_precio_por_medida(producto("Tapa de tarta", 900, 1, "un")))


if __name__ == "__main__":
    unittest.main()
