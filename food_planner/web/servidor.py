"""Servidor web de la versión 1: sirve la página y la API. Solo biblioteca estándar.

GET  /              la página
GET  /api/opciones  lo que necesita el formulario (básicos, súper, electrodomésticos, alergias)
POST /api/plan      {"formulario": {...}, "decisiones": {...}} -> el plan en JSON
POST /api/cambiar   botón "cambiar" de una comida del menú

Con clave en config_local.json se usa la IA (versión 2, parte 1; Gemini por defecto): recetas nuevas si el
usuario tilda la casilla, y pasos reescritos cuando se reemplaza un ingrediente.
"""
import dataclasses
import threading
import json
import mimetypes
import os
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ..con_ia import aviso_de_las_que_entraron, sumar_recetas_ia
from ..decisiones import aplicar_decisiones
from ..ia import ErrorIA, crear_asistente
from ..formulario import COMIDAS, DIAS_SEMANA, Formulario, SUPERMERCADOS_V1
from ..plan import Catalogo, Comida, SinOtraReceta, armar_plan, cambiar_receta
from ..precios.cache import SuperConCache, precargar
from ..precios.guardado import guardar_consulta
from ..precios.vtex import carrefour, dia
from ..recetas import cargar_recetas, terminos_de_busqueda
from .serializar import resultado_a_json

ESTATICOS = Path(__file__).resolve().parent / "estaticos"
TAMANIO_MAXIMO = 64 * 1024

ELECTRODOMESTICOS = ["hornalla", "horno", "microondas", "freidora de aire", "pava eléctrica", "licuadora",
                     "procesadora", "olla a presión"]
ALERGIAS = [("gluten", "Gluten"), ("lacteos", "Lácteos"), ("huevo", "Huevo"), ("mani", "Maní"),
            ("frutos_secos", "Frutos secos"), ("mariscos", "Mariscos"), ("pescado", "Pescado"), ("soja", "Soja")]
PROXIMAMENTE = ["Coto", "Jumbo", "Disco", "Vea"]


def supermercados_reales():
    return {"Carrefour": SuperConCache(carrefour()), "Día": SuperConCache(dia())}


