"""Chequea que data/recetas.json respete el formato (ver SPEC.md, "De dónde salen las recetas")."""
import json
import unittest
from pathlib import Path

ARCHIVO = Path(__file__).resolve().parents[1] / "data" / "recetas.json"

ELECTRODOMESTICOS = {"hornalla", "horno", "microondas", "freidora de aire", "pava eléctrica",
                     "licuadora", "procesadora", "olla a presión"}
ALERGENOS = {"gluten", "lacteos", "huevo", "mani", "frutos_secos", "mariscos", "pescado", "soja"}
UNIDADES = {"g", "ml", "un"}
COMIDAS = {"almuerzo", "cena"}


class TestFormatoRecetas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recetas = json.loads(ARCHIVO.read_text(encoding="utf-8"))["recetas"]

    def test_ids_unicos(self):
        ids = [r["id"] for r in self.recetas]
        self.assertEqual(len(ids), len(set(ids)))

    def test_campos_de_cada_receta(self):
        for r in self.recetas:
            with self.subTest(receta=r.get("id")):
                self.assertTrue(r["nombre"].strip())
                self.assertTrue(set(r["comidas"]) and set(r["comidas"]) <= COMIDAS)
                self.assertTrue(set(r["electrodomesticos"]) <= ELECTRODOMESTICOS, r["electrodomesticos"])
                self.assertIsInstance(r["fit"], bool)
                self.assertGreater(r["tiempo_minutos"], 0)
                self.assertGreaterEqual(r["dias_heladera"], 0)
                self.assertIn(r["nivel"], (1, 2, 3))   # 1 simple, 2 con proteína, 3 plato completo.
                self.assertIn(r["popularidad"], (1, 2, 3))   # 3 clásico de casa argentina, 1 poco común.
                self.assertIn(r["guarnicion"], {"puré", "arroz", "ensalada", "fideos", "verduras", "papas", "ninguna"})
                self.assertGreaterEqual(r.get("porciones_por_tanda", 1), 1)
                self.assertTrue(r["pasos"] and all(p.strip() for p in r["pasos"]))
                self.assertTrue(r["ingredientes"])

    def test_campos_de_cada_ingrediente(self):
        for r in self.recetas:
            for i in r["ingredientes"]:
                with self.subTest(receta=r["id"], ingrediente=i.get("nombre")):
                    self.assertTrue(i["nombre"].strip())
                    self.assertTrue(i["busqueda"].strip())
                    self.assertIn(i["unidad"], UNIDADES)
                    self.assertGreater(i["cantidad"], 0)
                    # La lista de alérgenos es obligatoria (vacía si no tiene), para no olvidarla.
                    self.assertIsInstance(i["alergenos"], list)
                    self.assertTrue(set(i["alergenos"]) <= ALERGENOS, i["alergenos"])
                    self.assertIsInstance(i.get("basico", False), bool)
                    self.assertTrue(all(isinstance(e, str) and e.strip() for e in i.get("excluir", [])))
                    if "gramos_por_unidad" in i:
                        self.assertGreater(i["gramos_por_unidad"], 0)
                    self.assertTrue(set(i.get("trazas", [])) <= ALERGENOS, i.get("trazas"))
                    self.assertIsInstance(i.get("opcional", False), bool)
                    # Cantidad en seco y pasos de remojo van juntos.
                    self.assertEqual("cantidad_si_es_seco" in i, "pasos_si_es_seco" in i)
                    if "pasos_si_es_seco" in i:
                        self.assertGreater(i["cantidad_si_es_seco"], 0)
                        self.assertTrue(i["pasos_si_es_seco"] and all(p.strip() for p in i["pasos_si_es_seco"]))

    def test_hay_recetas_de_todos_los_niveles(self):
        niveles = [r["nivel"] for r in self.recetas]
        for nivel in (1, 2, 3):
            self.assertGreaterEqual(niveles.count(nivel), 3 if nivel == 1 else 10, nivel)

    def test_base_amplia_y_casera(self):
        """SPEC: unas 100 recetas, con los platos comunes de una casa argentina."""
        self.assertGreaterEqual(len(self.recetas), 95)
        nombres = " | ".join(r["nombre"].lower() for r in self.recetas)
        for plato in ("milanesas de carne con puré", "fideos con tuco", "ñoquis", "pollo al horno con papas", "tarta",
                      "empanadas de carne al horno", "pastel de papa", "canelones", "zapallitos rellenos", "arroz con pollo",
                      "revuelto gramajo", "wok", "pizza casera", "guiso"):
            self.assertIn(plato, nombres)
        populares = [r for r in self.recetas if r["popularidad"] >= 2]
        self.assertGreaterEqual(len(populares), 70)

    def test_opciones_para_cada_electrodomestico(self):
        """Con cada electrodoméstico (y la hornalla, si es un accesorio de la hornalla) hay al menos 2 recetas."""
        for e in ELECTRODOMESTICOS:
            tiene = {e, "hornalla"} if e in ("olla a presión", "licuadora", "procesadora") else {e}
            with self.subTest(electrodomestico=e):
                usan = [r for r in self.recetas if e in r["electrodomesticos"] and set(r["electrodomesticos"]) <= tiene]
                self.assertGreaterEqual(len(usan), 2)

    def test_opciones_para_cada_alergia(self):
        """Para cada alergia común hay al menos 30 recetas sin ese alérgeno (sin contar los opcionales)."""
        for alergeno in ALERGENOS:
            with self.subTest(alergeno=alergeno):
                sin = [r for r in self.recetas
                       if not any(alergeno in i["alergenos"] for i in r["ingredientes"] if not i.get("opcional"))]
                self.assertGreaterEqual(len(sin), 30)

    def test_mismo_ingrediente_mismos_datos(self):
        """Un ingrediente con el mismo nombre se busca igual y tiene los mismos alérgenos en todas las recetas."""
        campos = ("busqueda", "unidad", "excluir", "tambien", "gramos_por_unidad", "alergenos", "trazas", "nota_alergenos",
                  "basico", "opcional", "pasos_si_es_seco")
        vistos = {}
        for r in self.recetas:
            for i in r["ingredientes"]:
                datos = {c: i.get(c) for c in campos}
                with self.subTest(receta=r["id"], ingrediente=i["nombre"]):
                    self.assertEqual(vistos.setdefault(i["nombre"], datos), datos)


if __name__ == "__main__":
    unittest.main()
