import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from food_planner.precios import Producto, SuperVtex, carrefour, coincide, dia, elegir_producto
from food_planner.precios.cantidades import cantidad_por_medida, leer_cantidad
from food_planner.precios.guardado import guardar_consulta


def producto(nombre, precio, cantidad, unidad, disponible=True, lista=None):
    return Producto("Prueba", nombre, nombre, precio, lista or precio, cantidad, unidad,
                    disponible, "2026-12-14T21:00:00-03:00", "Palermo (CP 1425)")


class TestCantidades(unittest.TestCase):
    def test_nombres_reales(self):
        casos = {
            "Arroz Largo Fino 00000 Dia 1 Kg.": (1000, "g"),
            "Fideos Mostachol Favorita 500 Gr.": (500, "g"),
            "Huevos Frescos Santa Rita Blanco Grande 30 Un.": (30, "un"),
            "Huevos de Gallina Avicoper 6 Ud.": (6, "un"),
            "Huevos blancos Avicoper 30 uni": (30, "un"),
            "Arroz yamaní 400 grs": (400, "g"),
            "Capelletini LUCCHETTI Carne Paq 500 Grm": (500, "g"),
            "Aceite de girasol Natura 1,5 L": (1500, "ml"),
            "Leche entera 1 lt": (1000, "ml"),
            "Huevos frescos blancos Carrefour 12 u.": (12, "un"),
            "Yogur bebible x 6 200 g": (1200, "g"),
            "Papas Fritas Acanaladas Pehuamar X 135 Gr.": (135, "g"),
            "Pimiento rojo x unidad": (1, "un"),
            "Tapas para pascualinas Carrefour Classic x 2 un": (2, "un"),
        }
        for nombre, esperado in casos.items():
            with self.subTest(nombre=nombre):
                self.assertEqual(leer_cantidad(nombre), esperado)

    def test_sin_cantidad(self):
        self.assertIsNone(leer_cantidad("Fideos Mostachol La Providencia"))

    def test_no_confunde_palabras(self):
        # "00000" del arroz no es una cantidad, ni la "l" de "Gallo".
        self.assertEqual(leer_cantidad("Arroz doble Gallo 500 g"), (500, "g"))

    def test_por_medida(self):
        self.assertEqual(cantidad_por_medida("kg", 0.5), (500, "g"))
        self.assertIsNone(cantidad_por_medida("un", 1))


class TestCoincide(unittest.TestCase):
    def test_coincide(self):
        self.assertTrue(coincide("Huevo blanco El Mercado carton 30 uni", "huevos"))
        self.assertTrue(coincide("Fideos tallarines Matarazzo 500 grs", "fideos"))
        self.assertTrue(coincide("Arroz largo fino Molinos Ala 1 kg.", "arroz"))
        self.assertTrue(coincide("Aceite de girasol Natura 1,5 L", "aceite de girasol"))
        self.assertTrue(coincide("Limones x kg", "limón"))

    def test_no_coincide(self):
        self.assertFalse(coincide("Fideo Al Huevo Fetuccine Rina 500g", "huevos"))
        self.assertFalse(coincide("Arrocera Eléctrica Gadnic", "arroz"))
        self.assertFalse(coincide("Huevos de pascuas para pintar", "huevos de gallina"))
        self.assertFalse(coincide("Nestum Arroz 225 grs", "arroz"))
        self.assertFalse(coincide("Arroz", "arroz integral"))


