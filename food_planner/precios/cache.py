"""Guarda en memoria las búsquedas de un súper durante un rato (ver SPEC.md, "Interfaz web")."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

UNA_HORA = 3600


class SuperConCache:
    """Envuelve un súper (con `.nombre` y `.buscar`). Los errores no se guardan: se reintenta la próxima vez."""

    def __init__(self, supermercado, duracion=UNA_HORA, reloj=time.monotonic):
        self._super = supermercado
        self.nombre = supermercado.nombre
        self.duracion = duracion
        self._reloj = reloj
        self._guardado = {}
        self._lock = threading.Lock()

    def buscar(self, termino):
        ahora = self._reloj()
        with self._lock:
            guardado = self._guardado.get(termino)
            if guardado and ahora - guardado[0] < self.duracion:
                return list(guardado[1])
        productos = self._super.buscar(termino)
        with self._lock:
            self._guardado[termino] = (ahora, productos)
        return list(productos)


def precargar(supermercados, terminos, hilos=8):
    """Busca todos los términos en todos los súper a la vez, para que la primera consulta no tarde minutos."""
    def buscar(par):
        supermercado, termino = par
        try:
            supermercado.buscar(termino)
        except Exception:
            pass   # El Catalogo lo reintenta y, si sigue fallando, lo muestra como "sin precio".
    with ThreadPoolExecutor(max_workers=hilos) as pool:
        list(pool.map(buscar, [(s, t) for s in supermercados for t in terminos]))
