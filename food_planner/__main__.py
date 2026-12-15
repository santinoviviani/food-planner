"""Arma el plan con precios reales: python -m food_planner ejemplos/caso_v1.json"""
import sys

from .formulario import Formulario
from .mostrar import texto_resultado
from .plan import Catalogo, armar_plan
from .precios.guardado import guardar_consulta
from .precios.vtex import carrefour, dia
from .recetas import cargar_recetas

SUPERMERCADOS = {"Carrefour": carrefour, "Día": dia}


def main(argumentos):
    if len(argumentos) != 1:
        print("Uso: python -m food_planner formulario.json")
        return 2
    formulario = Formulario.desde_json(argumentos[0])
    catalogo = Catalogo([SUPERMERCADOS[s]() for s in formulario.supermercados], al_buscar=guardar_consulta)
    print(texto_resultado(armar_plan(cargar_recetas(), formulario, catalogo)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