class TestElegirProducto(unittest.TestCase):
    def test_elige_el_mas_barato_por_kilo_con_dos_alternativas(self):
        productos = [
            producto("Arroz Ala 1 Kg", 1750, 1000, "g"),
            producto("Arroz Dia 1 Kg", 1033.5, 1000, "g"),
            producto("Arroz Yamani 400 g", 900, 400, "g"),        # más barato en total, más caro por kilo
            producto("Arroz Gallo 500 g", 1100, 500, "g"),
            producto("Arrocera Eléctrica", 50000, 1, "un"),
        ]
        e = elegir_producto(productos, "arroz", "g")
        self.assertEqual(e.elegido.nombre, "Arroz Dia 1 Kg")
        self.assertEqual([p.nombre for p in e.alternativas], ["Arroz Ala 1 Kg", "Arroz Gallo 500 g"])

    def test_por_unidad(self):
        productos = [
            producto("Huevos 6 Un", 2249, 6, "un"),
            producto("Huevos 30 Un", 7990, 30, "un"),
            producto("Fideo al huevo 500 g", 900, 500, "g"),
        ]
        e = elegir_producto(productos, "huevos", "un")
        self.assertEqual(e.elegido.nombre, "Huevos 30 Un")
        self.assertEqual(len(e.alternativas), 1)

    def test_descarta_sin_stock_sin_precio_y_sin_cantidad(self):
        productos = [
            producto("Fideos sin stock 500 g", 100, 500, "g", disponible=False),
            producto("Fideos sin precio 500 g", None, 500, "g"),
            producto("Fideos sin cantidad", 50, None, None),
            producto("Fideos buenos 500 g", 1200, 500, "g"),
        ]
        e = elegir_producto(productos, "fideos", "g")
        self.assertEqual(e.elegido.nombre, "Fideos buenos 500 g")
        self.assertEqual(e.alternativas, [])

    def test_no_encontrado(self):
        e = elegir_producto([producto("Arroz 1 kg", 1000, 1000, "g")], "quinoa")
        self.assertFalse(e.encontrado)
        self.assertIsNone(e.elegido)

    def test_descarta_otra_unidad(self):
        e = elegir_producto([producto("Leche 1 kg en polvo", 100, 1000, "g")], "leche", "ml")
        self.assertFalse(e.encontrado)

    def test_excluir(self):
        productos = [
            producto("Papas fritas McCain 400 g", 900, 400, "g"),
            producto("Papas bastón congeladas 700 g", 1000, 700, "g"),
            producto("Papa negra x kg", 1990, 1000, "g"),
        ]
        e = elegir_producto(productos, "papa", "g", excluir=["fritas", "congelada"])
        self.assertEqual(e.elegido.nombre, "Papa negra x kg")
        self.assertEqual(e.alternativas, [])

    def test_compara_unidades_con_gramos(self):
        productos = [
            producto("Tapas para tarta x 2 un", 2350, 2, "un"),     # $1.175 por tapa
            producto("Tapa para tarta 400 g", 2200, 400, "g"),      # 2 tapas de 200 g: $1.100 por tapa
        ]
        e = elegir_producto(productos, "tapa para tarta", "un", gramos_por_unidad=200)
        self.assertEqual(e.elegido.nombre, "Tapa para tarta 400 g")
        self.assertEqual(len(e.alternativas), 1)
        # Sin el dato de gramos por unidad, el de gramos no se puede comparar.
        e = elegir_producto(productos, "tapa para tarta", "un")
        self.assertEqual(e.elegido.nombre, "Tapas para tarta x 2 un")
        self.assertEqual(e.alternativas, [])

    def test_oferta(self):
        self.assertTrue(producto("A", 1033.5, 1000, "g", lista=1590).en_oferta)
        self.assertFalse(producto("A", 1590, 1000, "g").en_oferta)


BUSQUEDA = {"products": [
    {"productName": "Arroz largo fino Molinos Ala 1 kg.", "linkText": "arroz-ala", "items": [{
        "itemId": "14192", "measurementUnit": "un", "unitMultiplier": 1,
        "sellers": [{"sellerId": "1", "commertialOffer": {"Price": 2200, "ListPrice": 2200, "AvailableQuantity": 99}}]}]},
    {"productName": "Arroz Yamani 400 Gr", "items": [{
        "itemId": "555", "sellers": [{"sellerId": "1", "commertialOffer": {
            "Price": 3999, "ListPrice": 330496, "AvailableQuantity": 10}}]}]},
    {"productName": "Arrocera de otro vendedor", "items": [{
        "itemId": "999", "sellers": [{"sellerId": "Externo", "commertialOffer": {"Price": 86599, "AvailableQuantity": 1}}]}]},
]}


