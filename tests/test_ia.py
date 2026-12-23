"""IA (Gemini por defecto, o Claude), sin llamarla de verdad (ver SPEC.md, "Versión 2", parte 1)."""
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace

from food_planner.decisiones import aplicar_decisiones, ingredientes_conocidos
from food_planner.formulario import Formulario
from food_planner.ia import (AsistenteClaude, AsistenteGemini, ErrorIA, LimiteIA, cargar_config, crear_asistente,
                              receta_de_la_ia)
from food_planner.web.servidor import App
from tests.test_plan import SuperFalso, ing, producto, receta

PRODUCTOS = {
    "suprema de pollo": [producto("Suprema de pollo 1 kg", 9000, 1000)],
    "arroz": [producto("Arroz 1 kg", 1000, 1000)],
    "papa": [producto("Papa 1 kg", 1200, 1000)],
    "huevo": [producto("Huevo x 12 un", 3000, 12, "un")],
    "maní": [producto("Maní 200 g", 1500, 200)],
    "batata": [producto("Batata 1 kg", 1100, 1000)],
}
# Dos recetas de pollo: con 4 cenas el pollo se repite de más, así que hace falta variedad.
POLLO_ARROZ = receta("pollo-arroz", [ing("suprema de pollo", 150), ing("arroz", 80)], guarnicion="arroz",
                     popularidad=3, nombre="Pollo con arroz")
POLLO_PURE = receta("pollo-pure", [ing("suprema de pollo", 150), ing("papa", 200)], guarnicion="puré",
                    popularidad=3, nombre="Pollo con puré")
HUEVO = receta("huevo-duro", [ing("huevo", 2, "un"), ing("batata", 100)], guarnicion="ninguna", nombre="Huevos")
MANI = receta("arroz-mani", [ing("arroz", 80), ing("maní", 30, alergenos=["mani"])], nombre="Arroz con maní")
# Con horno (el usuario de prueba no tiene): no entra al plan, pero suma el huevo a los ingredientes de la base.
BUDIN = receta("budin-papa", [ing("huevo", 2, "un"), ing("papa", 150)], electrodomesticos=["horno"], nombre="Budín")
RECETAS = [POLLO_ARROZ, POLLO_PURE, MANI, BUDIN]
FORMULARIO = {"presupuesto": 50000, "personas": 1, "dias": ["lunes", "martes", "miercoles", "jueves"],
              "comidas": ["cena"], "electrodomesticos": ["hornalla"], "alergias": ["mani"],
              "basicos_en_casa": [], "supermercados": ["Carrefour"], "recetas_ia": True}


def de_la_ia(nombre, ingredientes, electrodomesticos=("hornalla",), **extra):
    return dict({"nombre": nombre, "descripcion": "Casera.", "comidas": ["cena"],
                 "electrodomesticos": list(electrodomesticos), "fit": False, "tiempo_minutos": 30,
                 "dias_heladera": 2, "nivel": 2, "popularidad": 3, "guarnicion": "ninguna",
                 "ingredientes": [{"nombre": n, "cantidad": c, "opcional": False} for n, c in ingredientes],
                 "pasos": ["Pelá y cortá las papas en rodajas finas.", "Cociná todo a fuego medio 20 minutos."]},
                **extra)


TORTILLA = de_la_ia("Tortilla de papa", [("papa", 200), ("huevo", 2)])
CON_MANI = de_la_ia("Fideos con maní", [("arroz", 80), ("maní", 40)])
AL_HORNO = de_la_ia("Papas al horno con huevo", [("papa", 250), ("huevo", 1)], electrodomesticos=["horno"])
INVENTADA = de_la_ia("Pizza casera", [("harina", 120), ("papa", 100)])


class AsistenteFalso:
    def __init__(self, recetas=(), pasos=None, error=None):
        self.recetas, self.pasos, self.error = list(recetas), pasos, error
        self.pedidos, self.reescrituras = [], 0

    def proponer_recetas(self, pedido):
        self.pedidos.append(pedido)
        if self.error:
            raise ErrorIA(self.error)
        return [dict(r) for r in self.recetas]

    def reescribir_pasos(self, receta, original, nuevo):
        self.reescrituras += 1
        if self.error:
            raise ErrorIA(self.error)
        return self.pasos


