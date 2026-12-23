"""IA para proponer recetas y reescribir reemplazos (ver SPEC.md, "Versión 2", parte 1).

El proveedor se elige en config_local.json (que nunca se sube; ver config_local.example.json):
- "gemini" (por defecto): Gemini, con el nivel gratuito de Google AI Studio. Se llama con la biblioteca
  estándar, sin dependencias.
- "claude": la API de Claude. Necesita el paquete `anthropic` (pip install anthropic).

La IA nunca decide sola lo que importa:
- Las recetas que propone se validan acá, en código: solo pueden usar ingredientes de la base (que ya tienen
  sus alérgenos marcados a lo seguro y su término de búsqueda), y después pasan por los mismos filtros y el
  mismo puntaje que las de la base (alergias, electrodomésticos, lo que no le gusta, fit y presupuesto).
- Los precios salen del súper, nunca de la IA.
- Si no hay clave, se llega al límite gratuito o la IA falla, la app sigue andando sin IA y avisa.
"""
import copy
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .filtros import electrodomesticos_sin_declarar, menciona, menciona_en_texto, texto_de
from .formulario import COMIDAS, normalizar
from .recetas import GUARNICIONES

ARCHIVO_CONFIG = Path(__file__).resolve().parents[1] / "config_local.json"
PROVEEDOR_POR_DEFECTO = "gemini"
MODELOS_POR_DEFECTO = {"gemini": "gemini-4-hydrogen", "claude": "claude-opus-5-5"}
CLAVES = {"gemini": "gemini_api_key", "claude": "anthropic_api_key"}
NOMBRES = {"gemini": "Gemini", "claude": "Claude"}
RESPALDO_GEMINI = "gemini-3.5-flash-lite"   # Más liviano: se usa si el modelo elegido está saturado.
MAXIMO_RECETAS_IA = 2
ELECTRODOMESTICOS = ["hornalla", "horno", "microondas", "freidora de aire", "pava eléctrica", "licuadora",
                     "procesadora", "olla a presión"]


class ErrorIA(Exception):
    """La IA no se pudo usar. El mensaje es para el usuario y nunca incluye la clave."""


class LimiteIA(ErrorIA):
    """Se llegó al límite de pedidos (por ejemplo, el del nivel gratuito de Gemini)."""


def cargar_config(archivo=ARCHIVO_CONFIG):
    """{"proveedor", "clave", "modelo"} o None si no hay clave para el proveedor elegido."""
    archivo = Path(archivo)
    if not archivo.exists():
        return None
    try:
        datos = json.loads(archivo.read_text(encoding="utf-8"))
    except ValueError:
        raise ErrorIA("config_local.json no es un JSON válido: compará con config_local.example.json.") from None
    if not isinstance(datos, dict):
        raise ErrorIA("config_local.json no tiene el formato de config_local.example.json.")
    proveedor = str(datos.get("proveedor") or PROVEEDOR_POR_DEFECTO).strip().lower()
    if proveedor not in CLAVES:
        raise ErrorIA(f"el proveedor \"{proveedor}\" no existe en config_local.json: usá "
                      f"{' o '.join(sorted(CLAVES))}.")
    clave = str(datos.get(CLAVES[proveedor]) or "").strip()
    if not clave:
        return None
    modelo = str(datos.get("modelo") or MODELOS_POR_DEFECTO[proveedor]).strip()
    return {"proveedor": proveedor, "clave": clave, "modelo": modelo}


# ---------------------------------------------------------------- pedidos

SISTEMA_RECETAS = """Sos un cocinero argentino que escribe recetas caseras para alguien que vive solo y nunca cocinó.
Proponés comidas comunes en una casa argentina (nada raro ni gourmet), baratas y fáciles.
Reglas:
- Usá solo los ingredientes de la lista que te pasan, con esos nombres exactos. La sal y el aceite también están ahí si se pueden usar.
- Usá solo los electrodomésticos que te pasan, y poné en la receta todos los que usa. Si no hay horno, nada "al horno".
- Las cantidades son por porción, en la unidad de cada ingrediente (g, ml o un), realistas para una persona.
- Los pasos están en español rioplatense, son concretos (tiempos, fuego, cómo darse cuenta de que está listo) y se entienden sin saber cocinar.
- No repitas recetas que ya están en la base."""

