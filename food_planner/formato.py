"""Formato de números para mostrar al usuario (estilo argentino: $1.234)."""


def pesos(valor):
    return "$" + f"{valor:,.0f}".replace(",", ".")
