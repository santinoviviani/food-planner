# Food Planner

App web que arma la semana de comidas a partir de un presupuesto: qué comprar y en qué súper, qué cocinar, en qué cantidades y el paso a paso de cada receta.

Pensada para gente que recién empieza a vivir sola o que no sabe por dónde arrancar con las compras y la cocina.

Estado: versión 1 terminada. Versión 2 en curso: la parte 1 (IA con Gemini, gratis) está programada y falta probarla con una clave real. El detalle de qué hace y cómo decide está en [SPEC.md](SPEC.md).

## Qué hace

Le decís:

- cuánta plata tenés para la semana;
- qué días y qué comidas (almuerzo, cena o las dos);
- para cuántas personas;
- con qué cocinás (hornalla, horno, microondas, freidora de aire y otros);
- si querés comida fit, tus alergias y lo que no te gusta;
- tus comidas favoritas;
- qué básicos tenés en casa (aceite, sal, especias);
- en qué súper comprás: Carrefour y Día por ahora.

Y te devuelve:

- **El menú de la semana.** Sale de una base de 102 recetas caseras (milanesas, fideos con tuco, tartas, empanadas, guisos y más).
  - Aprovecha lo que rinde para dos días: cocinás una vez y comés dos.
  - Almuerzo y cena nunca son lo mismo el mismo día.
  - Si se puede, no repite la misma proteína ni la misma guarnición más de 2 veces por semana.
- **La lista de compras con precios reales de Carrefour y Día** (zona Palermo), con la fecha de consulta y el total.
  - Compra paquetes enteros, eligiendo el que sale menos para lo que necesitás.
  - Va todo a un solo súper salvo que dividir la compra ahorre más de $3.000.
- **Cada receta con las cantidades para tu gente y el paso a paso**, explicado para alguien que nunca cocinó.

El total nunca pasa tu presupuesto. Si no alcanza, te dice cuánto falta y propone sacar los últimos días. Si sobra plata, el plan mejora: entran tus favoritos, hay más variedad y las comidas son más completas. Y si con un poco más de plata el plan no repetiría proteína ni guarnición, te dice cuánto más haría falta.

En el menú, cada comida tiene un botón **"cambiar"**: te propone otra receta que entre en la plata y actualiza la lista de compras, sin volver a llenar el formulario.

Las alergias se filtran en el código, receta por receta, y la app siempre te recuerda revisar la etiqueta, porque cada marca puede tener alérgenos distintos. Si un producto no está en el súper, no elige por vos: te pregunta si buscarlo en el otro súper, reemplazarlo o sacar la receta.

## Cómo abrirla

Hace falta Python 3 (está probada con Python 3.15). No hay que instalar nada más: usa solo la biblioteca estándar, también para la IA.

1. Abrí una terminal en la carpeta del proyecto.
2. Arrancá la app:

   ```powershell
   python -m food_planner.web
   ```

3. Entrá a http://localhost:8000 en el navegador.
4. Para cerrarla, apretá Ctrl+C en la terminal.

Para abrirla desde el celular en la misma red wifi, arrancala así y entrá desde el celular a `http://<la IP de tu computadora>:8000`:

```powershell
python -m food_planner.web --host 0.0.0.0
```

Para usar otro puerto, sumá `--puerto 8080`.

Necesita internet para consultar los precios. La primera vez que armás un plan tarda alrededor de medio minuto, porque consulta todos los productos en los dos súper; después los precios quedan guardados en memoria una hora y armar o cambiar el plan tarda unos segundos. Las consultas también se guardan en `data/precios.json`, que no se sube al repo.

## La IA (opcional)

Con la IA, la app puede sumar hasta 2 recetas caseras nuevas cuando al menú le falta variedad o alguno de tus favoritos, y reescribe los pasos cuando reemplazás un ingrediente. Las recetas de la IA solo pueden usar ingredientes de la base y pasan por los mismos filtros que las demás (alergias, lo que no te gusta, con qué cocinás y la plata).

Usa Gemini con el nivel gratuito de Google AI Studio: no hace falta tarjeta.

1. Sacá una clave gratis:
   1. Entrá a https://aistudio.google.com/apikey con tu cuenta de Google.
   2. La primera vez, aceptá los términos: AI Studio crea solo un proyecto de Google Cloud para la clave.
   3. Tocá "Create API key" y copiá la clave.
2. Copiá `config_local.example.json` como `config_local.json` y pegá la clave en `gemini_api_key`.
3. Volvé a arrancar la app. En la terminal tiene que decir "IA: activa, Gemini (gemini-4-hydrogen)".

`config_local.json` nunca se sube al repo (está en `.gitignore`). Sin clave, la casilla de la IA aparece apagada y el plan se arma solo con las recetas de la base.

El nivel gratuito tiene un límite de pedidos por minuto y por día; el diario se renueva a la madrugada (medianoche de California). Si se llega al límite, la app sigue andando sin IA y te avisa. En el nivel gratuito Google puede usar lo que se le manda para mejorar sus productos. La app no le manda tus datos personales: solo ingredientes, precios, electrodomésticos y nombres de recetas.

Para cambiar de proveedor o de modelo, editá `config_local.json`:
- `"modelo"`: vacío usa el de por defecto (`gemini-4-hydrogen`). Si está saturado, la app usa sola uno más liviano (`gemini-3.5-flash-lite`).
- `"proveedor": "claude"` usa la API de Claude (paga) con `anthropic_api_key`. Para eso hay que instalar el paquete `anthropic` (`python -m pip install anthropic`).

## Otras formas de usarla

- **Armar el plan desde la terminal**, con un formulario en JSON (hay uno de ejemplo):

  ```powershell
  python -m food_planner ejemplos/caso_v1.json
  ```

- **Ver qué producto elige para un ingrediente** en cada súper:

  ```powershell
  python -m food_planner.precios arroz:g huevos:un
  ```

## Tests

```powershell
python -m unittest
```

Cubren los filtros (alergias, electrodomésticos, lo que no te gusta, fit), el presupuesto, la variedad, los favoritos, el botón "cambiar", la IA y la API web. No consultan los súper ni la IA: usan precios y respuestas de prueba.

## Archivos

- `SPEC.md`: qué hace la app y cómo decide. Es la fuente de verdad.
- `data/recetas.json`: la base de recetas.
- `food_planner/`: el código. `plan.py` arma el plan, `precios/` consulta los súper, `ia.py` y `con_ia.py` hablan con la IA y validan lo que propone, y `web/` tiene el servidor y la página.
- `tests/`: los tests.
