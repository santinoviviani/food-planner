# Food Planner

App web que arma la semana de comidas a partir de un presupuesto: qué comprar y en qué súper, qué cocinar, en qué cantidades y el paso a paso de cada receta.

Pensada para gente que recién empieza a vivir sola o que no sabe por dónde arrancar con las compras y la cocina.

Estado: versión 1 terminada (sin IA). El detalle de qué hace y cómo decide está en [SPEC.md](SPEC.md).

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

Hace falta Python 3 (está probada con Python 3.15). No necesita instalar nada más: usa solo la biblioteca estándar.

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

Cubren los filtros (alergias, electrodomésticos, lo que no te gusta, fit), el presupuesto, la variedad, los favoritos, el botón "cambiar" y la API web. No consultan los súper: usan precios de prueba.

## Archivos

- `SPEC.md`: qué hace la app y cómo decide. Es la fuente de verdad.
- `data/recetas.json`: la base de recetas.
- `food_planner/`: el código. `plan.py` arma el plan, `precios/` consulta los súper y `web/` tiene el servidor y la página.
- `tests/`: los tests.
