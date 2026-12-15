"""Prueba manual: python -m food_planner.precios arroz:g fideos:g huevos:un

Cada argumento es "ingrediente" o "ingrediente:unidad" (g, ml o un).
"""
import sys

from .eleccion import elegir_producto
from .guardado import guardar_consulta
from .vtex import carrefour, dia


def _pesos(valor):
    if valor is None:
        return "sin precio"
    return "$" + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _por_unidad(p):
    etiqueta = {"g": "kg", "ml": "litro", "un": "unidad"}[p.unidad]
    return f"{_pesos(p.precio_por_unidad)} por {etiqueta}"


def _linea(p):
    oferta = f" (oferta, antes {_pesos(p.precio_lista)})" if p.en_oferta else ""
    return f"{p.nombre}: {_pesos(p.precio)}{oferta}, {_por_unidad(p)}"


def main(argumentos):
    pedidos = [a.split(":", 1) if ":" in a else (a, None) for a in argumentos] or [
        ("arroz", "g"), ("fideos", "g"), ("huevos", "un")]
    for supermercado in (carrefour(), dia()):
        print(f"\n=== {supermercado.nombre} ===")
        for ingrediente, unidad in pedidos:
            try:
                productos = supermercado.buscar(ingrediente)
            except Exception as error:
                print(f"\n{ingrediente}: no se pudo consultar ({error}). Se muestra como sin precio.")
                continue
            guardar_consulta(supermercado.nombre, ingrediente, productos)
            eleccion = elegir_producto(productos, ingrediente, unidad)
            print(f"\n{ingrediente}:")
            if not eleccion.encontrado:
                print("  No está en este súper.")
                continue
            p = eleccion.elegido
            print(f"  Elegido: {_linea(p)}")
            for alternativa in eleccion.alternativas:
                print(f"  Alternativa: {_linea(alternativa)}")
            print(f"  Consultado: {p.fecha_consulta}, zona: {p.zona}")


if __name__ == "__main__":
    main(sys.argv[1:])
