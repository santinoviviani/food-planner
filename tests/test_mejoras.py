"""Almuerzo y cena distintos el mismo día, presupuesto como tope y favoritos (ver SPEC.md, "Cómo se arma el plan")."""
import unittest

from food_planner.formulario import Formulario
from food_planner.plan import Catalogo, Comida, agrupar_de_a_dos, armar_plan, comidas_de_la_semana, puntaje
from tests.test_plan import SuperDeTodo, SuperFalso, ing, producto, receta

PRODUCTOS = {
    "arroz": [producto("Arroz 1 kg", 1000, 1000)],
    "fideos": [producto("Fideos 500 g", 800, 500)],
    "papa": [producto("Papa 1 kg", 1200, 1000)],
    "carne": [producto("Carne 1 kg", 15000, 1000)],
    "pollo": [producto("Pollo 1 kg", 8000, 1000)],
    "maní": [producto("Maní 200 g", 1500, 200)],
}


def catalogo():
    return Catalogo([SuperFalso("Carrefour", PRODUCTOS)])


def formulario(**kwargs):
    base = dict(presupuesto=100000, dias=["lunes", "martes"], comidas=["cena"], electrodomesticos={"hornalla"})
    base.update(kwargs)
    return Formulario(**base)


ARROZ = receta("arroz", [ing("arroz", 100)], nivel=1)
FIDEOS = receta("fideos", [ing("fideos", 100)], nivel=1)
PAPAS = receta("papas", [ing("papa", 200)], nivel=1)
BIFE = receta("bife", [ing("carne", 200)], nivel=3, nombre="Bife con papas")
POLLO = receta("pollo", [ing("pollo", 200)], nivel=3, nombre="Pollo al horno")
MILANESA = receta("milanesa", [ing("carne", 180)], nivel=2, nombre="Milanesas de carne")
MANI = receta("mani", [ing("maní", 30, alergenos=["mani"])], nivel=1, nombre="Arroz con maní")


def recetas_por_dia(plan):
    dias = {}
    for c in plan.cocciones:
        for comida in c.comidas:
            dias.setdefault(comida.dia, []).append(c.receta["id"])
    return dias


class TestMismoDia(unittest.TestCase):
    def test_las_sobras_van_a_la_misma_comida_del_dia_siguiente(self):
        comidas = comidas_de_la_semana(formulario(comidas=["almuerzo", "cena"]))
        self.assertEqual(agrupar_de_a_dos(comidas), [
            [Comida("lunes", "almuerzo"), Comida("martes", "almuerzo")],
            [Comida("lunes", "cena"), Comida("martes", "cena")],
        ])

    def test_almuerzo_y_cena_nunca_son_la_misma_receta(self):
        f = formulario(comidas=["almuerzo", "cena"], dias=["lunes", "martes", "miercoles", "jueves", "viernes"])
        r = armar_plan([ARROZ, FIDEOS, PAPAS], f, catalogo())
        self.assertEqual(r.plan.sin_comida, [])
        for dia, ids in recetas_por_dia(r.plan).items():
            self.assertEqual(len(ids), len(set(ids)), dia)

    def test_con_una_sola_receta_una_comida_queda_sin_receta(self):
        f = formulario(comidas=["almuerzo", "cena"], dias=["lunes"])
        r = armar_plan([ARROZ], f, catalogo())
        self.assertEqual(len(r.plan.cocciones), 1)
        self.assertEqual(len(r.plan.sin_comida), 1)

    def test_con_poca_plata_tampoco_repite_en_el_dia(self):
        # El recorte y el abaratar respetan la regla aunque la receta más barata sea una sola.
        f = formulario(comidas=["almuerzo", "cena"], dias=["lunes", "martes"], presupuesto=3000)
        r = armar_plan([ARROZ, BIFE, POLLO], f, catalogo())
        self.assertLessEqual(r.plan.total, 3000)
        for dia, ids in recetas_por_dia(r.plan).items():
            self.assertEqual(len(ids), len(set(ids)), dia)