class App:
    """Todo lo que el servidor necesita. En los tests se le pasan súper de mentira."""

    def __init__(self, supermercados=None, recetas=None, al_buscar=guardar_consulta, precargar_precios=True,
                 registrar=True, asistente=None):
        self.supermercados = supermercados if supermercados is not None else supermercados_reales()
        self.recetas = recetas if recetas is not None else cargar_recetas()
        self.al_buscar = al_buscar
        self.precargar_precios = precargar_precios
        self.registrar = registrar   # Mostrar cada pedido en la consola.
        # La IA: "config" la arma desde config_local.json (None si no hay clave). En los tests va una de mentira.
        self.error_ia = None
        if asistente == "config":
            try:
                asistente = crear_asistente()
            except ErrorIA as error:
                asistente = None
                self.error_ia = f"No pudimos activar la IA: {error}"
        self.asistente = asistente
        # Lo que ya respondió la IA, para no volver a pedirlo al responder una pregunta o tocar "cambiar".
        self._recetas_ia, self._pasos_ia, self._lock = {}, {}, threading.Lock()

    def opciones(self):
        basicos = sorted({i["nombre"] for r in self.recetas for i in r["ingredientes"] if i.get("basico")})
        return {"supermercados": SUPERMERCADOS_V1, "proximamente": PROXIMAMENTE,
                "electrodomesticos": ELECTRODOMESTICOS,
                "alergias": [{"id": a, "nombre": n} for a, n in ALERGIAS], "basicos": basicos,
                "recetas": sorted(r["nombre"] for r in self.recetas),
                "ia_activa": self.asistente is not None,
                "ia_aviso": self.error_ia or (None if self.asistente else
                                              "Para usarla, poné tu clave gratuita de Gemini en config_local.json "
                                              "(copiá config_local.example.json).")}

    def _clave_ia(self, formulario):
        return json.dumps(dataclasses.asdict(formulario), sort_keys=True, default=sorted, ensure_ascii=False)

    def _reescribir(self, receta, original, nuevo):
        """Pasos de un reemplazo reescritos por la IA, guardados para no pedirlos dos veces."""
        clave = (receta["id"], original, nuevo, tuple(receta["pasos"]))
        with self._lock:
            if clave in self._pasos_ia:
                return self._pasos_ia[clave]
        pasos = self.asistente.reescribir_pasos(receta, original, nuevo)
        with self._lock:
            self._pasos_ia[clave] = pasos
        return pasos

    def _preparar(self, datos):
        formulario = Formulario(**_campos_formulario(datos.get("formulario") or {}))
        with self._lock:
            ya_propuestas = self._recetas_ia.get(self._clave_ia(formulario), []) if formulario.recetas_ia else []
        recetas, formulario = aplicar_decisiones(self.recetas + ya_propuestas, formulario,
                                                 datos.get("decisiones") or {},
                                                 self._reescribir if self.asistente else None)
        supers = [self.supermercados[s] for s in formulario.supermercados]
        if self.precargar_precios:
            terminos = {t for r in recetas for i in r["ingredientes"] for t in terminos_de_busqueda(i, formulario.alergias)}
            precargar(supers, sorted(terminos))
        return formulario, recetas, Catalogo(supers, al_buscar=self.al_buscar)

    def plan(self, datos):
        formulario, recetas, catalogo = self._preparar(datos)
        resultado = armar_plan(recetas, formulario, catalogo)
        if formulario.recetas_ia:
            resultado, recetas = self._con_ia(formulario, recetas, catalogo, resultado)
        return resultado_a_json(resultado, formulario, recetas)

    def _con_ia(self, formulario, recetas, catalogo, resultado):
        """Si el usuario tildó la casilla: pide recetas a la IA (una sola vez por formulario) y rearma el plan."""
        if self.asistente is None:
            resultado.avisos.append("La IA no está activa, así que el plan se armó solo con las recetas de la base. "
                                    + (self.error_ia or "Para usarla, poné tu clave gratuita de Gemini en "
                                                        "config_local.json."))
            return resultado, recetas
        clave = self._clave_ia(formulario)
        with self._lock:
            ya_estaban = clave in self._recetas_ia
            nuevas = self._recetas_ia.get(clave, [])
        avisos = []
        if not ya_estaban:
            try:
                nuevas, avisos = sumar_recetas_ia(self.asistente, recetas, formulario, catalogo, resultado)
            except ErrorIA as error:
                resultado.avisos.append(f"No pudimos usar la IA: {error} El plan se armó solo con las recetas de la base.")
                return resultado, recetas
            with self._lock:
                self._recetas_ia[clave] = nuevas
            if nuevas:
                recetas = recetas + nuevas
                resultado = armar_plan(recetas, formulario, catalogo)
        resultado.avisos.extend(avisos + aviso_de_las_que_entraron(nuevas, resultado))
        return resultado, recetas

    def cambiar(self, datos):
        """Botón "cambiar": {"formulario", "decisiones", "asignacion", "indice", "descartar"} -> el plan nuevo."""
        formulario, recetas, catalogo = self._preparar(datos)
        asignacion = _asignacion(datos.get("asignacion"))
        indice, descartar = datos.get("indice"), datos.get("descartar") or []
        if not isinstance(indice, int) or isinstance(indice, bool):
            raise ValueError("Falta qué comida cambiar.")
        if not isinstance(descartar, list) or not all(isinstance(x, str) for x in descartar):
            raise ValueError("Pedido inválido.")
        resultado = cambiar_receta(recetas, formulario, catalogo, asignacion, indice, descartar)
        return resultado_a_json(resultado, formulario, recetas)


