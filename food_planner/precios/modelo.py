from dataclasses import dataclass, asdict


@dataclass
class Producto:
    supermercado: str
    sku: str
    nombre: str
    precio: float | None          # Precio actual (con oferta, si hay). None = sin precio.
    precio_lista: float | None    # Precio sin oferta.
    cantidad: float | None        # En la unidad de abajo. None si no se pudo leer.
    unidad: str | None            # "g", "ml" o "un".
    disponible: bool
    fecha_consulta: str           # ISO 8601, hora de Argentina.
    zona: str                     # Por ejemplo "Palermo (CP 1425)" o "por defecto del sitio".
    url: str = ""
    sin_tacc: bool = False        # Lo dice el nombre o está en la colección "Sin TACC" del súper.

    @property
    def en_oferta(self):
        return self.precio is not None and self.precio_lista is not None and self.precio < self.precio_lista

    @property
    def precio_por_unidad(self):
        """Precio por kilo, por litro o por unidad. None si no se puede calcular."""
        if not self.precio or not self.cantidad:
            return None
        if self.unidad in ("g", "ml"):
            return self.precio / self.cantidad * 1000
        return self.precio / self.cantidad

    def a_dict(self):
        return asdict(self)
