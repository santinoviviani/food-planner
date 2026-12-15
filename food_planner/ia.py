"""IA con la API de Claude (ver SPEC.md, "Versión 2", parte 1).

La IA propone recetas fuera de la base y reescribe los pasos cuando se reemplaza un ingrediente.
Nunca decide sola lo que importa:
- Las recetas que propone se validan acá, en código: solo pueden usar ingredientes de la base (que ya tienen
  sus alérgenos marcados a lo seguro y su término de búsqueda), y después pasan por los mismos filtros y el
  mismo puntaje que las de la base (alergias, electrodomésticos, lo que no le gusta, fit y presupuesto).
- Los precios salen del súper, nunca de la IA.

La clave va en config_local.json, que nunca se sube (ver config_local.example.json).
"""
import copy
import json
import re
from pathlib import Path

from .formulario import COMIDAS, normalizar
from .recetas import GUARNICIONES

ARCHIVO_CONFIG = Path(__file__).resolve().parents[1] / "config_local.json"
MODELO_POR_DEFECTO = "claude-opus-5-5"
MAXIMO_RECETAS_IA = 2
# Modelos que aceptan la receta de respaldo del servidor si el modelo se niega a contestar.
MODELOS_CON_RESPALDO = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2",
                        "claude-fable-5-1"}
ELECTRODOMESTICOS = ["hornalla", "horno", "microondas", "freidora de aire", "pava eléctrica", "licuadora",
                     "procesadora", "olla a presión"]


class ErrorIA(Exception):
    """La IA no se pudo usar. El mensaje es para el usuario y nunca incluye la clave."""


def cargar_config(archivo=ARCHIVO_CONFIG):
    """{"clave": ..., "modelo": ...} o None si no hay clave."""
    archivo = Path(archivo)
    if not archivo.exists():
        return None
    try:
        datos = json.loads(archivo.read_text(encoding="utf-8"))
    except ValueError:
        raise ErrorIA("config_local.json no es un JSON válido: compará con config_local.example.json.") from None
    clave = str(datos.get("anthropic_api_key") or "").strip()
    if not clave:
        return None
    return {"clave": clave, "modelo": str(datos.get("modelo") or MODELO_POR_DEFECTO).strip()}


# ---------------------------------------------------------------- cliente

SISTEMA_RECETAS = """Sos un cocinero argentino que escribe recetas caseras para alguien que vive solo y nunca cocinó.
Proponés comidas comunes en una casa argentina (nada raro ni gourmet), baratas y fáciles.
Reglas:
- Usá solo los ingredientes de la lista que te pasan, con esos nombres exactos. La sal y el aceite también están ahí si se pueden usar.
- Usá solo los electrodomésticos que te pasan.
- Las cantidades son por porción, en la unidad de cada ingrediente (g, ml o un), realistas para una persona.
- Los pasos están en español rioplatense, son concretos (tiempos, fuego, cómo darse cuenta de que está listo) y se entienden sin saber cocinar.
- No repitas recetas que ya están en la base."""

SISTEMA_REEMPLAZO = """Sos un cocinero argentino que ajusta recetas caseras para alguien que nunca cocinó.
Te pasan una receta y un ingrediente que se reemplaza por otro. Reescribí los pasos para usar el ingrediente nuevo:
cambiá lo que haga falta (cortes, tiempos de cocción, en qué momento se agrega), en español rioplatense, concreto y claro.
No agregues ingredientes que no estén en la lista. Nombrá el ingrediente nuevo con su nombre exacto."""


class AsistenteClaude:
    """Habla con la API de Claude con el paquete oficial `anthropic`. Los tests usan uno de mentira."""

    def __init__(self, clave, modelo=MODELO_POR_DEFECTO, cliente=None):
        import anthropic   # Solo hace falta si la IA está activa.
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
            if self.modelo in MODELOS_CON_RESPALDO:
                respuesta = self.cliente.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **argumentos)
            else:
                respuesta = self.cliente.messages.create(**argumentos)
        except a.AuthenticationError:
            raise ErrorIA("la clave de la IA no es válida (revisá config_local.json).") from None
        except a.PermissionDeniedError:
            raise ErrorIA("la clave de la IA no tiene permiso para usar ese modelo.") from None
        except a.NotFoundError:
            raise ErrorIA(f"no existe el modelo \"{self.modelo}\" (revisá config_local.json).") from None
        except a.RateLimitError:
            raise ErrorIA("la IA está ocupada. Probá de nuevo en un rato.") from None
        except a.APIStatusError as error:
            raise ErrorIA(f"la IA respondió con un error ({error.status_code}). Puede ser que no quede "
                          "crédito en la cuenta.") from None
        except a.APIConnectionError:
            raise ErrorIA("no pudimos conectarnos con la IA. ¿Hay internet?") from None
        if respuesta.stop_reason == "refusal":
            raise ErrorIA("la IA no quiso responder este pedido.")
        if respuesta.stop_reason == "max_tokens":
            raise ErrorIA("la respuesta de la IA quedó cortada.")
        texto = next((b.text for b in respuesta.content if b.type == "text"), None)
        try:
            return json.loads(texto)
        except (TypeError, ValueError):
            raise ErrorIA("la IA respondió algo que no entendemos.") from None

    def proponer_recetas(self, pedido):
        """`pedido` lo arma `armar_pedido`. Devuelve una lista de recetas crudas (sin validar)."""
        esquema = esquema_de_recetas(pedido["ingredientes"], pedido["electrodomesticos"], pedido["comidas"])
        datos = self._json(SISTEMA_RECETAS, json.dumps(pedido, ensure_ascii=False, indent=1), esquema)
        recetas = datos.get("recetas") if isinstance(datos, dict) else None
        return recetas if isinstance(recetas, list) else []

    def reescribir_pasos(self, receta, original, nuevo):
        """Los pasos de `receta` usando `nuevo` en vez de `original`. Devuelve una lista de textos (sin validar)."""
        pedido = {"receta": receta["nombre"], "ingredientes": [i["nombre"] for i in receta["ingredientes"]],
                  "pasos": receta["pasos"], "se_reemplaza": original, "por": nuevo}
        esquema = {"type": "object", "additionalProperties": False, "required": ["pasos"],
                   "properties": {"pasos": {"type": "array", "items": {"type": "string"}}}}
        datos = self._json(SISTEMA_REEMPLAZO, json.dumps(pedido, ensure_ascii=False, indent=1), esquema)
        return datos.get("pasos") if isinstance(datos, dict) else None


def crear_asistente(archivo=ARCHIVO_CONFIG):
    """El asistente si hay clave en config_local.json; si no, None."""
    config = cargar_config(archivo)
    return AsistenteClaude(config["clave"], config["modelo"]) if config else None


def esquema_de_recetas(ingredientes, electrodomesticos, comidas):
    """Formato fijo de la respuesta (salida estructurada de la API). El código igual lo vuelve a validar."""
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
    return receta, None


def pasos_reescritos_validos(pasos, nuevo):
    """Los pasos que reescribió la IA sirven si son una lista razonable y nombran el ingrediente nuevo."""
    if not isinstance(pasos, list) or not 1 <= len(pasos) <= 25:
        return False
    if not all(isinstance(p, str) and 3 <= len(p.strip()) <= 800 for p in pasos):
        return False
    return normalizar(nuevo) in normalizar(" ".join(pasos))