class TestPresupuestoEsUnTope(unittest.TestCase):
    RECETAS = [ARROZ, FIDEOS, PAPAS, BIFE, POLLO]

    def plan(self, presupuesto):
        f = formulario(dias=["lunes", "martes", "miercoles", "jueves"], presupuesto=presupuesto)
        return armar_plan(self.RECETAS, f, catalogo())

    def test_con_poca_plata_va_lo_mas_barato(self):
        r = self.plan(2500)
        self.assertEqual({c.receta["id"] for c in r.plan.cocciones}, {"arroz", "fideos"})

    def test_con_mas_plata_el_plan_mejora(self):
        anterior = None
        for presupuesto in (2500, 10000, 40000):
            r = self.plan(presupuesto)
            self.assertLessEqual(r.plan.total, presupuesto)
            asignacion = [(c.receta, c.comidas) for c in r.plan.cocciones]
            actual = puntaje(asignacion, {})
            if anterior is not None:
                self.assertGreater(actual, anterior, presupuesto)
            anterior = actual
        self.assertEqual({c.receta["id"] for c in r.plan.cocciones}, {"bife", "pollo"})

    def test_mejora_sin_pasarse(self):
        # Con $8.000 no entra el pollo (un paquete de $8.000 más lo de la otra cocción): queda lo barato.
        r = self.plan(8000)
        self.assertLessEqual(r.plan.total, 8000)
        self.assertEqual({c.receta["id"] for c in r.plan.cocciones}, {"arroz", "fideos"})
        r = self.plan(10000)   # Con $10.000 sí: pollo ($8.000) y fideos ($800, más baratos que el arroz).
        self.assertEqual({c.receta["id"] for c in r.plan.cocciones}, {"fideos", "pollo"})

    def test_a_igual_puntaje_elige_lo_mas_barato(self):
        # Arroz y fideos tienen el mismo nivel: con mucha plata no se cambia uno por otro más caro del mismo nivel.
        f = formulario(presupuesto=100000)
        r = armar_plan([ARROZ, PAPAS], f, catalogo())
        self.assertEqual([c.receta["id"] for c in r.plan.cocciones], ["arroz"])


class TestVariedadDeProteinas(unittest.TestCase):
    def test_prefiere_proteinas_distintas(self):
        # Dos pescados y un pollo, todos de nivel 3: con plata para todo, va un pescado y el pollo.
        merluza = receta("merluza", [ing("filet de merluza", 200)], nivel=3)
        atun = receta("atun", [ing("atún al natural", 200)], nivel=3)
        pollo = receta("pollo2", [ing("suprema de pollo", 200)], nivel=3)
        productos = {"filet de merluza": [producto("Filet de merluza 1 kg", 4000, 1000)],
                     "atún al natural": [producto("Atún al natural 1 kg", 4000, 1000)],
                     "suprema de pollo": [producto("Suprema de pollo 1 kg", 9000, 1000)]}
        f = formulario(dias=["lunes", "martes", "miercoles", "jueves"])
        r = armar_plan([merluza, atun, pollo], f, Catalogo([SuperFalso("Carrefour", productos)]))
        ids = {c.receta["id"] for c in r.plan.cocciones}
        self.assertIn("pollo2", ids)
        self.assertEqual(len(ids), 2)

    def test_todas_las_recetas_completas_tienen_proteina(self):
        from food_planner.recetas import cargar_recetas, proteina
        for r in cargar_recetas():
            with self.subTest(receta=r["id"]):
                if r["nivel"] == 3:
                    self.assertIn(proteina(r), {"vaca", "pollo", "cerdo", "pescado"})
                elif r["nivel"] == 2:
                    self.assertIsNotNone(proteina(r))


