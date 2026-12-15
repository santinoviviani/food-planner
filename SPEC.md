# Food Planner: spec

## Qué es
Una app web a la que le decís cuánta plata tenés, qué días querés cocinar y con qué cocinás, y te devuelve qué comprar, en qué súper, qué comidas hacer, en qué cantidades y cómo hacerlas paso a paso.

## Por qué
Cuando empezás a vivir solo no sabés qué comprar, cuánto, ni qué cocinar con lo que tenés. La idea es que alguien que nunca organizó una semana de comidas pueda hacerlo sin pensar.

## Para quién
Gente que recién se muda sola o que no sabe manejarse con las compras y la cocina.

## Qué le pregunta la app al usuario
- Presupuesto para la semana (en pesos).
- Qué días quiere cocinar.
- Qué comidas de esos días (almuerzo, cena o las dos).
- Para cuántas personas.
- Qué electrodomésticos tiene: hornalla, horno, microondas, freidora de aire, pava eléctrica, licuadora, procesadora, olla a presión.
- Si quiere comida fit.
- Si es alérgico a algo (gluten, lácteos, huevo, maní, frutos secos, mariscos, pescado, soja, otro). Junto a las alergias, la app siempre muestra "revisá la etiqueta", porque cada marca puede tener alérgenos distintos.
- Qué básicos tiene en casa (aceite, sal, especias): una sola vez, con casillas. Los que no tilda van a la lista de compras.
- Si hay algo que no le gusta.
- En qué súper quiere comprar: Coto, Carrefour, Día, Jumbo, Disco o Vea (puede elegir varios). En la versión 1 solo se pueden elegir Carrefour y Día; Coto, Jumbo, Disco y Vea aparecen como "próximamente" y no se pueden elegir.

## Qué devuelve
- El menú de la semana: qué se come cada día que eligió.
- La lista de compras, con producto, cantidad, precio y súper donde conviene, y el total.
- El total nunca pasa el presupuesto. Si no alcanza, lo dice y propone qué recortar.
- Cada receta con porciones para la cantidad de personas, ingredientes en gramos o unidades y el paso a paso.
- Si una comida rinde para dos días, lo aprovecha (cocinar una vez, comer dos).

## Cómo se arma el plan (sin IA)
1. Comidas de la semana: cada día elegido por cada comida elegida (almuerzo, cena), en orden.
2. Filtros, en código y con tests:
   - Electrodomésticos: la receta solo usa los que tiene.
   - Alergias: si un ingrediente obligatorio tiene el alérgeno, la receta no entra. Si es opcional, se saca el ingrediente y se avisa. Las alergias escritas en "otro" se tratan como ingredientes prohibidos (se buscan en el nombre del ingrediente).
   - Lo que no le gusta: igual que "otro": si es un ingrediente obligatorio, la receta no entra; si es opcional, se saca y se avisa.
   - Fit: si quiere comida fit, solo entran recetas fit.
   - Si a la receta le falta en el súper un producto obligatorio, no se elige sola: queda en una lista de "recetas con faltantes" para preguntarle al usuario.
3. Cocinar una vez, comer dos: cada vez que se cocina, la comida alcanza para esa comida y la siguiente, si la receta aguanta en la heladera los días que hay entre las dos (`dias_heladera`). Máximo dos comidas por vez.
4. Elección de recetas: primero las más baratas por porción, sin repetir mientras haya recetas distintas para elegir. Una misma receta se cocina como máximo 2 veces por semana, también cuando no alcanza la plata. Si no hay suficientes recetas distintas, las comidas que faltan quedan sin receta y se avisa.
5. Porciones: personas × comidas que cubre. Si la receta se hace por tanda (por ejemplo una tarta de 4), se redondea para arriba a tandas enteras.
6. Lista de compras:
   - Se suman las cantidades de cada ingrediente en todo el menú.
   - Los básicos que el usuario tildó como que tiene no se compran.
   - Se compran paquetes enteros. Entre los productos que coinciden con el ingrediente, se compra el que cuesta menos en total para la cantidad que hace falta (así no se compra un maple de 30 huevos si hacen falta 4). En la lista figura el súper de cada producto.
   - Por defecto, todo se compra en un solo súper: el que sale más barato en total. La compra se divide entre súper solo si así se ahorran más de $3.000. Si no se divide y dividir igual ahorraría algo, se muestra "si también vas a <súper> ahorrás $X". Si ningún súper tiene todo, se divide.
