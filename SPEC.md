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
- Si es alérgico a algo (gluten, lácteos, huevo, maní, frutos secos, mariscos, pescado, soja, otro).
- Si hay algo que no le gusta.
- En qué súper quiere comprar: Coto, Carrefour, Día, Jumbo, Disco o Vea (puede elegir varios).

## Qué devuelve
- El menú de la semana: qué se come cada día que eligió.
- La lista de compras, con producto, cantidad, precio y súper donde conviene, y el total.
- El total nunca pasa el presupuesto. Si no alcanza, lo dice y propone qué recortar.
- Cada receta con porciones para la cantidad de personas, ingredientes en gramos o unidades y el paso a paso.
- Si una comida rinde para dos días, lo aprovecha (cocinar una vez, comer dos).

## De dónde salen las recetas
- Una base fija de recetas propia (archivo JSON), cada una con: ingredientes y cantidades por porción, electrodomésticos que necesita, alérgenos, si es fit, tiempo y paso a paso.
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