def _asignacion(datos):
    """[{"receta_id": ..., "comidas": [{"dia": ..., "comida": ...}]}] -> [(id, [Comida])]."""
    if not isinstance(datos, list) or not datos:
        raise ValueError("Falta el plan actual. Volvé a armarlo.")
    asignacion = []
    for coccion in datos:
        try:
            comidas = [Comida(c["dia"], c["comida"]) for c in coccion["comidas"]]
            receta_id = coccion["receta_id"]
        except (KeyError, TypeError):
            raise ValueError("El plan actual está incompleto. Volvé a armarlo.") from None
        if not isinstance(receta_id, str) or not 1 <= len(comidas) <= 2 or any(
                c.dia not in DIAS_SEMANA or c.comida not in COMIDAS for c in comidas):
            raise ValueError("El plan actual está incompleto. Volvé a armarlo.")
        asignacion.append((receta_id, comidas))
    return asignacion


def _campos_formulario(d):
    """Valida tipos básicos de lo que manda la página y arma los argumentos de Formulario."""
    def lista(clave):
        valor = d.get(clave) or []
        if not isinstance(valor, list) or not all(isinstance(x, str) for x in valor):
            raise ValueError(f"Dato inválido en \"{clave}\".")
        return [x.strip() for x in valor if x.strip()]
    try:
        presupuesto = float(d.get("presupuesto"))
        personas = int(d.get("personas") or 1)
    except (TypeError, ValueError):
        raise ValueError("Poné el presupuesto y la cantidad de personas con números.")
    supers = lista("supermercados")
    return dict(presupuesto=presupuesto, dias=lista("dias"), comidas=lista("comidas"), personas=personas,
                electrodomesticos=set(lista("electrodomesticos")), fit=bool(d.get("fit")),
                alergias=set(lista("alergias")), otras_alergias=lista("otras_alergias"),
                no_le_gusta=lista("no_le_gusta"), basicos_en_casa=set(lista("basicos_en_casa")),
                supermercados=supers, favoritos=lista("favoritos"), recetas_ia=bool(d.get("recetas_ia")))


def crear_manejador(app):
    class Manejador(BaseHTTPRequestHandler):
        server_version = "FoodPlanner/1"

        def log_message(self, formato, *args):
            if app.registrar:
                super().log_message(formato, *args)

        def _responder(self, codigo, cuerpo, tipo="application/json; charset=utf-8"):
            datos = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo, ensure_ascii=False).encode("utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(datos)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(datos)

        def do_GET(self):
            ruta = self.path.split("?", 1)[0]
            if ruta == "/api/opciones":
                return self._responder(200, app.opciones())
            nombre = "index.html" if ruta == "/" else ruta.lstrip("/")
            archivo = (ESTATICOS / nombre).resolve()
            if ESTATICOS not in archivo.parents or not archivo.is_file():
                return self._responder(404, {"error": "No existe esa página."})
            tipo = mimetypes.guess_type(archivo.name)[0] or "application/octet-stream"
            if tipo.startswith("text/") or tipo == "application/javascript":
                tipo += "; charset=utf-8"
            self._responder(200, archivo.read_bytes(), tipo)

        def do_POST(self):
            accion = {"/api/plan": app.plan, "/api/cambiar": app.cambiar}.get(self.path)
            if accion is None:
                return self._responder(404, {"error": "No existe esa dirección."})
            largo = int(self.headers.get("Content-Length") or 0)
            if largo > TAMANIO_MAXIMO:
                return self._responder(413, {"error": "El pedido es demasiado grande."})
            try:
                datos = json.loads(self.rfile.read(largo) or b"{}")
                if not isinstance(datos, dict):
                    raise ValueError("Pedido inválido.")
                return self._responder(200, accion(datos))
            except SinOtraReceta as error:
                return self._responder(409, {"error": str(error)})
            except json.JSONDecodeError:
                return self._responder(400, {"error": "Pedido inválido."})
            except ValueError as error:
                return self._responder(400, {"error": str(error)})
            except Exception:
                traceback.print_exc()
                return self._responder(500, {"error": "Algo salió mal armando el plan. Probá de nuevo."})

    return Manejador


class _Servidor(ThreadingHTTPServer):
    # En Windows, reusar la dirección deja abrir dos copias en el mismo puerto, y contesta la más vieja.
    allow_reuse_address = os.name != "nt"
    allow_reuse_port = False


def crear_servidor(app, host="127.0.0.1", puerto=8000):
    return _Servidor((host, puerto), crear_manejador(app))