class TestVariedadProteinaYGuarnicion(unittest.TestCase):
    """Si se puede, ninguna proteína ni guarnición más de 2 comidas por semana (ver SPEC.md, punto 5)."""
    PRODUCTOS = {"suprema de pollo": [producto("Suprema de pollo 1 kg", 9000, 1000)],
                 "carré de cerdo": [producto("Carré de cerdo 1 kg", 9000, 1000)],
                 "carne picada": [producto("Carne picada 1 kg", 9000, 1000)],
                 "huevo": [producto("Huevo x 12 un", 3000, 12, "un")]}
    F = dict(dias=["lunes", "martes", "miercoles", "jueves"])   # 2 cocciones de 2 comidas.

    def ids(self, recetas, **kwargs):
        f = formulario(**dict(self.F, **kwargs))
        r = armar_plan(recetas, f, Catalogo([SuperFalso("Carrefour", self.PRODUCTOS)]))
        return {c.receta["id"] for c in r.plan.cocciones}

    def test_la_misma_proteina_no_mas_de_dos_comidas(self):
        # Pollo dos veces serían 4 comidas de pollo: va pollo y huevo aunque el huevo tenga menos nivel.
        pollo_a = receta("pollo-a", [ing("suprema de pollo", 200)], nivel=3, guarnicion="arroz")
        pollo_b = receta("pollo-b", [ing("suprema de pollo", 150)], nivel=3, guarnicion="puré")
        huevo = receta("huevo", [ing("huevo", 2, "un")], nivel=2, guarnicion="ensalada")
        ids = self.ids([pollo_a, pollo_b, huevo])
        self.assertIn("huevo", ids)
        self.assertEqual(len(ids & {"pollo-a", "pollo-b"}), 1)

    def test_la_misma_guarnicion_no_mas_de_dos_comidas(self):
        con_pure_1 = receta("vaca-pure", [ing("carne picada", 150)], nivel=3, guarnicion="puré")
        con_pure_2 = receta("pollo-pure", [ing("suprema de pollo", 150)], nivel=3, guarnicion="puré")
        con_arroz = receta("cerdo-arroz", [ing("carré de cerdo", 150)], nivel=2, guarnicion="arroz")
        ids = self.ids([con_pure_1, con_pure_2, con_arroz])
        self.assertIn("cerdo-arroz", ids)

    def test_si_no_se_puede_igual_arma_el_plan(self):
        pollo_a = receta("pollo-a", [ing("suprema de pollo", 200)], guarnicion="puré")
        pollo_b = receta("pollo-b", [ing("suprema de pollo", 150)], guarnicion="puré")
        self.assertEqual(self.ids([pollo_a, pollo_b]), {"pollo-a", "pollo-b"})

    def test_entre_popularidad_2_y_3_manda_la_variedad(self):
        pollo_a = receta("pollo-a", [ing("suprema de pollo", 200)], popularidad=3, guarnicion="arroz")
        pollo_b = receta("pollo-b", [ing("suprema de pollo", 150)], popularidad=3, guarnicion="puré")
        cerdo = receta("cerdo", [ing("carré de cerdo", 150)], popularidad=2, guarnicion="ensalada")
        self.assertIn("cerdo", self.ids([pollo_a, pollo_b, cerdo]))

    def test_la_popularidad_1_sigue_siendo_filtro(self):
        # Aunque varíe la proteína, la de popularidad 1 no entra si hay otra (se repite el pollo).
        pollo_a = receta("pollo-a", [ing("suprema de pollo", 200)], popularidad=3, guarnicion="arroz")
        pollo_b = receta("pollo-b", [ing("suprema de pollo", 150)], popularidad=3, guarnicion="puré")
        rara = receta("rara", [ing("carré de cerdo", 150)], popularidad=1, guarnicion="ensalada")
        self.assertEqual(self.ids([pollo_a, pollo_b, rara]), {"pollo-a", "pollo-b"})
        # Con fit, la rara fit cuenta como 2 y entra por variedad.
        rara_fit = dict(rara, fit=True)
        pollo_a, pollo_b = dict(pollo_a, fit=True), dict(pollo_b, fit=True)
        self.assertIn("rara", self.ids([pollo_a, pollo_b, rara_fit], fit=True))

    def test_caso_del_spec_con_recetas_reales(self):
        from food_planner.plan import variedad
        from food_planner.recetas import cargar_recetas
        for comidas in (["cena"], ["almuerzo", "cena"]):
            with self.subTest(comidas=comidas):
                f = formulario(dias=["lunes", "martes", "miercoles", "jueves", "viernes"], comidas=comidas,
                               electrodomesticos={"hornalla", "microondas"}, alergias={"mani"},
                               no_le_gusta=["cebolla"], presupuesto=200000)
                r = armar_plan(cargar_recetas(), f, Catalogo([SuperDeTodo()]))
                self.assertEqual(r.plan.sin_comida, [])
                self.assertEqual(variedad([(c.receta, c.comidas) for c in r.plan.cocciones])[0], 0)
                self.assertTrue(all(c.receta["popularidad"] >= 2 for c in r.plan.cocciones))