SISTEMA_REEMPLAZO = """Sos un cocinero argentino que ajusta recetas caseras para alguien que nunca cocinó.
Te pasan una receta y un ingrediente que se reemplaza por otro. Reescribí los pasos para usar el ingrediente nuevo:
cambiá lo que haga falta (cortes, tiempos de cocción, en qué momento se agrega), en español rioplatense, concreto y claro.
No agregues ingredientes que no estén en la lista. Nombrá el ingrediente nuevo con su nombre exacto."""

ESQUEMA_PASOS = {"type": "object", "additionalProperties": False, "required": ["pasos"],
                 "properties": {"pasos": {"type": "array", "items": {"type": "string"}}}}


class Asistente:
    """Lo común a todos los proveedores. Cada uno implementa `_json(sistema, pedido, esquema) -> dict`."""
    proveedor = None
    modelo = None

    @property
    def nombre(self):
        return f"{NOMBRES[self.proveedor]} ({self.modelo})"

    def _json(self, sistema, pedido, esquema):
        raise NotImplementedError

    def proponer_recetas(self, pedido):
        """`pedido` lo arma `con_ia.armar_pedido`. Devuelve una lista de recetas crudas (sin validar)."""
        esquema = esquema_de_recetas(pedido["ingredientes"], pedido["electrodomesticos"], pedido["comidas"])
        datos = self._json(SISTEMA_RECETAS, json.dumps(pedido, ensure_ascii=False, indent=1), esquema)
        recetas = datos.get("recetas") if isinstance(datos, dict) else None
        return recetas if isinstance(recetas, list) else []

    def reescribir_pasos(self, receta, original, nuevo):
        """Los pasos de `receta` usando `nuevo` en vez de `original`. Devuelve una lista de textos (sin validar)."""
        pedido = {"receta": receta["nombre"], "ingredientes": [i["nombre"] for i in receta["ingredientes"]],
                  "pasos": receta["pasos"], "se_reemplaza": original, "por": nuevo}
        datos = self._json(SISTEMA_REEMPLAZO, json.dumps(pedido, ensure_ascii=False, indent=1), ESQUEMA_PASOS)
        return datos.get("pasos") if isinstance(datos, dict) else None


def _leer_json(texto, nombre):
    try:
        return json.loads(texto)
    except (TypeError, ValueError):
        raise ErrorIA(f"{nombre} respondió algo que no entendemos.") from None


