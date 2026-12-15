"""Guarda las consultas de precios con su fecha, en data/precios.json."""
import json
from pathlib import Path

ARCHIVO = Path(__file__).resolve().parents[2] / "data" / "precios.json"


def guardar_consulta(supermercado, ingrediente, productos, archivo=ARCHIVO):
    """Agrega (o reemplaza) la última consulta de `ingrediente` en `supermercado`."""
    archivo = Path(archivo)
    datos = json.loads(archivo.read_text(encoding="utf-8")) if archivo.exists() else {}
    datos.setdefault(supermercado, {})[ingrediente] = [p.a_dict() for p in productos]
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