class TestFavoritos(unittest.TestCase):
    def test_incluye_el_favorito_si_entra(self):
        f = formulario(favoritos=["milanesa"])
        r = armar_plan([ARROZ, BIFE, MILANESA], f, catalogo())
        self.assertIn("milanesa", [c.receta["id"] for c in r.plan.cocciones])
        self.assertEqual(r.favoritas, {"milanesa"})

    def test_favorito_por_ingrediente(self):
        f = formulario(favoritos=["pollo"], dias=["lunes", "martes", "miercoles", "jueves"], presupuesto=9000)
        r = armar_plan([ARROZ, FIDEOS, POLLO, BIFE], f, catalogo())
        self.assertIn("pollo", [c.receta["id"] for c in r.plan.cocciones])
        self.assertNotIn("bife", [c.receta["id"] for c in r.plan.cocciones])

    def test_favorito_que_no_entra_en_el_presupuesto(self):
        f = formulario(favoritos=["milanesa"], presupuesto=2000)
        r = armar_plan([ARROZ, MILANESA], f, catalogo())
        self.assertEqual([c.receta["id"] for c in r.plan.cocciones], ["arroz"])
        self.assertIn('Tu favorito "milanesa" no entró en el presupuesto.', r.avisos)

    def test_favorito_con_alergia_no_entra(self):
        f = formulario(favoritos=["maní"], alergias={"mani"})
        r = armar_plan([ARROZ, MANI], f, catalogo())
        self.assertNotIn("mani", [c.receta["id"] for c in r.plan.cocciones])
        self.assertTrue(any(a.startswith('Tu favorito "maní" no entra: maní tiene mani') for a in r.avisos), r.avisos)

    def test_favorito_con_electrodomestico_que_no_tiene(self):
        horno = receta("tarta", [ing("papa", 100)], electrodomesticos=["horno"], nombre="Tarta de papa")
        r = armar_plan([ARROZ, horno], formulario(favoritos=["tarta"]), catalogo())
        self.assertIn('Tu favorito "tarta" no entra: necesita horno.', r.avisos)

    def test_favorito_que_no_esta_en_la_base(self):
        r = armar_plan([ARROZ], formulario(favoritos=["sushi"]), catalogo())
        self.assertIn('Todavía no tenemos recetas con "sushi".', r.avisos)

    def test_favorito_al_que_le_falta_un_producto(self):
        sin = receta("pescado", [ing("merluza", 200)], nombre="Merluza al horno")
        r = armar_plan([ARROZ, sin], formulario(favoritos=["merluza"]), catalogo())
        self.assertIn('A tu favorito "merluza" le falta un producto en el súper: mirá las preguntas de abajo.', r.avisos)

    def test_favorito_pasa_antes_que_el_nivel(self):
        # Milanesa (nivel 2, favorita) le gana al bife (nivel 3) aunque el bife sea "más completo".
        f = formulario(favoritos=["milanesa"], dias=["lunes"])
        r = armar_plan([ARROZ, BIFE, MILANESA], f, catalogo())
        self.assertEqual([c.receta["id"] for c in r.plan.cocciones], ["milanesa"])


class TestCasoDelSpecConMasPlata(unittest.TestCase):
    """El caso del spec con recetas reales: almuerzo y cena, y el plan mejora con más plata."""

    def test_almuerzo_y_cena_con_recetas_reales(self):
        from food_planner.recetas import cargar_recetas
        f = formulario(dias=["lunes", "martes", "miercoles", "jueves", "viernes"], comidas=["almuerzo", "cena"],
                       electrodomesticos={"hornalla", "microondas"}, alergias={"mani"}, no_le_gusta=["cebolla"],
                       presupuesto=200000)
        r = armar_plan(cargar_recetas(), f, Catalogo([SuperDeTodo()]))
        self.assertEqual(r.plan.sin_comida, [])
        for dia, ids in recetas_por_dia(r.plan).items():
            self.assertEqual(len(ids), len(set(ids)), dia)
        for c in r.plan.cocciones:
            self.assertLessEqual(len({x.dia for x in c.comidas}), 2)
            if len(c.comidas) == 2:
                self.assertEqual(c.comidas[0].comida, c.comidas[1].comida)

    def test_mas_plata_mejor_plan(self):
        from food_planner.recetas import cargar_recetas
        recetas = cargar_recetas()
        anterior = None
        for presupuesto in (20000, 40000, 80000):
            f = formulario(dias=["lunes", "martes", "miercoles", "jueves", "viernes"],
                           electrodomesticos={"hornalla", "microondas"}, alergias={"mani"}, no_le_gusta=["cebolla"],
                           presupuesto=presupuesto, favoritos=["milanesa"])
            r = armar_plan(recetas, f, Catalogo([SuperDeTodo()]))
            self.assertLessEqual(r.plan.total, presupuesto)
            actual = puntaje([(c.receta, c.comidas) for c in r.plan.cocciones], {"milanesa": r.favoritas})
            if anterior is not None:
                self.assertGreaterEqual(actual, anterior, presupuesto)
            anterior = actual
        self.assertTrue(any("milanesa" in c.receta["id"] for c in r.plan.cocciones))