7. Presupuesto: si el total pasa el presupuesto, primero se prueba cambiar recetas por otras más baratas. Si igual no alcanza, se dice cuánto falta y se proponen recortes: sacar comidas desde el final de la semana, de a una, y armar el plan más barato posible para las que quedan, hasta entrar en el presupuesto. Nunca quedan huecos en el medio de la semana. El plan que se muestra siempre entra en el presupuesto; el usuario decide si acepta los recortes.
8. Si el usuario tiene alguna alergia, el plan muestra "revisá la etiqueta".
9. Respuestas cuando falta un producto: la app muestra cada receta que no entró por un faltante y pregunta qué hacer. Con las respuestas se vuelve a armar el plan:
   - Buscarlo en el otro súper: se suma el otro súper de la versión 1 a la búsqueda (solo aparece si el usuario no los eligió a los dos).
   - Reemplazarlo: el usuario elige el reemplazo de una lista de ingredientes de la base que se miden igual (gramos, mililitros o unidades), que en la base se usan en cantidades parecidas (entre un tercio y el triple; así no se ofrece cambiar papa por ajo) y que pasan sus filtros de alergias y lo que no le gusta. Se usa la misma cantidad y la receta suma al principio "donde diga X, usá Y".
   - Sacar la receta: la receta no se vuelve a proponer.
   La receta con el faltante resuelto puede entrar al menú como cualquier otra (si es de las más baratas).

## Interfaz web (versión 1)
- Un servidor en Python, solo con la biblioteca estándar, sirve una página y una API en la misma computadora.
- Una sola pantalla con el formulario: presupuesto, días, comidas, personas, electrodomésticos, fit, alergias (con "otro"), lo que no le gusta, básicos que tiene en casa (casillas) y súper. Coto, Jumbo, Disco y Vea aparecen como "próximamente", sin poder elegirse.
- Al enviar, muestra: los avisos ("revisá la etiqueta", si no alcanza), el menú de la semana, la lista de compras por súper con el total y la fecha de los precios, las preguntas por los productos que faltan y cada receta con su paso a paso.
- Se tiene que ver bien en el celular.
- Los precios consultados se guardan en memoria una hora, para que volver a armar el plan (por ejemplo, después de responder una pregunta) sea rápido. La fecha que se muestra es la de la consulta real.

## De dónde salen las recetas
- Una base fija de recetas propia (archivo JSON), cada una con: ingredientes y cantidades por porción, electrodomésticos que necesita, alérgenos, si es fit, tiempo y paso a paso.
- Los alérgenos de cada ingrediente se marcan a lo seguro: si un producto suele tenerlo (por ejemplo soja o leche en el jamón cocido), se marca.
- Los ingredientes básicos (aceite, sal, especias) están marcados como tales en la receta.
- Trazas de gluten: las legumbres (lentejas, garbanzos) y la polenta se marcan con "trazas de gluten". No cuentan como alérgeno, pero si el usuario es alérgico al gluten se busca la versión "sin TACC" del producto: que lo diga en el nombre o, en Carrefour, que esté en su colección llamada exactamente "Sin TACC" (otras colecciones que mencionan "sin TACC", como las de promociones, no cuentan). Si el súper no la tiene, se aplica la regla de preguntarle al usuario.
- Ingredientes opcionales: un ingrediente puede ser opcional (por ejemplo el morrón). Si no está en el súper, la receta sigue sin él y se le avisa al usuario.
- Ingredientes que pueden venir secos o cocidos (por ejemplo garbanzos): si el producto elegido es seco, la receta usa la cantidad en seco y suma al principio los pasos de remojo y cocción. Se considera cocido si el nombre dice remojado, cocido, lata, tetra o frasco; si no, se toma como seco.
- Cada ingrediente tiene su propio término de búsqueda para el súper (por ejemplo "arroz largo fino" en vez de "arroz"). Con ese término se busca el producto y se aplica la regla para elegirlo.
- La IA elige y combina recetas de la base, ajusta porciones y propone reemplazos (por ejemplo, horno por freidora de aire, o un ingrediente que no le gusta).
- La IA también puede proponer recetas que no están en la base, siempre que sean razonables (comidas comunes, con ingredientes que se consiguen en el súper y que se pueden hacer con los electrodomésticos que tiene) y que entren en el presupuesto. Pasan por los mismos filtros que las recetas de la base.
- Las alergias se filtran en el código, nunca solo con la IA: una receta con un alérgeno marcado no entra al menú aunque la IA la proponga.

