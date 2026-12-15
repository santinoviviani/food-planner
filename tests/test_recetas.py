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


if __name__ == "__main__":
    unittest.main()