if __name__ == "__main__":
    unittest.main()


class TestPopularidad(unittest.TestCase):
    """Popularidad: pesa justo después de los favoritos; las de popularidad 1 solo si no hay otra opción o si es fit."""
    LENTEJAS = receta("hamburguesa-lentejas", [ing("arroz", 80)], nivel=3, popularidad=1, fit=True,
                      nombre="Hamburguesas de lentejas")
    TUCO = receta("fideos-tuco", [ing("fideos", 100)], nivel=1, popularidad=3, fit=True, nombre="Fideos con tuco")
    MILANESA = receta("milanesa-pop", [ing("carne", 180)], nivel=3, popularidad=3, nombre="Milanesas con puré")

    def ids(self, recetas, **kwargs):
        r = armar_plan(recetas, formulario(**kwargs), catalogo())
        return [c.receta["id"] for c in r.plan.cocciones], r

    def test_la_poco_comun_no_sale_si_hay_otra(self):
        # La hamburguesa de lentejas es más barata y de más nivel, pero los fideos con tuco son más populares.
        self.assertEqual(self.ids([self.LENTEJAS, self.TUCO])[0], ["fideos-tuco"])

    def test_la_poco_comun_sale_si_no_hay_otra(self):
        self.assertEqual(self.ids([self.LENTEJAS])[0], ["hamburguesa-lentejas"])

    def test_la_poco_comun_sale_si_no_alcanza_para_otra(self):
        # Con $1.000 solo entra el arroz de la hamburguesa de lentejas (la milanesa sale $15.000).
        ids, r = self.ids([self.LENTEJAS, self.MILANESA], presupuesto=1000)
        self.assertEqual(ids, ["hamburguesa-lentejas"])
        self.assertLessEqual(r.plan.total, 1000)

    def test_con_fit_la_poco_comun_fit_cuenta_como_2(self):
        # Con fit, la hamburguesa de lentejas (fit, popularidad 1 → 2) le gana a una receta de popularidad 2
        # porque tiene más nivel.
        pollo = receta("pollo-simple", [ing("pollo", 100)], nivel=1, popularidad=2, fit=True)
        self.assertEqual(self.ids([self.LENTEJAS, pollo], fit=True)[0], ["hamburguesa-lentejas"])
        self.assertEqual(self.ids([self.LENTEJAS, pollo])[0], ["pollo-simple"])

    def test_la_popularidad_pasa_antes_que_la_variedad_y_el_nivel(self):
        # Fideos con tuco (nivel 1, popularidad 3) le gana a la de lentejas (nivel 3, popularidad 1),
        # aunque se repita: 2 veces es el máximo.
        f = dict(dias=["lunes", "martes", "miercoles", "jueves"])
        self.assertEqual(self.ids([self.LENTEJAS, self.TUCO], **f)[0], ["fideos-tuco", "fideos-tuco"])

    def test_el_favorito_pasa_antes_que_la_popularidad(self):
        ids, _ = self.ids([self.LENTEJAS, self.TUCO], favoritos=["lentejas"])
        self.assertEqual(ids, ["hamburguesa-lentejas"])


