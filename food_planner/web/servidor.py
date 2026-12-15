"""Servidor web de la versión 1: sirve la página y la API. Solo biblioteca estándar.

GET  /              la página
GET  /api/opciones  lo que necesita el formulario (básicos, súper, electrodomésticos, alergias)
POST /api/plan      {"formulario": {...}, "decisiones": {...}} -> el plan en JSON
"""
import json
import mimetypes
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ..decisiones import aplicar_decisiones
from ..formulario import Formulario, SUPERMERCADOS_V1
from ..plan import Catalogo, armar_plan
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
                 registrar=True):
        self.supermercados = supermercados if supermercados is not None else supermercados_reales()
        self.recetas = recetas if recetas is not None else cargar_recetas()
        self.al_buscar = al_buscar
        self.precargar_precios = precargar_precios
        self.registrar = registrar   # Mostrar cada pedido en la consola.

    def opciones(self):
        basicos = sorted({i["nombre"] for r in self.recetas for i in r["ingredientes"] if i.get("basico")})
        return {"supermercados": SUPERMERCADOS_V1, "proximamente": PROXIMAMENTE,
                "electrodomesticos": ELECTRODOMESTICOS,
                "alergias": [{"id": a, "nombre": n} for a, n in ALERGIAS], "basicos": basicos,
                "recetas": sorted(r["nombre"] for r in self.recetas)}

    def plan(self, datos):
        formulario = Formulario(**_campos_formulario(datos.get("formulario") or {}))
        recetas, formulario = aplicar_decisiones(self.recetas, formulario, datos.get("decisiones") or {})
        supers = [self.supermercados[s] for s in formulario.supermercados]
        if self.precargar_precios:
            terminos = {t for r in recetas for i in r["ingredientes"] for t in terminos_de_busqueda(i, formulario.alergias)}
            precargar(supers, sorted(terminos))
        resultado = armar_plan(recetas, formulario, Catalogo(supers, al_buscar=self.al_buscar))
        return resultado_a_json(resultado, formulario, recetas)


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
                supermercados=supers, favoritos=lista("favoritos"))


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
            if self.path != "/api/plan":
                return self._responder(404, {"error": "No existe esa dirección."})
            largo = int(self.headers.get("Content-Length") or 0)
            if largo > TAMANIO_MAXIMO:
                return self._responder(413, {"error": "El pedido es demasiado grande."})
            try:
                datos = json.loads(self.rfile.read(largo) or b"{}")
                if not isinstance(datos, dict):
                    raise ValueError("Pedido inválido.")
                return self._responder(200, app.plan(datos))
            except json.JSONDecodeError:
                return self._responder(400, {"error": "Pedido inválido."})
            except ValueError as error:
                return self._responder(400, {"error": str(error)})
            except Exception:
                traceback.print_exc()
                return self._responder(500, {"error": "Algo salió mal armando el plan. Probá de nuevo."})

    return Manejador


def crear_servidor(app, host="127.0.0.1", puerto=8000):
    return ThreadingHTTPServer((host, puerto), crear_manejador(app))
