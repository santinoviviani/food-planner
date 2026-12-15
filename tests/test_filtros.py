import unittest

from food_planner.filtros import filtrar_recetas, menciona
from food_planner.formulario import Formulario
from food_planner.recetas import cargar_recetas


def ing(nombre, alergenos=(), opcional=False):
    i = {"nombre": nombre, "busqueda": nombre, "cantidad": 100, "unidad": "g", "alergenos": list(alergenos)}
    if opcional:
        i["opcional"] = True
    return i


def receta(id, ingredientes, electrodomesticos=("hornalla",), fit=False):
    return {"id": id, "nombre": id, "comidas": ["almuerzo", "cena"], "electrodomesticos": list(electrodomesticos),
            "fit": fit, "dias_heladera": 1, "ingredientes": ingredientes, "pasos": ["Cocinar."]}


def formulario(**kwargs):
    base = dict(presupuesto=50000, dias=["lunes"], comidas=["cena"], electrodomesticos={"hornalla", "microondas"})
    base.update(kwargs)
    return Formulario(**base)


def ids(aptas):
    return [r["id"] for r, _ in aptas]


class TestElectrodomesticos(unittest.TestCase):
    def test_solo_entran_las_que_puede_hacer(self):
        recetas = [receta("hornalla", [ing("arroz")]), receta("horno", [ing("arroz")], ["horno"]),
                   receta("dos", [ing("arroz")], ["hornalla", "freidora de aire"])]
        aptas, descartadas = filtrar_recetas(recetas, formulario())
        self.assertEqual(ids(aptas), ["hornalla"])
        self.assertEqual(dict((r["id"], m) for r, m in descartadas)["dos"], "necesita freidora de aire")


class TestAlergias(unittest.TestCase):
    def test_alergeno_en_ingrediente_obligatorio_saca_la_receta(self):
        recetas = [receta("con-mani", [ing("arroz"), ing("maní", ["mani"])]), receta("sin-mani", [ing("arroz")])]
        aptas, descartadas = filtrar_recetas(recetas, formulario(alergias={"mani"}))
        self.assertEqual(ids(aptas), ["sin-mani"])
        self.assertIn("mani", descartadas[0][1])

    def test_alergeno_en_ingrediente_opcional_se_saca_y_se_avisa(self):
        r = receta("guiso", [ing("arroz"), ing("queso rallado", ["lacteos"], opcional=True)])
        aptas, _ = filtrar_recetas([r], formulario(alergias={"lacteos"}))
        adaptada, avisos = aptas[0]
        self.assertEqual([i["nombre"] for i in adaptada["ingredientes"]], ["arroz"])
        self.assertEqual(len(avisos), 1)
        self.assertEqual(len(r["ingredientes"]), 2)   # La receta original no se toca.

    def test_otra_alergia_escrita_a_mano(self):
        recetas = [receta("con-kiwi", [ing("kiwi")]), receta("arroz", [ing("arroz")])]
        aptas, _ = filtrar_recetas(recetas, formulario(otras_alergias=["kiwis"]))
        self.assertEqual(ids(aptas), ["arroz"])

    def test_trazas_no_sacan_la_receta(self):
        lentejas = ing("lentejas")
        lentejas["trazas"] = ["gluten"]
        aptas, _ = filtrar_recetas([receta("guiso", [lentejas])], formulario(alergias={"gluten"}))
        self.assertEqual(ids(aptas), ["guiso"])   # Se resuelve buscando la versión sin TACC.

    def test_ninguna_receta_real_con_mani_pasa(self):
        recetas = cargar_recetas()
        aptas, _ = filtrar_recetas(recetas, formulario(alergias={"gluten", "lacteos"},
                                                       electrodomesticos={"hornalla", "horno", "microondas", "freidora de aire"}))
        for r, _ in aptas:
            for i in r["ingredientes"]:
                self.assertFalse({"gluten", "lacteos"} & set(i["alergenos"]), (r["id"], i["nombre"]))


class TestNoLeGusta(unittest.TestCase):
    def test_ingrediente_obligatorio_saca_la_receta(self):
        recetas = [receta("con-cebolla", [ing("arroz"), ing("cebolla")]), receta("sin", [ing("arroz")])]
        aptas, descartadas = filtrar_recetas(recetas, formulario(no_le_gusta=["Cebollas"]))
        self.assertEqual(ids(aptas), ["sin"])
        self.assertIn("no te gusta", descartadas[0][1])

    def test_ingrediente_opcional_se_saca(self):
        r = receta("arroz-con-pollo", [ing("arroz"), ing("morrón rojo", opcional=True)])
        aptas, _ = filtrar_recetas([r], formulario(no_le_gusta=["morron"]))
        self.assertEqual([i["nombre"] for i in aptas[0][0]["ingredientes"]], ["arroz"])

    def test_menciona(self):
        self.assertTrue(menciona("suprema de pollo", "pollo"))
        self.assertTrue(menciona("Cebolla", "cebollas"))
        self.assertTrue(menciona("queso rallado", "queso"))
        self.assertFalse(menciona("arroz", "arvejas"))
        self.assertFalse(menciona("pan rallado", "queso rallado"))


class TestFit(unittest.TestCase):
    def test_si_quiere_fit_solo_fit(self):
        recetas = [receta("fit", [ing("arroz")], fit=True), receta("no-fit", [ing("fideos")])]
        self.assertEqual(ids(filtrar_recetas(recetas, formulario(fit=True))[0]), ["fit"])
        self.assertEqual(ids(filtrar_recetas(recetas, formulario(fit=False))[0]), ["fit", "no-fit"])


class TestFormulario(unittest.TestCase):
    def test_normaliza_y_ordena(self):
        f = formulario(dias=["Viernes", "miércoles", "lunes"], comidas=["Cena", "almuerzo"], alergias={"Frutos secos"})
        self.assertEqual(f.dias, ["lunes", "miercoles", "viernes"])
        self.assertEqual(f.comidas, ["almuerzo", "cena"])
        self.assertEqual(f.alergias, {"frutos_secos"})

    def test_super_que_no_esta_en_v1(self):
        with self.assertRaises(ValueError):
            formulario(supermercados=["Coto"])


if __name__ == "__main__":
    unittest.main()