class AsistenteGemini(Asistente):
    """Gemini con el endpoint generateContent y salida JSON con esquema fijo. Solo biblioteca estándar."""
    proveedor = "gemini"
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"

    # En el nivel gratuito es común que el modelo esté saturado: se reintenta y después se pasa al de respaldo.
    SATURADO = {500, 502, 503, 504}

    def __init__(self, clave, modelo=MODELOS_POR_DEFECTO["gemini"], abrir=urllib.request.urlopen, segundos=60,
                 esperar=time.sleep):
        self._clave, self.modelo, self._abrir, self._segundos = clave, modelo, abrir, segundos
        self._esperar = esperar

    def _json(self, sistema, pedido, esquema):
        cuerpo = {
            "systemInstruction": {"parts": [{"text": sistema}]},
            "contents": [{"role": "user", "parts": [{"text": pedido}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": esquema,
                                 "maxOutputTokens": 16000},
        }
        datos_http = json.dumps(cuerpo).encode("utf-8")
        # (modelo, segundos de espera antes de cada intento)
        turnos = [(self.modelo, (0, 2))]
        if self.modelo != RESPALDO_GEMINI:
            turnos.append((RESPALDO_GEMINI, (0, 5)))
        falla, saturado = None, False
        for modelo, esperas in turnos:
            for espera in esperas:
                if espera:
                    self._esperar(espera)
                try:
                    return _texto_gemini(self._pedir(modelo, datos_http))
                except urllib.error.HTTPError as error:
                    falla = _error_gemini(error, modelo)
                    if error.code == 429 and saturado and modelo != RESPALDO_GEMINI:
                        break   # El límite es de cada modelo: el de respaldo puede andar.
                    if error.code not in self.SATURADO:
                        raise falla from None
                    saturado = True
                except TimeoutError:
                    falla = ErrorIA("Gemini tardó demasiado en contestar. Probá de nuevo en unos minutos.")
                    break   # Insistir con el mismo modelo sería esperar otro tanto.
                except OSError:   # Incluye URLError.
                    raise ErrorIA("no pudimos conectarnos con Gemini. ¿Hay internet?") from None
        raise falla

    def _pedir(self, modelo, datos_http):
        pedido_http = urllib.request.Request(
            self.URL.format(modelo=urllib.parse.quote(modelo, safe="")), data=datos_http, method="POST",
            headers={"Content-Type": "application/json", "x-goog-api-key": self._clave})
        with self._abrir(pedido_http, timeout=self._segundos) as respuesta:
            return _leer_json(respuesta.read().decode("utf-8"), "Gemini")


def _error_gemini(error, modelo):
    """Traduce un error HTTP de Gemini a un mensaje para el usuario (sin la clave)."""
    try:
        detalle = json.loads(error.read().decode("utf-8")).get("error", {})
    except (ValueError, AttributeError, OSError):
        detalle = {}
    finally:
        error.close()
    estado = str(detalle.get("status") or "")
    texto = json.dumps(detalle)
    if error.code == 429 or estado == "RESOURCE_EXHAUSTED":
        return LimiteIA("se llegó al límite gratuito de Gemini. El límite por día se renueva a la medianoche de "
                        "California (a la madrugada en Argentina); el límite por minuto, en un rato.")
    if "API_KEY_INVALID" in texto or error.code in (401, 403) or estado in ("UNAUTHENTICATED", "PERMISSION_DENIED"):
        return ErrorIA("la clave de Gemini no es válida o no tiene permiso (revisá gemini_api_key en "
                       "config_local.json).")
    if error.code == 404 or estado == "NOT_FOUND":
        return ErrorIA(f"Gemini no tiene el modelo \"{modelo}\" o no está en el nivel gratuito (revisá \"modelo\" "
                       f"en config_local.json).")
    if error.code == 503:
        return ErrorIA("Gemini está saturado en este momento. Probá de nuevo en unos minutos.")
    if error.code >= 500:
        return ErrorIA(f"Gemini tuvo un error ({error.code}). Probá de nuevo en un rato.")
    return ErrorIA(f"Gemini respondió con un error ({error.code}).")


def _texto_gemini(datos):
    if not isinstance(datos, dict):
        raise ErrorIA("Gemini respondió algo que no entendemos.")
    if (datos.get("promptFeedback") or {}).get("blockReason"):
        raise ErrorIA("Gemini no quiso responder este pedido.")
    candidatos = datos.get("candidates") or []
    if not candidatos:
        raise ErrorIA("Gemini no devolvió ninguna respuesta.")
    candidato = candidatos[0]
    motivo = candidato.get("finishReason")
    if motivo == "MAX_TOKENS":
        raise ErrorIA("la respuesta de Gemini quedó cortada.")
    if motivo not in (None, "STOP"):
        raise ErrorIA("Gemini no quiso responder este pedido.")
    partes = (candidato.get("content") or {}).get("parts") or []
    texto = "".join(p.get("text", "") for p in partes if isinstance(p, dict) and not p.get("thought"))
    return _leer_json(texto, "Gemini")


class AsistenteClaude(Asistente):
    """La API de Claude con el paquete oficial `anthropic` (solo si se elige "claude" en config_local.json)."""
    proveedor = "claude"
    # Modelos que aceptan la receta de respaldo del servidor si el modelo se niega a contestar.
    CON_RESPALDO = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}

    def __init__(self, clave, modelo=MODELOS_POR_DEFECTO["claude"], cliente=None):
        try:
            import anthropic
        except ImportError:
            raise ErrorIA("para usar Claude falta instalar el paquete anthropic (pip install anthropic).") from None
        self._anthropic = anthropic
        self.modelo = modelo
        self.cliente = cliente or anthropic.Anthropic(api_key=clave, timeout=180.0)

    def _json(self, sistema, pedido, esquema):
        a = self._anthropic
        argumentos = dict(model=self.modelo, max_tokens=16000, system=sistema,
                          messages=[{"role": "user", "content": pedido}],
                          output_config={"effort": "medium",
                                         "format": {"type": "json_schema", "schema": esquema}})
        try:
            if self.modelo in self.CON_RESPALDO:
                respuesta = self.cliente.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **argumentos)
            else:
                respuesta = self.cliente.messages.create(**argumentos)
        except a.AuthenticationError:
            raise ErrorIA("la clave de Claude no es válida (revisá anthropic_api_key en config_local.json).") from None
        except a.PermissionDeniedError:
            raise ErrorIA("la clave de Claude no tiene permiso para usar ese modelo.") from None
        except a.NotFoundError:
            raise ErrorIA(f"no existe el modelo \"{self.modelo}\" (revisá config_local.json).") from None
        except a.RateLimitError:
            raise LimiteIA("se llegó al límite de pedidos de Claude. Probá de nuevo en un rato.") from None
        except a.APIStatusError as error:
            raise ErrorIA(f"Claude respondió con un error ({error.status_code}). Puede ser que no quede "
                          "crédito en la cuenta.") from None
        except a.APIConnectionError:
            raise ErrorIA("no pudimos conectarnos con Claude. ¿Hay internet?") from None
        if respuesta.stop_reason == "refusal":
            raise ErrorIA("Claude no quiso responder este pedido.")
        if respuesta.stop_reason == "max_tokens":
            raise ErrorIA("la respuesta de Claude quedó cortada.")
        texto = next((b.text for b in respuesta.content if b.type == "text"), None)
        return _leer_json(texto, "Claude")