def app(asistente, recetas=RECETAS):
    return App({"Carrefour": SuperFalso("Carrefour", PRODUCTOS)}, recetas, al_buscar=None,
               precargar_precios=False, registrar=False, asistente=asistente)


def menu(r):
    return {m["receta"] for m in r["menu"] if m["receta"]}


class TestConfig(unittest.TestCase):
    def config(self, contenido):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        archivo = Path(carpeta.name) / "config_local.json"
        if contenido is not None:
            archivo.write_text(contenido, encoding="utf-8")
        return archivo

    def test_sin_archivo_o_sin_clave_no_hay_ia(self):
        self.assertIsNone(cargar_config(self.config(None)))
        self.assertIsNone(cargar_config(self.config('{"gemini_api_key": "  "}')))
        # La clave de Claude no sirve si el proveedor es Gemini (el de por defecto).
        self.assertIsNone(cargar_config(self.config('{"anthropic_api_key": "clave-de-prueba"}')))

    def test_gemini_por_defecto(self):
        config = cargar_config(self.config('{"gemini_api_key": "clave-de-prueba", "modelo": ""}'))
        self.assertEqual(config, {"proveedor": "gemini", "clave": "clave-de-prueba", "modelo": "gemini-4-hydrogen"})
        self.assertIsInstance(crear_asistente(self.config('{"gemini_api_key": "clave-de-prueba"}')), AsistenteGemini)

    def test_se_puede_elegir_claude_y_el_modelo(self):
        config = cargar_config(self.config(
            '{"proveedor": "Claude", "anthropic_api_key": "clave-de-prueba", "modelo": "claude-sonnet-5-5"}'))
        self.assertEqual(config, {"proveedor": "claude", "clave": "clave-de-prueba", "modelo": "claude-sonnet-5-5"})

    def test_proveedor_desconocido_o_json_roto(self):
        for contenido in ('{"proveedor": "otro", "gemini_api_key": "x"}', "{clave", "[]"):
            with self.subTest(contenido=contenido), self.assertRaises(ErrorIA):
                cargar_config(self.config(contenido))

    def test_el_ejemplo_del_repo_no_tiene_clave(self):
        ejemplo = Path(__file__).resolve().parents[1] / "config_local.example.json"
        datos = json.loads(ejemplo.read_text(encoding="utf-8"))
        self.assertEqual(datos["proveedor"], "gemini")
        self.assertEqual(datos["gemini_api_key"], "")
        self.assertEqual(datos["anthropic_api_key"], "")
        self.assertIsNone(cargar_config(ejemplo))


class TestValidacionEnCodigo(unittest.TestCase):
    """La IA solo elige ingredientes de la base y cuánto: lo demás lo pone el código."""
    CONOCIDOS = ingredientes_conocidos(RECETAS)

    def validar(self, cruda):
        return receta_de_la_ia(cruda, self.CONOCIDOS, RECETAS)

    def test_receta_valida(self):
        r, motivo = self.validar(TORTILLA)
        self.assertIsNone(motivo)
        self.assertEqual(r["id"], "ia-tortilla-de-papa")
        self.assertTrue(r["de_la_ia"])
        self.assertEqual([(i["nombre"], i["cantidad"]) for i in r["ingredientes"]], [("papa", 200), ("huevo", 2)])

    def test_los_alergenos_salen_de_la_base(self):
        cruda = json.loads(json.dumps(CON_MANI))
        cruda["ingredientes"][1]["alergenos"] = []   # La IA dice que no tiene alérgenos: no importa.
        r, _ = self.validar(cruda)
        mani = next(i for i in r["ingredientes"] if i["nombre"] == "maní")
        self.assertEqual(mani["alergenos"], ["mani"])
        self.assertEqual(mani["busqueda"], "maní")

    def test_descarta_lo_que_no_cumple(self):
        casos = {
            "ingrediente que no está en la base": INVENTADA,
            "ya está en la base": dict(TORTILLA, nombre="Pollo con arroz"),
            "electrodoméstico desconocido": dict(TORTILLA, electrodomesticos=["parrilla"]),
            "sin pasos": dict(TORTILLA, pasos=[]),
            "popularidad 1": dict(TORTILLA, popularidad=1),
            "cantidad absurda": de_la_ia("Tortilla gigante", [("papa", 50000), ("huevo", 2)]),
            "un solo ingrediente": de_la_ia("Papa sola", [("papa", 200)]),
            "formato roto": "una tortilla",
            "sin comidas": dict(TORTILLA, comidas=["merienda"]),
            "al horno sin declararlo": dict(TORTILLA, nombre="Papas al horno"),
            "horno escondido en los pasos": dict(TORTILLA, pasos=["Cortá las papas.", "Horneá todo 40 minutos."]),
        }
        for caso, cruda in casos.items():
            with self.subTest(caso=caso):
                r, motivo = self.validar(cruda)
                self.assertIsNone(r)
                self.assertTrue(motivo)


    def test_recalentar_en_el_microondas_o_declarar_el_horno_esta_bien(self):
        pasos = ["Cociná la papa en la hornalla.", "Si sobra, calentala en el horno microondas."]
        self.assertIsNone(self.validar(dict(TORTILLA, pasos=pasos))[1])
        self.assertIsNone(self.validar(AL_HORNO)[1])