class FalsoVtex:
    def __init__(self, simulacion=None, falla_simulacion=False):
        self.simulacion = simulacion
        self.falla_simulacion = falla_simulacion
        self.urls = []

    def __call__(self, url, cuerpo=None):
        self.urls.append((url, cuerpo))
        if "/regions" in url:
            return [{"id": "REGION_PALERMO"}]
        if "/intelligent-search/" in url:
            return BUSQUEDA
        if "/simulation" in url:
            if self.falla_simulacion:
                raise OSError("sin conexión")
            return self.simulacion
        raise AssertionError(url)


def super_falso(pedir):
    return SuperVtex("Prueba", "super.test", pedir_json=pedir,
                     ahora=lambda: datetime.fromisoformat("2026-12-14T21:00:00-03:00"))


class TestSuperVtex(unittest.TestCase):
    def test_busca_con_zona_y_confirma_precio(self):
        pedir = FalsoVtex(simulacion={"items": [
            {"id": "14192", "sellingPrice": 180000, "listPrice": 220000, "availability": "available"},
            {"id": "555", "sellingPrice": 399900, "listPrice": 399900, "availability": "withoutStock"},
        ]})
        productos = super_falso(pedir).buscar("arroz")

        busqueda = next(u for u, _ in pedir.urls if "intelligent-search" in u)
        self.assertIn("regionId=REGION_PALERMO", busqueda)
        _, cuerpo = next(x for x in pedir.urls if "simulation" in x[0])
        self.assertEqual(cuerpo["postalCode"], "1425")

        # El producto del vendedor externo no entra.
        self.assertEqual([p.sku for p in productos], ["14192", "555"])
        ala, yamani = productos
        self.assertEqual((ala.precio, ala.precio_lista, ala.en_oferta), (1800, 2200, True))
        self.assertEqual((ala.cantidad, ala.unidad), (1000, "g"))
        self.assertEqual(ala.zona, "Palermo (CP 1425)")
        self.assertEqual(ala.fecha_consulta, "2026-12-14T21:00:00-03:00")
        self.assertFalse(yamani.disponible)

    def test_precio_de_lista_absurdo_se_ignora(self):
        productos = super_falso(FalsoVtex(falla_simulacion=True)).buscar("arroz")
        yamani = productos[1]
        self.assertEqual(yamani.precio_lista, 3999)

    def test_si_falla_la_simulacion_avisa(self):
        productos = super_falso(FalsoVtex(falla_simulacion=True)).buscar("arroz")
        self.assertEqual(productos[0].precio, 2200)
        self.assertIn("no se pudo confirmar la zona", productos[0].zona)

    def test_producto_que_no_vuelve_en_la_simulacion_queda_sin_stock(self):
        productos = super_falso(FalsoVtex(simulacion={"items": []})).buscar("arroz")
        self.assertFalse(any(p.disponible for p in productos))


ZANAHORIA = {"products": [{"productName": "Zanahoria x kg.", "items": [{
    "itemId": "77", "measurementUnit": "kg", "unitMultiplier": 0.5,
    "sellers": [{"sellerId": "1", "commertialOffer": {"Price": 1599, "ListPrice": 1599, "AvailableQuantity": 50}}]}]}]}