class TestCambiar(unittest.TestCase):
    """Botón "cambiar": otra receta válida que entre en el presupuesto, sin tocar las demás."""
    RECETAS = [ARROZ, FIDEOS, PAPAS, BIFE, POLLO]
    F = dict(dias=["lunes", "martes", "miercoles", "jueves"])

    def asignacion(self, r):
        return [(c.receta["id"], c.comidas) for c in r.plan.cocciones]

    def test_cambia_solo_esa_coccion(self):
        from food_planner.plan import cambiar_receta
        f = formulario(presupuesto=100000, **self.F)
        r = armar_plan(self.RECETAS, f, catalogo())
        antes = self.asignacion(r)
        nuevo = cambiar_receta(self.RECETAS, f, catalogo(), antes, 0)
        despues = self.asignacion(nuevo)
        self.assertNotEqual(despues[0][0], antes[0][0])
        self.assertEqual(despues[0][1], antes[0][1])           # Mismas comidas.
        self.assertEqual(despues[1], antes[1])                 # La otra no cambia.
        self.assertLessEqual(nuevo.plan.total, f.presupuesto)
        # La lista de compras se arma con la receta nueva.
        self.assertTrue(any(despues[0][0].capitalize() in item.recetas for item in nuevo.plan.lista))

    def test_no_repite_las_ya_descartadas(self):
        from food_planner.plan import cambiar_receta
        f = formulario(presupuesto=100000, **self.F)
        r = armar_plan(self.RECETAS, f, catalogo())
        asignacion, vistas = self.asignacion(r), {self.asignacion(r)[0][0]}
        while True:
            try:
                r = cambiar_receta(self.RECETAS, f, catalogo(), asignacion, 0, descartar=vistas)
            except ValueError:
                break
            asignacion = self.asignacion(r)
            self.assertNotIn(asignacion[0][0], vistas)
            vistas.add(asignacion[0][0])
        # Pasaron todas las que se pueden poner ahí: todas menos la de la otra cocción... salvo que entre 2 veces.
        self.assertGreaterEqual(len(vistas), 4)

    def test_respeta_el_presupuesto_y_avisa_si_no_hay_otra(self):
        from food_planner.plan import SinOtraReceta, cambiar_receta
        f = formulario(presupuesto=2500, **self.F)
        r = armar_plan(self.RECETAS, f, catalogo())
        with self.assertRaises(SinOtraReceta) as error:
            # Con $2.500 no entran bife ni pollo; papas y fideos ya se descartaron.
            cambiar_receta(self.RECETAS, f, catalogo(), self.asignacion(r), 0, descartar={"papas", "fideos"})
        self.assertIn("La dejamos como estaba", str(error.exception))

    def test_respeta_alergias_y_el_mismo_dia(self):
        from food_planner.plan import cambiar_receta
        f = formulario(presupuesto=100000, alergias={"mani"}, comidas=["almuerzo", "cena"], dias=["lunes", "martes"])
        recetas = [ARROZ, FIDEOS, PAPAS, MANI]
        r = armar_plan(recetas, f, catalogo())
        nuevo = cambiar_receta(recetas, f, catalogo(), self.asignacion(r), 0)
        ids = [x for x, _ in self.asignacion(nuevo)]
        self.assertNotIn("mani", ids)
        self.assertEqual(len(set(ids)), 2)   # Almuerzo y cena siguen siendo distintos.

    def test_asignacion_invalida(self):
        from food_planner.plan import cambiar_receta
        f = formulario(**self.F)
        with self.assertRaises(ValueError):
            cambiar_receta(self.RECETAS, f, catalogo(), [("no-existe", [Comida("lunes", "cena")])], 0)
        with self.assertRaises(ValueError):
            cambiar_receta(self.RECETAS, f, catalogo(), [("arroz", [Comida("lunes", "cena")])], 3)