class TestRecetasDeLaIAEnElPlan(unittest.TestCase):
    def test_no_entra_si_los_pasos_nombran_algo_prohibido(self):
        for texto in ("Agregá el maní picado.", "Sumá la cebolla, bien picada.", "Decorá con cebollas."):
            with self.subTest(texto=texto):
                trampa = dict(TORTILLA, pasos=TORTILLA["pasos"] + [texto])
                r = app(AsistenteFalso([trampa])).plan({"formulario": dict(FORMULARIO, no_le_gusta=["cebolla"])})
                self.assertNotIn("Tortilla de papa", menu(r))
                self.assertTrue(any("Descartamos 1 receta" in a for a in r["avisos"]))

    def test_suma_una_receta_valida_cuando_falta_variedad(self):
        asistente = AsistenteFalso([TORTILLA])
        r = app(asistente).plan({"formulario": FORMULARIO})
        self.assertIn("Tortilla de papa", menu(r))
        self.assertTrue(any(m["de_la_ia"] for m in r["menu"]))
        self.assertTrue(any(c["de_la_ia"] for c in r["recetas"]))
        self.assertLessEqual(r["compras"]["total"], FORMULARIO["presupuesto"])
        self.assertTrue(any("por la IA: Tortilla de papa" in a for a in r["avisos"]))
        # Lo que se le pidió: qué falta y solo ingredientes que puede comer y que están en el súper.
        pedido = asistente.pedidos[0]
        self.assertIn("pollo", pedido["que_falta"][0])
        nombres = {i["nombre"] for i in pedido["ingredientes"]}
        self.assertNotIn("maní", nombres)
        self.assertIn("papa", nombres)
        self.assertTrue(all(i["precio"].startswith("$") for i in pedido["ingredientes"]))

    def test_nunca_entra_con_alergeno_ni_con_electrodomestico_que_no_tiene(self):
        for cruda in (CON_MANI, AL_HORNO, INVENTADA):
            with self.subTest(receta=cruda["nombre"]):
                r = app(AsistenteFalso([cruda])).plan({"formulario": FORMULARIO})
                self.assertNotIn(cruda["nombre"], menu(r))
                self.assertFalse(any(m["de_la_ia"] for m in r["menu"]))
                self.assertEqual(menu(r), {"Pollo con arroz", "Pollo con puré"})

    def test_lo_que_no_le_gusta_tambien_filtra(self):
        f = dict(FORMULARIO, no_le_gusta=["huevo"])
        r = app(AsistenteFalso([TORTILLA])).plan({"formulario": f})
        self.assertNotIn("Tortilla de papa", menu(r))

    def test_como_maximo_dos(self):
        otras = [de_la_ia(f"Tortilla {n}", [("papa", 200), ("huevo", 2)]) for n in ("uno", "dos", "tres")]
        r = app(AsistenteFalso(otras)).plan({"formulario": dict(FORMULARIO, dias=["lunes", "martes", "miercoles",
                                                                                "jueves", "viernes", "sabado"])})
        self.assertLessEqual(sum(1 for n in menu(r) if n.startswith("Tortilla")), 2)

    def test_no_la_llama_si_el_plan_ya_esta_bien(self):
        asistente = AsistenteFalso([TORTILLA])
        r = app(asistente, [POLLO_ARROZ, HUEVO]).plan({"formulario": FORMULARIO})
        self.assertEqual(asistente.pedidos, [])
        self.assertTrue(any("no hizo falta" in a for a in r["avisos"]))

    def test_sin_casilla_no_la_llama(self):
        asistente = AsistenteFalso([TORTILLA])
        r = app(asistente).plan({"formulario": dict(FORMULARIO, recetas_ia=False)})
        self.assertEqual(asistente.pedidos, [])
        self.assertEqual(menu(r), {"Pollo con arroz", "Pollo con puré"})

    def test_sin_clave_el_plan_es_el_mismo_y_avisa(self):
        sin = app(None).plan({"formulario": FORMULARIO})
        normal = app(None).plan({"formulario": dict(FORMULARIO, recetas_ia=False)})
        self.assertEqual(sin["menu"], normal["menu"])
        self.assertTrue(any("La IA no está activa" in a for a in sin["avisos"]))
        self.assertFalse(app(None).opciones()["ia_activa"])

    def test_si_se_llega_al_limite_gratuito_sigue_sin_ia_y_avisa(self):
        class AlLimite(AsistenteFalso):
            def proponer_recetas(self, pedido):
                self.pedidos.append(pedido)
                raise LimiteIA("se llegó al límite gratuito de Gemini.")
        asistente = AlLimite()
        a = app(asistente)
        r = a.plan({"formulario": FORMULARIO})
        self.assertEqual(menu(r), {"Pollo con arroz", "Pollo con puré"})
        self.assertTrue(any("límite gratuito" in x and "solo con las recetas de la base" in x for x in r["avisos"]))
        # No queda guardado como "ya respondió": cuando se renueva el límite, se vuelve a probar.
        a.plan({"formulario": FORMULARIO})
        self.assertEqual(len(asistente.pedidos), 2)

    def test_si_la_ia_falla_se_arma_igual(self):
        r = app(AsistenteFalso(error="no pudimos conectarnos con la IA.")).plan({"formulario": FORMULARIO})
        self.assertEqual(menu(r), {"Pollo con arroz", "Pollo con puré"})
        self.assertTrue(any("No pudimos usar la IA" in a for a in r["avisos"]))

    def test_no_la_vuelve_a_llamar_al_cambiar_o_responder(self):
        asistente = AsistenteFalso([TORTILLA])
        a = app(asistente)
        r = a.plan({"formulario": FORMULARIO})
        a.plan({"formulario": FORMULARIO})
        indice = next(m["coccion"] for m in r["menu"] if m["de_la_ia"])
        otro = a.cambiar({"formulario": FORMULARIO, "asignacion": r["asignacion"], "indice": 1 - indice})
        self.assertEqual(len(asistente.pedidos), 1)
        self.assertIn("Tortilla de papa", menu(otro))   # La de la IA sigue siendo válida al cambiar otra.


