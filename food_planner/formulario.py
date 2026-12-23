"""Los datos que carga el usuario en el formulario (ver SPEC.md, "Qué le pregunta la app al usuario")."""
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

DIAS_SEMANA = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
COMIDAS = ["almuerzo", "cena"]
SUPERMERCADOS_V1 = ["Carrefour", "Día"]


def normalizar(texto):
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii").lower().strip()


def separar_cosas(textos):
    """Lo que escribe el usuario en "no me gusta" o en otras alergias, una cosa por elemento:
    "el choclo y la sopa" -> ["choclo", "sopa"]. Ante la duda se separa: es más seguro sacar de más."""
    cosas = []
    for texto in textos:
        for cosa in re.split(r"[,;\n]|\s(?:y|e|o|u|ni)\s", texto, flags=re.IGNORECASE):
            cosa = re.sub(r"^\s*(?:no me gustan? )?(?:(?:el|la|los|las|ni)\s+)?", "", cosa, flags=re.IGNORECASE).strip(" .")
            if cosa:
                cosas.append(cosa)
    return list(dict.fromkeys(cosas))


@dataclass
class Formulario:
    presupuesto: float
    dias: list
    comidas: list
    personas: int = 1
    electrodomesticos: set = field(default_factory=set)
    fit: bool = False
    alergias: set = field(default_factory=set)            # "gluten", "lacteos", "huevo", "mani", ...
    otras_alergias: list = field(default_factory=list)    # Texto libre de "otro".
    no_le_gusta: list = field(default_factory=list)
    basicos_en_casa: set = field(default_factory=set)     # Nombres de ingredientes básicos que ya tiene.
    supermercados: list = field(default_factory=lambda: ["Carrefour"])
    favoritos: list = field(default_factory=list)          # Comidas o recetas favoritas, texto libre.
    recetas_ia: bool = False                               # Sumar recetas nuevas propuestas por la IA.

    def __post_init__(self):
        self.dias = sorted({normalizar(d) for d in self.dias}, key=DIAS_SEMANA.index)
        self.comidas = [c for c in COMIDAS if c in {normalizar(x) for x in self.comidas}]
        self.electrodomesticos = set(self.electrodomesticos)
        self.alergias = {normalizar(a).replace(" ", "_") for a in self.alergias}
        self.basicos_en_casa = set(self.basicos_en_casa)
        self.no_le_gusta = separar_cosas(self.no_le_gusta)
        self.otras_alergias = separar_cosas(self.otras_alergias)
        self.favoritos = list(dict.fromkeys(x.strip() for x in self.favoritos if x.strip()))
        if not self.dias:
            raise ValueError("Elegí al menos un día.")
        if not self.comidas:
            raise ValueError("Elegí almuerzo, cena o las dos.")
        if not self.supermercados:
            raise ValueError("Elegí al menos un súper.")
        if self.presupuesto <= 0:
            raise ValueError("El presupuesto tiene que ser mayor a cero.")
        if self.personas < 1:
            raise ValueError("Tiene que ser para al menos una persona.")
        otros = [s for s in self.supermercados if s not in SUPERMERCADOS_V1]
        if otros:
            raise ValueError(f"En la versión 1 solo se puede elegir Carrefour o Día (próximamente: {', '.join(otros)}).")

    @classmethod
    def desde_json(cls, ruta):
        return cls(**json.loads(Path(ruta).read_text(encoding="utf-8")))