class TestBusquedaConVariosCambios(unittest.TestCase):
    """Cambiar de a una receta se puede trabar; se prueban cambios de varias a la vez (ver SPEC.md, punto 5)."""
    PRODUCTOS = {"arroz": [producto("Arroz 1 kg", 1000, 1000)],
                 "fideos": [producto("Fideos 500 g", 800, 500)],
                 "zapallo": [producto("Zapallo 1 kg", 10000, 1000)]}
    ARROZ = receta("arroz-solo", [ing("arroz", 100)], nivel=1)
    FIDEOS = receta("fideos-solos", [ing("fideos", 100)], nivel=1)
    # Las dos usan medio kilo de zapallo: juntas comparten el paquete de 1 kg ($10.000), solas pagan el kilo entero.
    SOPA = receta("sopa-zapallo", [ing("zapallo", 250)], nivel=3)
    TARTA = receta("tarta-zapallo", [ing("zapallo", 250)], nivel=3)

    def armar(self):
        f = formulario(presupuesto=10500, comidas=["almuerzo", "cena"], dias=["lunes", "martes"])
        return armar_plan([self.ARROZ, self.FIDEOS, self.SOPA, self.TARTA], f,
                          Catalogo([SuperFalso("Carrefour", self.PRODUCTOS)]))

    def test_encuentra_un_plan_que_pide_cambiar_dos_recetas_juntas(self):
        from food_planner.plan import _Armado, _asignar, _mejorar
        # De a una no se puede: zapallo + arroz o zapallo + fideos se pasan de $10.500.
        f = formulario(presupuesto=10500, comidas=["almuerzo", "cena"], dias=["lunes", "martes"])
        recetas = [self.ARROZ, self.FIDEOS, self.SOPA, self.TARTA]
        a = _Armado(recetas, f, Catalogo([SuperFalso("Carrefour", self.PRODUCTOS)]))
        inicial = _asignar(agrupar_de_a_dos(a.comidas), a.candidatas)
        de_a_una, _ = _mejorar(inicial, a.candidatas, a.total_de, f.presupuesto, a.puntaje_de)
        self.assertEqual({r["id"] for r, _ in de_a_una}, {"arroz-solo", "fideos-solos"})
        # Cambiando las dos juntas sí: comparten el paquete de zapallo.
        r = self.armar()
        self.assertEqual({c.receta["id"] for c in r.plan.cocciones}, {"sopa-zapallo", "tarta-zapallo"})
        self.assertLessEqual(r.plan.total, 10500)

    def test_da_siempre_el_mismo_plan(self):
        planes = {tuple(c.receta["id"] for c in self.armar().plan.cocciones) for _ in range(3)}
        self.assertEqual(len(planes), 1)

    def test_respeta_el_tope_de_tiempo(self):
        import time
        from food_planner.plan import _Armado, _asignar, _buscar
        f = formulario(presupuesto=10500, comidas=["almuerzo", "cena"], dias=["lunes", "martes"])
        a = _Armado([self.ARROZ, self.FIDEOS, self.SOPA, self.TARTA], f,
                    Catalogo([SuperFalso("Carrefour", self.PRODUCTOS)]))
        inicial = _asignar(agrupar_de_a_dos(a.comidas), a.candidatas)
        t0 = time.monotonic()
        _buscar(inicial, a.candidatas, a.total_de, f.presupuesto, a.puntaje_de, segundos=0)
        self.assertLess(time.monotonic() - t0, 1)


class TestCuantoMasParaLaVariedad(unittest.TestCase):
    """Si por la plata se pasa del límite de variedad, avisa cuánto más haría falta (redondeado a miles)."""
    PRODUCTOS = {"suprema de pollo": [producto("Suprema de pollo 1 kg", 9000, 1000)],
                 "carré de cerdo": [producto("Carré de cerdo 1 kg", 20000, 1000)]}
    POLLO_A = receta("pollo-a", [ing("suprema de pollo", 200)], guarnicion="arroz")
    POLLO_B = receta("pollo-b", [ing("suprema de pollo", 150)], guarnicion="puré")
    CERDO = receta("cerdo", [ing("carré de cerdo", 150)], guarnicion="ensalada")

    def armar(self, presupuesto, recetas=None):
        f = formulario(presupuesto=presupuesto, dias=["lunes", "martes", "miercoles", "jueves"])
        return armar_plan(recetas or [self.POLLO_A, self.POLLO_B, self.CERDO], f,
                          Catalogo([SuperFalso("Carrefour", self.PRODUCTOS)]))

    def test_avisa_cuanto_mas_haria_falta(self):
        # Con $15.000 solo entra pollo las 4 comidas ($9.000). Pollo + cerdo sale $29.000: faltan $14.000.
        r = self.armar(15000)
        self.assertEqual({c.receta["id"] for c in r.plan.cocciones}, {"pollo-a", "pollo-b"})
        self.assertEqual(r.mas_para_variedad, 14000)
        self.assertIn("Con $14.000 más, el plan no repite ninguna proteína ni guarnición más de 2 veces por semana.",
                      r.avisos)

    def test_con_esa_plata_el_plan_ya_no_repite(self):
        r = self.armar(15000 + 14000)
        self.assertIn("cerdo", {c.receta["id"] for c in r.plan.cocciones})
        self.assertIsNone(r.mas_para_variedad)
        self.assertFalse(any("más, el plan no repite" in a for a in r.avisos))

    def test_no_avisa_si_ni_con_mas_plata_se_puede(self):
        r = self.armar(100000, [self.POLLO_A, self.POLLO_B])
        self.assertIsNone(r.mas_para_variedad)
        self.assertFalse(any("más, el plan no repite" in a for a in r.avisos))

    def test_no_avisa_si_no_alcanza_para_la_semana(self):
        r = self.armar(5000)
        self.assertFalse(r.alcanza)
        self.assertIsNone(r.mas_para_variedad)
