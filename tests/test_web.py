import json
import threading
import unittest
import urllib.error
import urllib.request

from food_planner.precios.cache import SuperConCache, precargar
from food_planner.web.servidor import App, crear_servidor
from tests.test_plan import SuperFalso, ing, producto, receta

PRODUCTOS = {
    "arroz": [producto("Arroz 1 kg", 1000, 1000)],
    "cebolla": [producto("Cebolla 1 kg", 800, 1000)],
    "huevo": [producto("Huevos 6 un", 1500, 6, "un")],
    "aceite": [producto("Aceite 1,5 l", 4000, 1500, "ml")],
}
RECETAS = [
    receta("arroz", [ing("arroz", 100), ing("cebolla", 40), ing("aceite", 10, "ml", basico=True)],
           pasos=["Hervir el arroz.", "Servir."]),
    receta("revuelto", [ing("huevo", 2, "un"), ing("cebolla", 40)]),
    receta("guiso", [ing("lentejas", 80), ing("cebolla", 40)]),   # No hay lentejas: se pregunta.
]
FORMULARIO = {"presupuesto": 20000, "personas": 1, "dias": ["lunes", "martes", "miercoles", "jueves"],
              "comidas": ["cena"], "electrodomesticos": ["hornalla"], "alergias": ["mani"],
              "basicos_en_casa": [], "supermercados": ["Carrefour"]}


class TestServidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        supers = {"Carrefour": SuperFalso("Carrefour", PRODUCTOS),
                  "Día": SuperFalso("Día", {"lentejas": [producto("Lentejas 400 g", 1600, 400, supermercado="Día")]})}
        cls.servidor = crear_servidor(App(supers, RECETAS, al_buscar=None, registrar=False), puerto=0)
        cls.base = f"http://127.0.0.1:{cls.servidor.server_address[1]}"
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def test_no_se_abren_dos_copias_en_el_mismo_puerto(self):
        with self.assertRaises(OSError):
            crear_servidor(App({}, RECETAS, al_buscar=None, registrar=False), puerto=self.servidor.server_address[1])

    def get(self, ruta):
        with urllib.request.urlopen(self.base + ruta) as r:
            return r.status, r.headers.get("Content-Type"), r.read().decode("utf-8")

    def post(self, cuerpo, ruta="/api/plan"):
        datos = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()
        pedido = urllib.request.Request(self.base + ruta, data=datos, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(pedido) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read())

    def test_pagina(self):
        estado, tipo, html = self.get("/")
        self.assertEqual(estado, 200)
        self.assertTrue(tipo.startswith("text/html"))
        self.assertIn("Armar mi semana", html)
        self.assertIn('name="viewport"', html)
        for archivo in ("/app.js", "/estilos.css"):
            self.assertEqual(self.get(archivo)[0], 200)

    def test_no_sirve_archivos_de_afuera(self):
        for ruta in ("/../servidor.py", "/%2e%2e/servidor.py", "/no-existe.html"):
            with self.subTest(ruta=ruta), self.assertRaises(urllib.error.HTTPError) as error:
                self.get(ruta)
            self.assertEqual(error.exception.code, 404)
            error.exception.close()

    def test_opciones(self):
        _, _, cuerpo = self.get("/api/opciones")
        opciones = json.loads(cuerpo)
        self.assertEqual(opciones["supermercados"], ["Carrefour", "Día"])
        self.assertEqual(opciones["proximamente"], ["Coto", "Jumbo", "Disco", "Vea"])
        self.assertEqual(opciones["basicos"], ["aceite"])
        self.assertIn("freidora de aire", opciones["electrodomesticos"])

    def test_plan(self):
        estado, r = self.post({"formulario": FORMULARIO})
        self.assertEqual(estado, 200)
        self.assertIn("Revisá la etiqueta de cada producto: cada marca puede tener alérgenos distintos.", r["avisos"])
        self.assertEqual([m["receta"] for m in r["menu"]], ["Arroz", "Arroz", "Revuelto", "Revuelto"])
        self.assertTrue(r["menu"][0]["se_cocina"])
        self.assertEqual(r["menu"][1]["sobra_de"], "lunes (cena)")
        compras = r["compras"]
        self.assertEqual([s["supermercado"] for s in compras["por_super"]], ["Carrefour"])
        self.assertEqual(compras["total"], sum(i["costo"] for s in compras["por_super"] for i in s["items"]))
        self.assertLessEqual(compras["total"], 20000)
        arroz = compras["por_super"][0]["items"][0]["producto"]
        self.assertEqual((arroz["nombre"], arroz["contenido"]), ("Arroz 1 kg", "1000 g"))
        self.assertEqual(compras["fecha_desde"], "2026-12-14T21:00:00-03:00")
        self.assertEqual(r["recetas"][0]["pasos"], ["Hervir el arroz.", "Servir."])
        # El guiso no entró porque no hay lentejas en Carrefour: se pregunta qué hacer.
        faltante = r["faltantes"][0]
        self.assertEqual(faltante["receta_id"], "guiso")
        self.assertEqual(faltante["otro_super"], ["Día"])
        self.assertEqual(faltante["faltan"][0]["ingrediente"], "lentejas")
        self.assertIn("arroz", faltante["faltan"][0]["reemplazos"])

    def test_responder_buscar_en_el_otro_super(self):
        estado, r = self.post({"formulario": FORMULARIO, "decisiones": {"guiso": {"accion": "otro_super"}}})
        self.assertEqual(estado, 200)
        self.assertEqual(r["faltantes"], [])

    def test_cambiar(self):
        _, r = self.post({"formulario": FORMULARIO})
        self.assertEqual(r["menu"][0]["coccion"], 0)
        self.assertIn("mas_para_variedad", r)
        self.assertEqual(r["asignacion"][0], {"receta_id": "arroz", "comidas": [{"dia": "lunes", "comida": "cena"},
                                                                                {"dia": "martes", "comida": "cena"}]})
        pedido = {"formulario": FORMULARIO, "asignacion": r["asignacion"], "indice": 0, "descartar": []}
        estado, nuevo = self.post(pedido, "/api/cambiar")
        self.assertEqual(estado, 200)
        self.assertNotEqual(nuevo["asignacion"][0]["receta_id"], "arroz")
        self.assertEqual(nuevo["asignacion"][1], r["asignacion"][1])
        self.assertLessEqual(nuevo["compras"]["total"], FORMULARIO["presupuesto"])
        # Si ya se descartaron todas las otras, avisa y no cambia nada.
        estado, error = self.post(dict(pedido, descartar=["revuelto", "guiso"]), "/api/cambiar")
        self.assertEqual(estado, 409)
        self.assertIn("La dejamos como estaba", error["error"])

    def test_cambiar_con_datos_invalidos(self):
        for pedido in ({"formulario": FORMULARIO, "indice": 0},
                       {"formulario": FORMULARIO, "asignacion": [{"receta_id": "arroz", "comidas": [{"dia": "feriado", "comida": "cena"}]}], "indice": 0},
                       {"formulario": FORMULARIO, "asignacion": [{"receta_id": "arroz", "comidas": [{"dia": "lunes", "comida": "cena"}]}], "indice": "0"}):
            with self.subTest(pedido=pedido):
                estado, r = self.post(pedido, "/api/cambiar")
                self.assertEqual(estado, 400)
                self.assertTrue(r["error"])

    def test_responder_sacar(self):
        _, r = self.post({"formulario": FORMULARIO, "decisiones": {"guiso": {"accion": "sacar"}}})
        self.assertEqual(r["faltantes"], [])

    def test_errores_con_mensaje(self):
        casos = [
            b"esto no es json",
            {"formulario": dict(FORMULARIO, presupuesto="")},
            {"formulario": dict(FORMULARIO, dias=[])},
            {"formulario": dict(FORMULARIO, supermercados=["Coto"])},
            {"formulario": dict(FORMULARIO, dias="lunes")},
            {"formulario": FORMULARIO, "decisiones": {"guiso": {"accion": "reemplazar", "reemplazos": {"lentejas": "maní"}}}},
        ]
        for caso in casos:
            with self.subTest(caso=caso):
                estado, r = self.post(caso)
                self.assertEqual(estado, 400)
                self.assertTrue(r["error"])


class TestCache(unittest.TestCase):
    def test_guarda_una_hora_y_no_guarda_errores(self):
        reloj = [0]

        class Contador:
            nombre = "Prueba"
            llamadas = 0
            falla = False

            def buscar(self, termino):
                Contador.llamadas += 1
                if Contador.falla:
                    raise OSError("sin conexión")
                return [termino]

        s = SuperConCache(Contador(), duracion=3600, reloj=lambda: reloj[0])
        self.assertEqual(s.buscar("arroz"), ["arroz"])
        s.buscar("arroz")
        self.assertEqual(Contador.llamadas, 1)
        reloj[0] = 3601
        s.buscar("arroz")
        self.assertEqual(Contador.llamadas, 2)
        Contador.falla = True
        with self.assertRaises(OSError):
            s.buscar("fideos")
        Contador.falla = False
        self.assertEqual(s.buscar("fideos"), ["fideos"])

    def test_precargar_busca_todo(self):
        s = SuperFalso("Carrefour", PRODUCTOS)
        cache = SuperConCache(s)
        precargar([cache], ["arroz", "cebolla", "huevo"])
        self.assertEqual(s.busquedas, 3)
        cache.buscar("arroz")   # Ya está guardado: no vuelve a buscar.
        self.assertEqual(s.busquedas, 3)


if __name__ == "__main__":
    unittest.main()