def crear_asistente(archivo=ARCHIVO_CONFIG):
    """El asistente del proveedor elegido en config_local.json, o None si no hay clave."""
    config = cargar_config(archivo)
    if not config:
        return None
    clase = AsistenteGemini if config["proveedor"] == "gemini" else AsistenteClaude
    return clase(config["clave"], config["modelo"])


def esquema_de_recetas(ingredientes, electrodomesticos, comidas):
    """Formato fijo de la respuesta (salida estructurada). El código igual lo vuelve a validar."""
    ingrediente = {"type": "object", "additionalProperties": False, "required": ["nombre", "cantidad", "opcional"],
                   "properties": {"nombre": {"type": "string", "enum": sorted(i["nombre"] for i in ingredientes)},
                                  "cantidad": {"type": "number"}, "opcional": {"type": "boolean"}}}
    receta = {"type": "object", "additionalProperties": False,
              "required": ["nombre", "descripcion", "comidas", "electrodomesticos", "fit", "tiempo_minutos",
                           "dias_heladera", "nivel", "popularidad", "guarnicion", "ingredientes", "pasos"],
              "properties": {
                  "nombre": {"type": "string"}, "descripcion": {"type": "string"},
                  "comidas": {"type": "array", "items": {"type": "string", "enum": list(comidas)}},
                  "electrodomesticos": {"type": "array", "items": {"type": "string",
                                                                   "enum": sorted(electrodomesticos)}},
                  "fit": {"type": "boolean"}, "tiempo_minutos": {"type": "integer"},
                  "dias_heladera": {"type": "integer"},
                  "nivel": {"type": "integer", "enum": [1, 2, 3]},
                  "popularidad": {"type": "integer", "enum": [2, 3]},
                  "guarnicion": {"type": "string", "enum": sorted(GUARNICIONES)},
                  "ingredientes": {"type": "array", "items": ingrediente},
                  "pasos": {"type": "array", "items": {"type": "string"}}}}
    return {"type": "object", "additionalProperties": False, "required": ["recetas"],
            "properties": {"recetas": {"type": "array", "items": receta}}}


# ---------------------------------------------------------------- validación en código

def _slug(texto):
    return re.sub(r"[^a-z0-9]+", "-", normalizar(texto)).strip("-")[:60]


