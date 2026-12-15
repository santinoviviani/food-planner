import unittest

from food_planner.precios import Producto
from food_planner.precios.eleccion import es_sin_tacc
from food_planner.recetas import (
    adaptar_receta, cargar_recetas, elegir_para_ingrediente, es_producto_seco, necesita_sin_tacc,
    terminos_de_busqueda,
)


def producto(nombre, precio, cantidad=400, unidad="g"):
    return Producto("Prueba", nombre, nombre, precio, precio, cantidad, unidad, True,
                    "2026-12-14T21:00:00-03:00", "Palermo (CP 1425)")


LENTEJAS = {"nombre": "lentejas secas", "busqueda": "lentejas", "excluir": ["remojadas"], "cantidad": 80,
            "unidad": "g", "alergenos": [], "trazas": ["gluten"]}
ARROZ = {"nombre": "arroz", "busqueda": "arroz largo fino", "cantidad": 80, "unidad": "g", "alergenos": []}


class TestTrazasDeGluten(unittest.TestCase):
    def setUp(self):
        self.productos = [
            producto("Lentejas Dia 400 Gr.", 1500),
            producto("Lentejas Sin TACC Cuisine 400 g", 2500),
            producto("Lentejas remojadas sin TACC 300 g", 900, 300),
        ]

    def test_alergico_al_gluten_elige_sin_tacc(self):
        e = elegir_para_ingrediente(self.productos, LENTEJAS, alergias={"gluten"})
        self.assertEqual(e.elegido.nombre, "Lentejas Sin TACC Cuisine 400 g")
        self.assertEqual(e.alternativas, [])   # Las remojadas siguen excluidas.

    def test_sin_alergia_elige_el_mas_barato(self):
        e = elegir_para_ingrediente(self.productos, LENTEJAS, alergias={"mani"})
        self.assertEqual(e.elegido.nombre, "Lentejas Dia 400 Gr.")

    def test_si_no_hay_sin_tacc_no_elige_nada_y_hay_que_preguntar(self):
        e = elegir_para_ingrediente([producto("Lentejas Dia 400 Gr.", 1500)], LENTEJAS, alergias={"gluten"})
        self.assertFalse(e.encontrado)

    def test_ingrediente_sin_trazas_no_pide_sin_tacc(self):
        self.assertFalse(necesita_sin_tacc(ARROZ, {"gluten"}))
        e = elegir_para_ingrediente([producto("Arroz largo fino Dia 1 kg", 1000, 1000)], ARROZ, alergias={"gluten"})
        self.assertTrue(e.encontrado)

    def test_busca_tambien_con_sin_tacc(self):
        self.assertEqual(terminos_de_busqueda(LENTEJAS, {"gluten"}), ["lentejas", "lentejas sin tacc"])
        self.assertEqual(terminos_de_busqueda(LENTEJAS, set()), ["lentejas"])

    def test_reconoce_sin_tacc(self):
        self.assertTrue(es_sin_tacc("Pimentón Pergola 25 g. sin TACC"))
        self.assertTrue(es_sin_tacc("Polenta Sin T.A.C.C. 500 g"))
        self.assertFalse(es_sin_tacc("Polenta Presto Pronta 500 g"))

    def test_legumbres_y_polenta_tienen_trazas_en_la_base(self):
        for r in cargar_recetas():
            for i in r["ingredientes"]:
                if i["busqueda"] in ("lentejas", "garbanzos", "polenta"):
                    with self.subTest(receta=r["id"], ingrediente=i["nombre"]):
                        self.assertIn("gluten", i.get("trazas", []))


RECETA = {
    "id": "guiso-prueba", "nombre": "Guiso de prueba", "pasos": ["Cortá todo.", "Cociná 20 minutos."],
    "ingredientes": [
        {"nombre": "garbanzos", "busqueda": "garbanzos", "cantidad": 120, "unidad": "g", "como_se_mide": "un tercio de lata",
         "alergenos": [], "cantidad_si_es_seco": 50, "pasos_si_es_seco": ["Remojá la noche anterior.", "Hervilos 1 hora."]},
        {"nombre": "morrón rojo", "busqueda": "pimiento rojo", "cantidad": 30, "unidad": "g", "opcional": True, "alergenos": []},
        {"nombre": "cebolla", "busqueda": "cebolla", "cantidad": 40, "unidad": "g", "alergenos": []},
    ],
}


class TestAdaptarReceta(unittest.TestCase):
    def test_opcional_que_falta_se_saca_y_se_avisa(self):
        a = adaptar_receta(RECETA, {
            "garbanzos": producto("Garbanzos Tetra Vigente 340 Gr.", 990, 340),
            "morrón rojo": None,
            "cebolla": producto("Cebolla x kg", 1500, 1000),
        })
        self.assertEqual([i["nombre"] for i in a.ingredientes], ["garbanzos", "cebolla"])
        self.assertFalse(a.hay_que_preguntar)
        self.assertTrue(any("morrón rojo" in aviso for aviso in a.avisos))

    def test_obligatorio_que_falta_hay_que_preguntar(self):
        a = adaptar_receta(RECETA, {"garbanzos": producto("Garbanzos lata 300 g", 800, 300), "morrón rojo": None, "cebolla": None})
        self.assertTrue(a.hay_que_preguntar)
        self.assertEqual([i["nombre"] for i in a.faltantes], ["cebolla"])

    def test_garbanzos_secos_suman_remojo_y_cambian_cantidad(self):
        a = adaptar_receta(RECETA, {
            "garbanzos": producto("Garbanzos Dia 500 Gr.", 1800, 500),
            "morrón rojo": producto("Pimiento rojo x kg", 5000, 1000),
            "cebolla": producto("Cebolla x kg", 1500, 1000),
        })
        garbanzos = a.ingredientes[0]
        self.assertEqual(garbanzos["cantidad"], 50)
        self.assertNotIn("como_se_mide", garbanzos)
        self.assertEqual(a.pasos, ["Remojá la noche anterior.", "Hervilos 1 hora.", "Cortá todo.", "Cociná 20 minutos."])
        self.assertTrue(any("remojo" in aviso for aviso in a.avisos))

    def test_garbanzos_cocidos_no_cambian(self):
        a = adaptar_receta(RECETA, {
            "garbanzos": producto("Garbanzos secos remojados Carrefour classic en lata 300 g", 806, 300),
            "morrón rojo": producto("Pimiento rojo x kg", 5000, 1000),
            "cebolla": producto("Cebolla x kg", 1500, 1000),
        })
        self.assertEqual(a.ingredientes[0]["cantidad"], 120)
        self.assertEqual(a.pasos, RECETA["pasos"])
        self.assertEqual(a.avisos, [])

    def test_seco_o_cocido(self):
        self.assertTrue(es_producto_seco("Garbanzos Dia 500 Gr."))
        self.assertTrue(es_producto_seco("Garbanzos secos Cuisine 400 g"))
        for nombre in ("Garbanzos secos remojados en lata", "Garbanzos Tetra Vigente", "Garbanzos cocidos en frasco"):
            self.assertFalse(es_producto_seco(nombre), nombre)


if __name__ == "__main__":
    unittest.main()
