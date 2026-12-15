"""Consulta de precios en supermercados que usan VTEX (Carrefour y Día en la versión 1).

Pasos:
1. Se busca la zona (región) del código postal.
2. Se busca el ingrediente con el buscador "intelligent search", filtrado por esa zona.
3. Se confirman precios y stock con una simulación de carrito para ese código postal.
   Si la simulación falla, se usan los precios de la búsqueda y se avisa en `zona`.
"""
import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from .cantidades import cantidad_por_medida, leer_cantidad
from .eleccion import es_sin_tacc
from .modelo import Producto

HORA_ARGENTINA = timezone(timedelta(hours=-3))
CODIGO_POSTAL_PALERMO = "1425"
_CABECERAS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36",
    "Accept": "application/json",
}


def _pedir_json(url, cuerpo=None, timeout=20):
    cabeceras = dict(_CABECERAS)
    datos = None
    if cuerpo is not None:
        cabeceras["Content-Type"] = "application/json"
        datos = json.dumps(cuerpo).encode("utf-8")
    pedido = urllib.request.Request(url, data=datos, headers=cabeceras)
    with urllib.request.urlopen(pedido, timeout=timeout) as respuesta:
        return json.load(respuesta)


class SuperVtex:
    def __init__(self, nombre, dominio, codigo_postal=CODIGO_POSTAL_PALERMO, nombre_zona="Palermo",
                 pedir_json=_pedir_json, ahora=None, coleccion_sin_tacc=None):
        self.nombre = nombre
        self.dominio = dominio
        self.codigo_postal = codigo_postal
        self.nombre_zona = nombre_zona
        self._pedir_json = pedir_json
        self._ahora = ahora or (lambda: datetime.now(HORA_ARGENTINA))
        self._region = None
        # Nombre exacto de la colección del súper que agrupa productos sin TACC (None si no tiene).
        self.coleccion_sin_tacc = coleccion_sin_tacc

    @property
    def _base(self):
        return f"https://{self.dominio}"

    def region(self):
        """Id de región VTEX para el código postal, o None si el súper no la da."""
        if self._region is None:
            try:
                q = urllib.parse.urlencode({"country": "ARG", "postalCode": self.codigo_postal})
                regiones = self._pedir_json(f"{self._base}/api/checkout/pub/regions?{q}")
                self._region = regiones[0]["id"] if regiones else ""
            except Exception:
                self._region = ""
        return self._region or None

    def buscar(self, texto, cantidad=20):
        """Busca `texto` y devuelve una lista de Producto con precios de la zona."""
        parametros = {"query": texto, "count": cantidad, "locale": "es-AR"}
        region = self.region()
        if region:
            parametros["regionId"] = region
        url = f"{self._base}/api/io/_v/api/intelligent-search/product_search/?{urllib.parse.urlencode(parametros)}"
        resultado = self._pedir_json(url)
        fecha = self._ahora().isoformat(timespec="seconds")

        productos = []
        for p in resultado.get("products", []):
            producto = self._producto_desde_busqueda(p, fecha)
            if producto is not None:
                productos.append(producto)

        self._confirmar_precios(productos)
        return productos

    def _producto_desde_busqueda(self, p, fecha):
        if not p.get("items"):
            return None
        item = p["items"][0]
        # Solo el vendedor principal del súper ("1"); los otros son vendedores externos (marketplace).
        oferta = next((s["commertialOffer"] for s in item.get("sellers", []) if s.get("sellerId") == "1"), None)
        if oferta is None:
            return None
        nombre = p.get("productName", "")
        precio = oferta.get("Price") or None
        lista = oferta.get("ListPrice") or None
        cantidad = leer_cantidad(nombre)
        if cantidad is None:
            # Productos por peso ("Zanahoria x kg."): se venden de a `unitMultiplier` kilos y la
            # búsqueda da el precio por kilo. Se pasa a precio por lo que se vende.
            cantidad = cantidad_por_medida(item.get("measurementUnit"), item.get("unitMultiplier"))
            if cantidad is not None:
                multiplicador = item.get("unitMultiplier") or 1
                precio = precio * multiplicador if precio else precio
                lista = lista * multiplicador if lista else lista
        # Algunos sitios VTEX devuelven un precio de lista absurdo; si es menor al actual o
        # más de 10 veces mayor, no se usa.
        if lista is not None and precio is not None and (lista < precio or lista > precio * 10):
            lista = precio
        return Producto(
            supermercado=self.nombre,
            sku=str(item.get("itemId")),
            nombre=nombre,
            precio=precio,
            precio_lista=lista,
            cantidad=cantidad[0] if cantidad else None,
            unidad=cantidad[1] if cantidad else None,
            disponible=bool(oferta.get("AvailableQuantity")) and bool(precio),
            fecha_consulta=fecha,
            zona=f"{self.nombre_zona} (CP {self.codigo_postal}), sin confirmar",
            url=f"{self._base}/{p.get('linkText', '')}/p" if p.get("linkText") else "",
            sin_tacc=es_sin_tacc(nombre) or self._en_coleccion_sin_tacc(p),
        )

    def _en_coleccion_sin_tacc(self, p):
        """Solo cuenta la colección con ese nombre exacto (no las de promociones que mencionan "sin TACC")."""
        if not self.coleccion_sin_tacc:
            return False
        return any((c.get("name") or "").strip() == self.coleccion_sin_tacc for c in p.get("productClusters") or [])

    def _confirmar_precios(self, productos):
        if not productos:
            return
        cuerpo = {
            "items": [{"id": p.sku, "quantity": 1, "seller": "1"} for p in productos],
            "country": "ARG",
            "postalCode": self.codigo_postal,
        }
        try:
            simulacion = self._pedir_json(f"{self._base}/api/checkout/pub/orderForms/simulation?sc=1", cuerpo)
        except Exception:
            for p in productos:
                p.zona = "precio por defecto del sitio (no se pudo confirmar la zona)"
            return

        por_sku = {}
        for item in simulacion.get("items", []):
            por_sku.setdefault(str(item.get("id")), item)
        for p in productos:
            item = por_sku.get(p.sku)
            if item is None:
                p.disponible = False
                p.zona = f"{self.nombre_zona} (CP {self.codigo_postal})"
                continue
            # La simulación da los precios en centavos.
            # sellingPrice es por lo que se vende (en productos por peso, `unitMultiplier` kilos);
            # listPrice es por unidad de medida (por kilo), así que se lleva a lo mismo.
            venta = item.get("sellingPrice") or item.get("price")
            lista = item.get("listPrice")
            if lista:
                lista = lista * (item.get("unitMultiplier") or 1)
            if venta:
                p.precio = venta / 100
            if lista and venta and lista >= venta:
                p.precio_lista = lista / 100
            elif venta:
                p.precio_lista = max(p.precio_lista or 0, p.precio)
            p.disponible = item.get("availability") == "available" and bool(venta)
            p.zona = f"{self.nombre_zona} (CP {self.codigo_postal})"


def carrefour(**kwargs):
    kwargs.setdefault("coleccion_sin_tacc", "Sin TACC")
    return SuperVtex("Carrefour", "www.carrefour.com.ar", **kwargs)


def dia(**kwargs):
    return SuperVtex("Día", "diaonline.supermercadosdia.com.ar", **kwargs)