def receta_de_la_ia(cruda, conocidos, recetas_base):
    """Convierte una receta de la IA al formato de la base. Devuelve (receta, None) o (None, motivo).

    Los ingredientes se toman de la base (`conocidos`, por nombre): la IA solo elige cuáles y cuánto.
    Así los alérgenos, las trazas y los términos de búsqueda nunca los decide la IA.
    """
    if not isinstance(cruda, dict):
        return None, "no tiene el formato de una receta"
    nombre = str(cruda.get("nombre") or "").strip()
    if not 3 <= len(nombre) <= 80:
        return None, "no tiene un nombre válido"
    if _slug(nombre) in {_slug(r["nombre"]) for r in recetas_base}:
        return None, "ya está en la base"
    comidas = cruda.get("comidas")
    electro = cruda.get("electrodomesticos")
    if not isinstance(comidas, list) or not comidas or not set(comidas) <= set(COMIDAS):
        return None, "no dice si es para almuerzo o cena"
    if not isinstance(electro, list) or not electro or not set(electro) <= set(ELECTRODOMESTICOS):
        return None, "no dice con qué se cocina"
    numeros = {}
    for campo, minimo, maximo in (("tiempo_minutos", 5, 240), ("dias_heladera", 0, 4), ("nivel", 1, 3),
                                  ("popularidad", 2, 3)):
        valor = cruda.get(campo)
        if isinstance(valor, float) and valor.is_integer():
            valor = int(valor)   # Algunos proveedores devuelven 3.0 en vez de 3.
        if not isinstance(valor, int) or isinstance(valor, bool) or not minimo <= valor <= maximo:
            return None, f"tiene un dato inválido ({campo})"
        numeros[campo] = valor
    if cruda.get("guarnicion") not in GUARNICIONES or not isinstance(cruda.get("fit"), bool):
        return None, "tiene un dato inválido"
    pasos = cruda.get("pasos")
    if (not isinstance(pasos, list) or not 2 <= len(pasos) <= 20
            or not all(isinstance(p, str) and 5 <= len(p.strip()) <= 800 for p in pasos)):
        return None, "no tiene un paso a paso válido"

    ingredientes, vistos = [], set()
    for i in cruda.get("ingredientes") or []:
        if not isinstance(i, dict) or i.get("nombre") not in conocidos:
            return None, f"usa un ingrediente que no está en la base ({i.get('nombre') if isinstance(i, dict) else i})"
        base = conocidos[i["nombre"]]
        cantidad = i.get("cantidad")
        tope = 2000 if base["unidad"] in ("g", "ml") else 12
        if (not isinstance(cantidad, (int, float)) or isinstance(cantidad, bool) or not 0 < cantidad <= tope
                or base["nombre"] in vistos):
            return None, f"tiene una cantidad inválida de {base['nombre']}"
        vistos.add(base["nombre"])
        nuevo = copy.deepcopy(base)
        if "cantidad_si_es_seco" in nuevo:
            nuevo["cantidad_si_es_seco"] = round(cantidad * nuevo["cantidad_si_es_seco"] / nuevo["cantidad"], 1)
        nuevo["cantidad"] = round(float(cantidad), 1)
        nuevo.pop("como_se_mide", None)
        if i.get("opcional") is True:
            nuevo["opcional"] = True
        else:
            nuevo.pop("opcional", None)
        ingredientes.append(nuevo)
    if sum(1 for i in ingredientes if not i.get("basico")) < 2:
        return None, "tiene muy pocos ingredientes"

    receta = {"id": "ia-" + _slug(nombre), "nombre": nombre, "descripcion": str(cruda.get("descripcion") or "")[:300],
              "comidas": [c for c in COMIDAS if c in comidas], "electrodomesticos": list(dict.fromkeys(electro)),
              "fit": cruda["fit"], **numeros, "guarnicion": cruda["guarnicion"], "ingredientes": ingredientes,
              "pasos": [p.strip() for p in pasos], "de_la_ia": True}
    sin_declarar = electrodomesticos_sin_declarar(texto_de(receta), electro)
    if sin_declarar:
        return None, f"usa {', '.join(sin_declarar)} y no lo dice"
    return receta, None


def pasos_reescritos_validos(pasos, nuevo, receta=None, conocidos=()):
    """Los pasos que reescribió la IA sirven si son una lista razonable, nombran el ingrediente nuevo y no suman
    electrodomésticos ni ingredientes de la base que la receta no tenía. `receta`: la que ya tiene el reemplazo,
    con los pasos viejos."""
    if not isinstance(pasos, list) or not 1 <= len(pasos) <= 25:
        return False
    if not all(isinstance(p, str) and 3 <= len(p.strip()) <= 800 for p in pasos):
        return False
    texto = " . ".join(pasos)
    if normalizar(nuevo) not in normalizar(texto):
        return False
    if receta is None:
        return True
    antes = texto_de(receta)
    if set(electrodomesticos_sin_declarar(texto, receta["electrodomesticos"])) \
            - set(electrodomesticos_sin_declarar(antes, receta["electrodomesticos"])):
        return False
    nombres = [i["nombre"] for i in receta["ingredientes"]]
    return not any(menciona_en_texto(texto, c) and not menciona_en_texto(antes, c)
                   and not any(menciona(n, c) for n in nombres) for c in conocidos)