class TestReemplazoConIA(unittest.TestCase):
    F = Formulario(presupuesto=50000, dias=["lunes"], comidas=["cena"], electrodomesticos={"hornalla"})
    DECISION = {"pollo-pure": {"accion": "reemplazar", "reemplazos": {"papa": "batata"}}}
    RECETAS = [POLLO_PURE, HUEVO]

    def aplicar(self, asistente):
        recetas, _ = aplicar_decisiones(self.RECETAS, self.F, self.DECISION, asistente.reescribir_pasos)
        return next(r for r in recetas if r["id"] == "pollo-pure")

    def test_la_ia_reescribe_los_pasos(self):
        pasos = ["Pelá la batata y cortala en cubos.", "Herví la batata 15 minutos y hacé el puré."]
        r = self.aplicar(AsistenteFalso(pasos=pasos))
        self.assertEqual(r["pasos"], pasos)
        self.assertTrue(r["pasos_de_la_ia"])
        self.assertIn("batata", {i["nombre"] for i in r["ingredientes"]})
        self.assertNotIn("papa", {i["nombre"] for i in r["ingredientes"]})

    def test_si_se_llega_al_limite_avisa_en_la_receta(self):
        r = self.aplicar(AsistenteFalso(error="se llegó al límite gratuito de Gemini."))
        self.assertTrue(r["pasos"][0].startswith("En esta receta reemplazamos papa por batata"))
        self.assertIn("límite gratuito", r["aviso_reemplazo"])

    def test_los_pasos_nuevos_no_pueden_sumar_ingredientes_ni_electrodomesticos(self):
        for paso in ("Horneá la batata 40 minutos.", "Mezclá la batata con el huevo."):
            with self.subTest(paso=paso):
                self.assertNotIn("pasos_de_la_ia", self.aplicar(AsistenteFalso(pasos=[paso])))

    def test_si_la_ia_falla_o_no_nombra_el_reemplazo_queda_como_antes(self):
        for asistente in (AsistenteFalso(error="la IA está ocupada."), AsistenteFalso(pasos=["Cociná la papa."]),
                          AsistenteFalso(pasos=None)):
            with self.subTest():
                r = self.aplicar(asistente)
                self.assertTrue(r["pasos"][0].startswith("En esta receta reemplazamos papa por batata"))
                self.assertNotIn("pasos_de_la_ia", r)