class TestProductosPorPeso(unittest.TestCase):
    """Carrefour vende la zanahoria de a 500 g: la búsqueda y el listPrice vienen por kilo."""

    def buscar(self, simulacion):
        def pedir(url, cuerpo=None):
            if "/regions" in url:
                return [{"id": "R"}]
            if "intelligent-search" in url:
                return ZANAHORIA
            if simulacion is None:
                raise OSError("sin conexión")
            return simulacion
        return SuperVtex("Prueba", "super.test", pedir_json=pedir).buscar("zanahoria")[0]

    def test_simulacion_sin_oferta_falsa(self):
        p = self.buscar({"items": [{"id": "77", "price": 139900, "listPrice": 139900, "sellingPrice": 69950,
                                    "unitMultiplier": 0.5, "measurementUnit": "kg", "availability": "available"}]})
        self.assertEqual((p.cantidad, p.unidad), (500, "g"))
        self.assertEqual((p.precio, p.precio_lista), (699.5, 699.5))
        self.assertFalse(p.en_oferta)
        self.assertEqual(p.precio_por_unidad, 1399)

    def test_simulacion_con_oferta_real(self):
        p = self.buscar({"items": [{"id": "77", "price": 120000, "listPrice": 139900, "sellingPrice": 60000,
                                    "unitMultiplier": 0.5, "availability": "available"}]})
        self.assertEqual((p.precio, p.precio_lista), (600, 699.5))
        self.assertTrue(p.en_oferta)

    def test_sin_simulacion_el_precio_de_busqueda_se_pasa_a_lo_que_se_vende(self):
        p = self.buscar(None)
        self.assertEqual((p.precio, p.cantidad), (799.5, 500))
        self.assertEqual(p.precio_por_unidad, 1599)


def polenta(nombre, sku, colecciones):
    return {"productName": nombre, "productClusters": [{"id": str(i), "name": c} for i, c in enumerate(colecciones)],
            "items": [{"itemId": sku, "sellers": [{"sellerId": "1", "commertialOffer": {
                "Price": 900, "ListPrice": 900, "AvailableQuantity": 10}}]}]}


BUSQUEDA_POLENTA = {"products": [
    polenta("Polenta instantánea Presto Pronta 490 g", "1", ["Sin TACC", "Almacén"]),
    polenta("Polenta orgánica Dicomere 450 g", "2", ["Hasta 25% OFF en seleccionados de Productos SIN TACC"]),
    polenta("Polenta Sin TACC Marca 500 g", "3", []),
    polenta("Polenta común 500 g", "4", ["sin tacc"]),   # No es el nombre exacto de la colección.
]}


class TestColeccionSinTacc(unittest.TestCase):
    def buscar(self, crear):
        pedir = lambda url, cuerpo=None: ([{"id": "R"}] if "/regions" in url else
                                          BUSQUEDA_POLENTA if "intelligent-search" in url else
                                          {"items": [{"id": s, "sellingPrice": 90000, "listPrice": 90000,
                                                      "availability": "available"} for s in "1234"]})
        return {p.sku: p.sin_tacc for p in crear(pedir_json=pedir).buscar("polenta")}

    def test_carrefour_usa_solo_la_coleccion_exacta(self):
        self.assertEqual(self.buscar(carrefour), {"1": True, "2": False, "3": True, "4": False})

    def test_dia_no_tiene_coleccion_solo_cuenta_el_nombre(self):
        self.assertEqual(self.buscar(dia), {"1": False, "2": False, "3": True, "4": False})

    def test_eleccion_para_celiacos_acepta_la_coleccion(self):
        con_coleccion = producto("Polenta Presto Pronta 490 g", 1000, 490, "g")
        con_coleccion.sin_tacc = True
        sin_marca = producto("Polenta común 500 g", 500, 500, "g")
        e = elegir_producto([con_coleccion, sin_marca], "polenta", "g", solo_sin_tacc=True)
        self.assertEqual(e.elegido.nombre, "Polenta Presto Pronta 490 g")
        self.assertEqual(e.alternativas, [])


class TestGuardado(unittest.TestCase):
    def test_guarda_con_fecha(self):
        with tempfile.TemporaryDirectory() as carpeta:
            archivo = Path(carpeta) / "precios.json"
            guardar_consulta("Día", "arroz", [producto("Arroz 1 kg", 1000, 1000, "g")], archivo)
            guardar_consulta("Carrefour", "arroz", [], archivo)
            datos = json.loads(archivo.read_text(encoding="utf-8"))
            self.assertEqual(datos["Día"]["arroz"][0]["fecha_consulta"], "2026-12-14T21:00:00-03:00")
            self.assertEqual(datos["Carrefour"]["arroz"], [])


if __name__ == "__main__":
    unittest.main()