## De dónde salen los precios
- De las páginas de los súper elegidos.
- Primer paso: averiguar cómo consultar precios en cada uno (Carrefour, Día, Jumbo, Disco y Vea parecen usar la misma plataforma; Coto es distinta).
- Carrefour, Día, Jumbo, Disco y Vea usan VTEX y se consultan sin clave. Coto usa otra plataforma (Endeca).
- Súper principal: Carrefour, consultado con su buscador "intelligent search" (el buscador común devuelve resultados que no son el ingrediente, por ejemplo huevos de pascua al buscar "huevos").
- Segundo súper: Día, con el mismo código VTEX, para comparar precios y ofertas.
- Si se puede, los precios se consultan para la zona de Palermo (CABA). Si no se puede, se usan los precios por defecto del sitio y se avisa.
- Para cada producto se guardan el precio actual y el precio de lista, con la fecha en que se consultaron, y se muestran con esa fecha. Si el precio actual es menor que el de lista, se muestra como oferta.
- Regla para elegir producto: entre los productos que coinciden con el ingrediente, se elige el más barato por kilo (o por litro, o por unidad). Se muestran además 1 o 2 alternativas.
- Si un producto no está en el súper elegido, la app le pregunta al usuario qué hacer: buscarlo en otro súper, reemplazarlo por otro producto o sacar la receta del menú.

## Versión 1: lo mínimo que funciona
- Formulario con todas las preguntas de arriba, en una sola pantalla.
- Base de unas 30 recetas simples y baratas.
- Precios de Carrefour (principal) y Día (segundo, para comparar).
- Menú, lista de compras con total y recetas paso a paso.

## Qué NO hace todavía
- Cuentas de usuario ni guardar semanas anteriores.
- Comprar o armar el carrito en la página del súper.
- Información nutricional detallada (calorías, macros).
- App de celular (por ahora es web, que se abre igual desde el celu).
- Precios de Coto, Jumbo, Disco y Vea (Coto queda para la versión 2).

## Cómo sé que la versión 1 está terminada
Pongo un presupuesto, 5 días de cena, que tengo hornalla y microondas, que soy alérgico al maní y que no me gusta la cebolla, y me devuelve un menú sin maní ni cebolla, una lista de compras de un súper real con total menor al presupuesto, y cada receta con su paso a paso.

## Decisiones tomadas
- Nombre: Food Planner.
- La IA puede proponer recetas fuera de la base, si son razonables y entran en el presupuesto.
- Si falta un producto en el súper, se le pregunta al usuario qué hacer.
- Versión 1: Carrefour como súper principal (intelligent search) y Día como segundo. Coto en la versión 2.
- Se elige el producto más barato por kilo, litro o unidad, con 1 o 2 alternativas.
- Se guardan precio actual y precio de lista con la fecha de consulta.
- Zona de precios: Palermo (CABA), si el súper lo permite.
- Cada ingrediente de las recetas tiene un término de búsqueda propio para el súper (por ejemplo "arroz largo fino").
- En el formulario de la versión 1, Coto, Jumbo, Disco y Vea aparecen como "próximamente" y no se pueden elegir.
- Básicos: el formulario pregunta una vez, con casillas, cuáles tiene en casa; los que no tilda van a la lista de compras.
- Alérgenos marcados a lo seguro, y la app siempre muestra "revisá la etiqueta" junto a las alergias.
- Un ingrediente puede excluir palabras en la búsqueda (por ejemplo, el ajo excluye "deshidratado"). Si con eso el súper no lo tiene, se aplica la regla de preguntarle al usuario.
- Legumbres y polenta llevan "trazas de gluten": para alérgicos al gluten se busca la versión "sin TACC" y, si no hay, se pregunta.
- Un producto es "sin TACC" si lo dice el nombre o, en Carrefour, si está en la colección que se llama exactamente "Sin TACC".
- Ingredientes opcionales (como el morrón): si no están en el súper, la receta sigue sin ellos y se avisa.
- Si los garbanzos elegidos son secos, la receta usa la cantidad en seco y suma los pasos de remojo.