class ClienteFalso:
    """Imita el cliente del paquete anthropic: guarda qué se pidió y devuelve una respuesta armada."""

    def __init__(self, texto='{"recetas": []}', stop_reason="end_turn"):
        self.llamadas = []
        respuesta = SimpleNamespace(stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=texto)])

        def crear(**argumentos):
            self.llamadas.append(argumentos)
            return respuesta
        self.messages = SimpleNamespace(create=crear)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=crear))


class RespuestaFalsa(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class AbrirFalso:
    """Imita urllib.request.urlopen: guarda el pedido y devuelve una respuesta o un error HTTP."""

    def __init__(self, cuerpo=None, codigo=200, error=None):
        self.cuerpo, self.codigo, self.error, self.pedidos = cuerpo, codigo, error, []

    def __call__(self, pedido, timeout=None):
        self.pedidos.append(pedido)
        if self.error:
            raise self.error
        datos = json.dumps(self.cuerpo).encode()
        if self.codigo != 200:
            raise urllib.error.HTTPError(pedido.full_url, self.codigo, "error", {}, io.BytesIO(datos))
        return RespuestaFalsa(datos)


def respuesta_gemini(texto, motivo="STOP", **extra):
    return dict({"candidates": [{"content": {"parts": [{"text": texto}], "role": "model"}, "finishReason": motivo}]},
                **extra)


class TestAsistenteGemini(unittest.TestCase):
    PEDIDO = {"ingredientes": [{"nombre": "papa"}], "electrodomesticos": ["hornalla"], "comidas": ["cena"]}

    def gemini(self, abrir):
        self.esperas = []
        return AsistenteGemini("clave-de-prueba", "gemini-4-hydrogen", abrir=abrir, esperar=self.esperas.append)

    def con_turnos(self, *turnos, modelo=None):
        """Cada turno contesta un pedido. Devuelve (lo que respondió o el error, modelos pedidos)."""
        turnos, modelos = list(turnos), []

        def abrir(pedido, timeout=None):
            modelos.append(pedido.full_url.split("/models/")[1].split(":")[0])
            turno = turnos.pop(0)
            if isinstance(turno, Exception):
                raise turno
            return turno(pedido, timeout=timeout)
        asistente = self.gemini(abrir)
        asistente.modelo = modelo or asistente.modelo
        try:
            return asistente.proponer_recetas(self.PEDIDO), modelos
        except ErrorIA as error:
            return error, modelos

    PRINCIPAL, RESPALDO = "gemini-4-hydrogen", "gemini-3.5-flash-lite"

    def test_si_esta_saturado_reintenta_y_pasa_al_respaldo(self):
        falla = AbrirFalso({"error": {"code": 503, "status": "UNAVAILABLE"}}, 503)
        anda = AbrirFalso(respuesta_gemini('{"recetas": [{"nombre": "Tortilla"}]}'))
        bien = [{"nombre": "Tortilla"}]
        self.assertEqual(self.con_turnos(falla, anda), (bien, [self.PRINCIPAL] * 2))
        self.assertEqual(self.esperas, [2])
        self.assertEqual(self.con_turnos(falla, falla, anda), (bien, [self.PRINCIPAL] * 2 + [self.RESPALDO]))
        self.assertEqual(self.esperas, [2])
        # Si no contesta a tiempo, pasa directo al respaldo.
        self.assertEqual(self.con_turnos(TimeoutError(), anda), (bien, [self.PRINCIPAL, self.RESPALDO]))

    def test_si_despues_de_saturado_llega_el_limite_usa_el_respaldo(self):
        falla = AbrirFalso({"error": {"code": 503}}, 503)
        limite = AbrirFalso({"error": {"code": 429, "status": "RESOURCE_EXHAUSTED"}}, 429)
        anda = AbrirFalso(respuesta_gemini('{"recetas": []}'))
        self.assertEqual(self.con_turnos(falla, limite, anda), ([], [self.PRINCIPAL] * 2 + [self.RESPALDO]))

    def test_si_el_respaldo_tambien_falla_avisa(self):
        falla = AbrirFalso({"error": {"code": 503}}, 503)
        error, modelos = self.con_turnos(falla, falla, falla, falla)
        self.assertIn("saturado", str(error))
        self.assertEqual((modelos, self.esperas), ([self.PRINCIPAL] * 2 + [self.RESPALDO] * 2, [2, 5]))
        error, modelos = self.con_turnos(falla, falla, modelo=self.RESPALDO)
        self.assertEqual((str(error)[:6], modelos), ("Gemini", [self.RESPALDO] * 2))

    def test_el_limite_y_la_falta_de_internet_no_se_reintentan(self):
        limite = AbrirFalso({"error": {"code": 429, "status": "RESOURCE_EXHAUSTED"}}, 429)
        error, modelos = self.con_turnos(limite, limite)
        self.assertIsInstance(error, LimiteIA)
        self.assertEqual((modelos, self.esperas), ([self.PRINCIPAL, self.RESPALDO], []))   # Uno por modelo.
        anda = AbrirFalso(respuesta_gemini('{"recetas": []}'))
        self.assertEqual(self.con_turnos(limite, anda), ([], [self.PRINCIPAL, self.RESPALDO]))
        error, modelos = self.con_turnos(urllib.error.URLError("sin red"))
        self.assertIn("internet", str(error))
        self.assertEqual(len(modelos), 1)

    def test_pide_json_con_esquema_y_lee_la_respuesta(self):
        abrir = AbrirFalso(respuesta_gemini('{"recetas": [{"nombre": "Tortilla"}]}'))
        self.assertEqual(self.gemini(abrir).proponer_recetas(self.PEDIDO), [{"nombre": "Tortilla"}])
        pedido = abrir.pedidos[0]
        self.assertEqual(pedido.full_url, "https://generativelanguage.googleapis.com/v1beta/models/"
                                          "gemini-4-hydrogen:generateContent")
        self.assertEqual(pedido.get_header("X-goog-api-key"), "clave-de-prueba")
        self.assertNotIn("clave-de-prueba", pedido.full_url)   # La clave va en el encabezado, nunca en la dirección.
        cuerpo = json.loads(pedido.data)
        config = cuerpo["generationConfig"]
        self.assertEqual(config["responseMimeType"], "application/json")
        receta = config["responseJsonSchema"]["properties"]["recetas"]["items"]
        self.assertEqual(receta["properties"]["ingredientes"]["items"]["properties"]["nombre"]["enum"], ["papa"])
        self.assertIn("cocinero argentino", cuerpo["systemInstruction"]["parts"][0]["text"])

    def test_ignora_las_partes_de_pensamiento(self):
        cuerpo = {"candidates": [{"content": {"parts": [{"text": "pensando...", "thought": True},
                                                        {"text": '{"pasos": ["Cociná la batata."]}'}]},
                                  "finishReason": "STOP"}]}
        pasos = self.gemini(AbrirFalso(cuerpo)).reescribir_pasos(
            {"nombre": "Puré", "ingredientes": [{"nombre": "papa"}], "pasos": ["Cociná la papa."]}, "papa", "batata")
        self.assertEqual(pasos, ["Cociná la batata."])

    def test_limite_gratuito(self):
        cuerpo = {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}}
        with self.assertRaises(LimiteIA) as error:
            self.gemini(AbrirFalso(cuerpo, 429)).proponer_recetas(self.PEDIDO)
        self.assertIn("límite gratuito", str(error.exception))

    def test_errores_con_mensaje_claro_y_sin_la_clave(self):
        casos = {
            "clave inválida": (AbrirFalso({"error": {"code": 400, "status": "INVALID_ARGUMENT", "details": [
                {"reason": "API_KEY_INVALID"}]}}, 400), "no es válida"),
            "sin permiso": (AbrirFalso({"error": {"code": 403, "status": "PERMISSION_DENIED"}}, 403), "no es válida"),
            "modelo": (AbrirFalso({"error": {"code": 404, "status": "NOT_FOUND"}}, 404), "no tiene el modelo"),
            "caído": (AbrirFalso({"error": {"code": 503}}, 503), "Probá de nuevo"),
            "sin internet": (AbrirFalso(error=urllib.error.URLError("sin red")), "conectarnos"),
            "bloqueado": (AbrirFalso({"promptFeedback": {"blockReason": "SAFETY"}}), "no quiso"),
            "cortado": (AbrirFalso(respuesta_gemini('{"rec', "MAX_TOKENS")), "cortada"),
            "seguridad": (AbrirFalso(respuesta_gemini("", "SAFETY")), "no quiso"),
            "no es json": (AbrirFalso(respuesta_gemini("hola")), "no entendemos"),
        }
        for caso, (abrir, texto) in casos.items():
            with self.subTest(caso=caso), self.assertRaises(ErrorIA) as error:
                self.gemini(abrir).proponer_recetas(self.PEDIDO)
            self.assertIn(texto, str(error.exception))
            self.assertNotIn("clave-de-prueba", str(error.exception))
            self.assertNotIsInstance(error.exception, LimiteIA)


try:
    import anthropic  # noqa: F401
    HAY_ANTHROPIC = True
except ImportError:
    HAY_ANTHROPIC = False


@unittest.skipUnless(HAY_ANTHROPIC, "el paquete anthropic no está instalado (solo hace falta para usar Claude)")
class TestAsistenteClaude(unittest.TestCase):
    PEDIDO = {"ingredientes": [{"nombre": "papa"}], "electrodomesticos": ["hornalla"], "comidas": ["cena"]}

    def test_pide_json_con_formato_fijo_y_respaldo(self):
        cliente = ClienteFalso('{"recetas": [{"nombre": "Tortilla"}]}')
        recetas = AsistenteClaude("clave-de-prueba", "claude-opus-5-5", cliente).proponer_recetas(self.PEDIDO)
        self.assertEqual(recetas, [{"nombre": "Tortilla"}])
        llamada = cliente.llamadas[0]
        self.assertEqual(llamada["model"], "claude-opus-5-5")
        self.assertEqual(llamada["fallbacks"], "default")
        self.assertEqual(llamada["output_config"]["format"]["type"], "json_schema")
        ingrediente = llamada["output_config"]["format"]["schema"]["properties"]["recetas"]["items"]
        self.assertEqual(ingrediente["properties"]["ingredientes"]["items"]["properties"]["nombre"]["enum"], ["papa"])
        self.assertNotIn("thinking", llamada)

    def test_modelo_sin_respaldo(self):
        cliente = ClienteFalso()
        AsistenteClaude("clave-de-prueba", "claude-haiku-5-5", cliente).proponer_recetas(self.PEDIDO)
        self.assertNotIn("fallbacks", cliente.llamadas[0])

    def test_si_se_niega_o_responde_mal_avisa(self):
        for cliente in (ClienteFalso(stop_reason="refusal"), ClienteFalso(stop_reason="max_tokens"),
                        ClienteFalso("no es json")):
            with self.subTest(), self.assertRaises(ErrorIA):
                AsistenteClaude("clave-de-prueba", "claude-opus-5-5", cliente).proponer_recetas(self.PEDIDO)


if __name__ == "__main__":
    unittest.main()
