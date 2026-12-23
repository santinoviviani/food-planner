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
- Sus comidas o recetas favoritas, en texto libre (por ejemplo, "milanesa").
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
   - Lo que no le gusta: puede ser un ingrediente o un plato. Si es un ingrediente obligatorio, la receta no entra; si es opcional, se saca y se avisa. Si el nombre del plato lo menciona ("sopa" en "Sopa de verduras"), la receta no entra. Lo mismo vale para las alergias escritas en "otro".
   - "El choclo y la sopa" se entiende como dos cosas, sin necesidad de comas. Si algo no coincide con ninguna receta, se avisa por si está mal escrito.
   - Fit: si quiere comida fit, solo entran recetas fit.
   - Si a la receta le falta en el súper un producto obligatorio, no se elige sola: queda en una lista de "recetas con faltantes" para preguntarle al usuario.
3. Cocinar una vez, comer dos: cada vez que se cocina, lo que sobra se come en la misma comida (almuerzo o cena) del siguiente día elegido, si la receta aguanta en la heladera los días que hay entre las dos (`dias_heladera`). Las sobras nunca se comen el mismo día. Máximo dos comidas por vez.
4. El mismo día, almuerzo y cena nunca son la misma receta, ni cocinada ni de lo que sobró.
5. Elección de recetas: el presupuesto es un tope, no un objetivo de gastar lo mínimo.
   - Primero se arma el plan más barato posible (las recetas más baratas por porción, sin repetir mientras haya otras).
   - Si sobra plata, se mejora: se cambian recetas de a una, quedándose siempre con el mejor cambio, mientras el total siga dentro del presupuesto.
   - Como cambiar de a una se puede trabar (a veces hace falta cambiar varias recetas juntas para mejorar), después se prueban cambios de 2, 3 o 4 recetas a la vez elegidas al azar, y desde cada uno se vuelve a mejorar de a una. Se queda con el mejor plan encontrado. La búsqueda tiene un tope de intentos y de tiempo (unos 2 segundos), y con los mismos datos y precios da siempre el mismo resultado (salvo que se corte por tiempo, en una computadora muy lenta).
   - Un plan es mejor que otro, en este orden: (a) incluye más favoritos; (b) tiene menos comidas con recetas de popularidad 1 (la popularidad funciona como filtro: entre recetas de popularidad 2 y 3 no se ordena por popularidad, sino por variedad); (c) tiene más variedad de proteínas y guarniciones (ver abajo); (d) tiene más recetas distintas; (e) tiene comidas más completas (suma del nivel de cada receta por cada comida que cubre); (f) tiene recetas más populares (la de popularidad 3 le gana a la de 2 solo si en todo lo anterior empatan); (g) es más barato.
   - Variedad: cada receta tiene una proteína (vaca, pollo, cerdo, pescado, huevo, legumbre, embutido o ninguna) y una guarnición (puré, arroz, ensalada, fideos, verduras, papas o ninguna). Se cuentan las comidas de la semana con cada proteína y cada guarnición (un plato que rinde para dos cuenta dos veces). Si se puede, ninguna proteína ni guarnición pasa de 2 comidas por semana: primero se elige el plan que menos se pasa de ese límite (sumando lo que se pasa cada una) y, entre los que empatan, el que tiene más proteínas y guarniciones distintas. "Ninguna" no cuenta para el límite.
   - Si por la plata el plan se pasa del límite de variedad, la app calcula el plan más barato que no se pasa (con los mismos favoritos y sin sumar recetas de popularidad 1) y avisa cuánto más haría falta: "Con $X más, el plan no repite ninguna proteína ni guarnición más de 2 veces por semana". $X se redondea para arriba a miles. No se avisa si ni con más plata se puede (por ejemplo, porque hay pocas recetas que cumplan los filtros) ni si ya no alcanza para toda la semana.
   - Las recetas de popularidad 1 (poco comunes, como la hamburguesa de lentejas) solo aparecen si no hay otra opción: si no alcanza la plata para otra, o si no hay otra receta que se pueda hacer en esa comida. Si el usuario pidió comida fit, las recetas fit de popularidad 1 cuentan como popularidad 2.
   - Así, con más plata el plan tiene más favoritos, más variedad y recetas más completas (con carne, pollo o pescado), y con poca plata se parece al más barato.
   - Una misma receta se cocina como máximo 2 veces por semana, también cuando no alcanza la plata. Si no hay suficientes recetas distintas, las comidas que faltan quedan sin receta y se avisa.
6. Favoritos: el usuario escribe comidas o recetas que le gustan (por ejemplo, "milanesa" o "pollo"). Una receta es favorita si su nombre o alguno de sus ingredientes lo menciona (sin importar plural ni tildes). Los favoritos pasan por los mismos filtros que cualquier receta (alergias, electrodomésticos, lo que no le gusta, fit, presupuesto) y el plan incluye cada favorito al menos una vez si entra. Si alguno no entra, se avisa por qué: no hay recetas con eso, no pasa los filtros, le falta un producto en el súper o no entra en el presupuesto.
7. Porciones: personas × comidas que cubre. Si la receta se hace por tanda (por ejemplo una tarta de 4), se redondea para arriba a tandas enteras.
8. Lista de compras:
   - Se suman las cantidades de cada ingrediente en todo el menú.
   - Los básicos que el usuario tildó como que tiene no se compran.
   - Se compran paquetes enteros. Entre los productos que coinciden con el ingrediente, se compra el que cuesta menos en total para la cantidad que hace falta (así no se compra un maple de 30 huevos si hacen falta 4). En la lista figura el súper de cada producto.
   - Por defecto, todo se compra en un solo súper: el que sale más barato en total. La compra se divide entre súper solo si así se ahorran más de $3.000. Si no se divide y dividir igual ahorraría algo, se muestra "si también vas a <súper> ahorrás $X". Si ningún súper tiene todo, se divide.
9. Presupuesto: si el total pasa el presupuesto, primero se prueba cambiar recetas por otras más baratas. Si igual no alcanza, se dice cuánto falta y se proponen recortes: sacar comidas desde el final de la semana, de a una, y armar el plan más barato posible para las que quedan, hasta entrar en el presupuesto. Nunca quedan huecos en el medio de la semana. El plan que se muestra siempre entra en el presupuesto; el usuario decide si acepta los recortes.
10. Si el usuario tiene alguna alergia, el plan muestra "revisá la etiqueta".
11. Respuestas cuando falta un producto: la app muestra cada receta que no entró por un faltante y pregunta qué hacer. Con las respuestas se vuelve a armar el plan:
   - Buscarlo en el otro súper: se suma el otro súper de la versión 1 a la búsqueda (solo aparece si el usuario no los eligió a los dos).
   - Reemplazarlo: el usuario elige el reemplazo de una lista de ingredientes de la base que se miden igual (gramos, mililitros o unidades), que en la base se usan en cantidades parecidas (entre un tercio y el triple; así no se ofrece cambiar papa por ajo) y que pasan sus filtros de alergias y lo que no le gusta. Se usa la misma cantidad y la receta suma al principio "donde diga X, usá Y".
   - Sacar la receta: la receta no se vuelve a proponer.
   La receta con el faltante resuelto puede entrar al menú como cualquier otra (si es de las más baratas).

## Interfaz web (versión 1)
- Un servidor en Python, solo con la biblioteca estándar, sirve una página y una API en la misma computadora.
- No se pueden abrir dos copias en el mismo puerto: la segunda avisa y no arranca (en Windows, si no, contestaría la más vieja).
- Una sola pantalla con el formulario: presupuesto, días, comidas, personas, electrodomésticos, fit, alergias (con "otro"), lo que no le gusta, favoritos, básicos que tiene en casa (casillas) y súper. Coto, Jumbo, Disco y Vea aparecen como "próximamente", sin poder elegirse.
- Al enviar, muestra: los avisos (también si algún favorito no entró) ("revisá la etiqueta", si no alcanza, y cuánto más haría falta para no repetir proteína ni guarnición), el menú de la semana (con los favoritos marcados), la lista de compras por súper con el total y la fecha de los precios, las preguntas por los productos que faltan y cada receta con su paso a paso.
- Se tiene que ver bien en el celular.
- En el menú, cada comida tiene un botón "cambiar". Reemplaza la receta de esa cocción (las dos comidas, si es una que rinde para dos) por otra receta válida que entre en el presupuesto, sin volver a llenar el formulario, y actualiza la lista de compras y el total.
  - Válida quiere decir que pasa los mismos filtros (alergias, electrodomésticos, lo que no le gusta, fit, productos en el súper), que aguanta en la heladera hasta la segunda comida, que no pasa de 2 veces por semana y que no se repite en el mismo día.
  - Entre las válidas se elige la mejor según el orden del punto 5. Si se toca "cambiar" otra vez en la misma comida, no vuelve a salir una que ya se descartó.
  - Las demás comidas no cambian. Si no hay otra receta que entre, se avisa y la comida queda como estaba.
- Los precios consultados se guardan en memoria una hora, para que volver a armar el plan (por ejemplo, después de responder una pregunta) sea rápido. La fecha que se muestra es la de la consulta real.

## De dónde salen las recetas
- Una base fija de recetas propia (archivo JSON), cada una con: ingredientes y cantidades por porción, electrodomésticos que necesita, alérgenos, si es fit, tiempo y paso a paso.
- Los alérgenos de cada ingrediente se marcan a lo seguro: si un producto suele tenerlo (por ejemplo soja o leche en el jamón cocido), se marca.
- Los ingredientes básicos (aceite, sal, especias) están marcados como tales en la receta.
- Cada receta tiene un nivel, que dice qué tan completa es la comida: 1 = simple (pasta, arroz, papa o verduras con poco más); 2 = con proteína (huevo, legumbres, atún, salchichas, jamón o carne picada); 3 = plato completo con carne, pollo o pescado y guarnición. Se usa para mejorar el plan cuando sobra plata.
- La base tiene recetas baratas, de precio medio y de precio alto (con carne, pollo y pescado), para que con más plata el plan pueda mejorar.
- La base tiene unas 100 recetas y prioriza los platos comunes en una casa argentina: milanesa con puré, fideos con tuco, ñoquis, pollo al horno con papas, tartas, empanadas al horno, pastel de papa, canelones, zapallitos rellenos, arroz con pollo, revuelto gramajo, wok, pizza casera y guisos. Tiene variedad de proteínas (vaca, pollo, cerdo, pescado, huevo, legumbres), opciones para cada electrodoméstico y opciones para cada alergia común (sin gluten, sin lácteos, sin huevo, sin pescado, sin soja, sin maní ni frutos secos).
- Cada receta tiene una popularidad de 1 a 3: 3 = clásico de casa argentina (milanesa con puré, fideos con tuco, tarta de jamón y queso); 2 = común; 1 = poco común (hamburguesa de lentejas, budín de zapallitos al microondas).
- Cada receta tiene una guarnición: puré, arroz, ensalada, fideos (también ñoquis y ravioles), verduras, papas (al horno o fritas) o ninguna (tartas, empanadas, pizzas, guisos, sopas y tortillas, que son un plato solo). La proteína sale de sus ingredientes (por ejemplo, carne picada o bife: vaca; jamón, salchichas o chorizo: embutido).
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
- Un producto coincide si su nombre empieza con lo que se busca, o con alguno de los otros nombres con que se vende (`tambien` en `data/recetas.json`; por ejemplo, "lomito de atún al natural" para atún al natural).
- En la lista de compras cada producto muestra el tamaño del envase y cuánto sale el litro, el kilo o la unidad.
- No se cuentan las promociones que piden llevar varias unidades (3x2) o pagar con una tarjeta del súper, así que en la caja o en la app del súper puede salir menos.
- Si un producto no está en el súper elegido, la app le pregunta al usuario qué hacer: buscarlo en otro súper, reemplazarlo por otro producto o sacar la receta del menú.

## Versión 1: lo mínimo que funciona
Estado: terminada (15/12/2026). Se probó el caso de "Cómo sé que la versión 1 está terminada" con precios reales de Carrefour y Día.

- Formulario con todas las preguntas de arriba, en una sola pantalla.
- Base de unas 100 recetas simples, priorizando platos comunes en una casa argentina: baratas, de precio medio y de precio alto.
- Botón "cambiar" en cada comida del menú.
- Favoritos, y un plan que mejora cuando sobra plata.
- Precios de Carrefour (principal) y Día (segundo, para comparar).
- Menú, lista de compras con total y recetas paso a paso.

## Qué NO hace todavía
- IA: la versión 1 arma el plan sin IA. Lo que la sección de recetas dice de la IA (proponer recetas fuera de la base y ajustar reemplazos) es la parte 1 de la versión 2 (Gemini por defecto).
- Cuentas de usuario ni guardar semanas anteriores.
- Comprar o armar el carrito en la página del súper.
- Información nutricional detallada (calorías, macros).
- App de celular (por ahora es web, que se abre igual desde el celu).
- Precios de Coto, Jumbo, Disco y Vea (versión 2, parte 4).
- Lista del nutricionista (versión 2, parte 2) y precios de carnicería y verdulería (versión 2, parte 3).

## Versión 2
Estado: diseño cerrado. Parte 1 terminada (23/12/2026), probada con una clave real de Gemini: en el caso de $40.000 (almuerzo y cena) con "croquetas" de favorito entró una receta de la IA (escrita por el modelo de respaldo) y cumplió los filtros y el presupuesto. Sin ese favorito, con los precios de ese día el plan ya tenía variedad y no hizo falta la IA. Se hace en este orden, una parte a la vez, y cada parte se da por terminada con su prueba antes de empezar la siguiente. Las preguntas marcadas con **Decidido** las contestó el usuario el 15/12/2026: aceptó todas las propuestas.

### Parte 1: IA (Gemini por defecto, con su nivel gratuito)
- Para qué se usa:
  - Proponer recetas que no están en la base cuando aportan algo al plan (más variedad, un favorito que la base no tiene o recetas para lo que el usuario puede cocinar).
  - Ajustar los reemplazos cuando falta un producto o hay algo que no le gusta: en vez de "usá Y donde dice X", la IA reescribe los pasos y las cantidades de la receta con el reemplazo.
- La IA nunca decide sola lo que importa: el plan se sigue armando en código (punto 5 de "Cómo se arma el plan"). Las recetas de la IA entran como candidatas más y compiten con las de la base con el mismo puntaje.
- Recetas de la IA:
  - Tienen que ser razonables: comidas comunes en una casa argentina, con ingredientes que se consiguen en el súper y hechas solo con los electrodomésticos que tiene el usuario.
  - Vienen en el mismo formato que `data/recetas.json` (ingredientes con cantidades por porción en gramos, mililitros o unidades, electrodomésticos, si es fit, días de heladera, nivel, popularidad, guarnición y paso a paso para alguien que nunca cocinó). El código revisa el formato y descarta la receta que no lo cumpla.
  - Pasan por los mismos filtros, en código, que las de la base: alergias, electrodomésticos, lo que no le gusta, fit y presupuesto. Los precios salen del súper como siempre, nunca de la IA.
  - Los alérgenos no los decide la IA: cada ingrediente de una receta de la IA tiene que ser uno de los que ya están en la base (con sus alérgenos marcados a lo seguro y su término de búsqueda). Si la IA usa un ingrediente que no existe en la base, la receta se descarta.
  - El código también lee el nombre, la descripción y los pasos: si nombran un electrodoméstico que la receta no declara (por ejemplo, "al horno" en una receta de hornalla) o un ingrediente que el usuario no puede o no quiere comer, la receta se descarta. El microondas no cuenta, porque se nombra para recalentar. Los pasos reescritos por un reemplazo tampoco pueden sumar electrodomésticos ni ingredientes que la receta no tenía: si pasa, queda el "donde diga X, usá Y".
  - En el menú y en la receta se marcan como "receta propuesta por la IA".
- Si no hay clave, se llega al límite gratuito o la IA no responde, la app sigue andando sin IA: el plan se arma solo con las recetas de la base y se avisa por qué. Si falla al reescribir un reemplazo, queda el "donde diga X, usá Y" y la receta lo avisa. Cuando se llega al límite no se guarda nada, así que cuando se renueva se vuelve a probar.
- Si Gemini está saturado (error 500, 502, 503 o 504, algo común en el nivel gratuito), o si no contesta en 60 segundos, la app usa un modelo de respaldo más liviano, `gemini-3.5-flash-lite` (decidido el 23/12/2026). Si está saturado, prueba el modelo principal 2 veces (con 2 segundos de espera) y después el de respaldo 2 veces (con 5 segundos de espera); si no contesta a tiempo, pasa directo al respaldo. Si el respaldo también falla, arma el plan sin IA y avisa. Si el modelo principal llegó a su límite gratuito (429), también se pasa directo al respaldo, porque el límite es de cada modelo (el 23/12/2026, `gemini-4-hydrogen` tenía 20 pedidos por día). El aviso de límite sale solo si el respaldo también falla.
- La clave va en `config_local.json`, que nunca se sube (está en `.gitignore`). En el repo está `config_local.example.json` con los campos vacíos.
- **Proveedor (decidido el 15/12/2026, reemplaza lo anterior):** el usuario no va a pagar una API.
  - Por defecto se usa Gemini con el nivel gratuito de Google AI Studio (sin tarjeta), con la clave en `gemini_api_key`.
  - El proveedor se elige en `config_local.json` (`"proveedor": "gemini"` o `"claude"`), sin tocar código. Claude sigue disponible con `anthropic_api_key`, y para usarlo hay que instalar el paquete `anthropic`.
  - Gemini se llama con la biblioteca estándar (endpoint `generateContent` con salida JSON y un esquema fijo), así que la app no tiene dependencias.
  - Modelo por defecto: `gemini-4-hydrogen`, que Google recomienda para proyectos nuevos y está en el nivel gratuito. Se puede cambiar en `"modelo"`.
  - El nivel gratuito tiene límites de pedidos por minuto y por día (el diario se renueva a la medianoche de California). Además, Google puede usar lo que se le manda para mejorar sus productos: la app solo le manda los ingredientes posibles con sus precios, los electrodomésticos, las comidas, la cantidad de personas, el presupuesto por porción, los nombres de las recetas y los favoritos que faltan. No le manda nombres ni datos personales, ni las alergias escritas (los ingredientes prohibidos directamente no se le ofrecen).
- **Decidido (1a), reemplazado:** se iba a usar el paquete oficial `anthropic` como única dependencia. Con Gemini por defecto ya no hace falta.
- **Decidido (1b), reemplazado:** el modelo iba a ser Claude Opus 5.5. Ahora es `gemini-4-hydrogen` por defecto, y se cambia en `config_local.json`.
- **Decidido (1c):** cuándo pide recetas a la IA.
  - Se decidió: con una casilla en el formulario, "sumar recetas nuevas propuestas por la IA", que viene destildada, y solo si el plan no llega al límite de variedad o falta un favorito.
  - La otra opción es pedirlas siempre que haya clave.
- **Decidido (1d):** cuántas recetas de la IA como máximo por plan. Se decidió: 2.
- **Decidido (1e):** si las recetas de la IA que el usuario cocinó se guardan para la próxima.
  - Se decidió: no en la versión 2. Guardarlas obliga a revisar la base a mano y a tener cuentas o archivos por usuario.
- **Decidido (1f):** si la IA puede usar ingredientes nuevos.
  - Se decidió: no, solo los de la base, porque los alérgenos de un ingrediente nuevo los tendría que decidir la IA.
  - Si se permiten, alguien tiene que revisarlos y sumarlos a la base antes de usarlos.
- Cómo sé que está terminada:
  - Sin clave en `config_local.json`, el caso de la versión 1 da el mismo resultado que hoy, y la casilla de la IA aparece apagada con el aviso de que la IA no está activa y cómo activarla.
  - Con clave y la casilla tildada, el caso de la versión 1 con $40.000 (almuerzo y cena) muestra al menos una receta marcada como de la IA, sin maní ni cebolla, hecha con hornalla o microondas, dentro del presupuesto y con su paso a paso.
  - Con un test que simula la API (sin llamarla de verdad): una receta de la IA con maní, con horno (si no lo tiene), con un ingrediente que no está en la base o con el formato roto no entra nunca al menú.
  - Si falta un producto y se elige "reemplazarlo", la receta muestra los pasos reescritos con el reemplazo, y el reemplazo pasa los filtros de alergias.
  - La clave no aparece en el repo ni en ningún mensaje de la app (en Gemini va en un encabezado, nunca en la dirección).
  - Si se llega al límite gratuito, el plan se arma igual sin IA y avisa que se llegó al límite y cuándo se renueva.

### Parte 2: lista del nutricionista
- El usuario pega en un campo de texto libre lo que le indicó su nutricionista (por ejemplo: "carne magra 3 veces por semana, sin frituras, verdura en todas las comidas").
- La IA la convierte en reglas con un formato fijo, que el código sabe aplicar:
  - incluir algo un mínimo de veces por semana (una proteína, una guarnición o un ingrediente);
  - incluir algo como máximo cierta cantidad de veces;
  - evitar algo siempre (un ingrediente, una proteína, una forma de cocinar como la fritura);
  - incluir algo en todas las comidas.
- Antes de usarlas, la app muestra las reglas en español claro ("Carne de vaca: al menos 3 comidas por semana") y el usuario las confirma, las corrige o las borra una por una. Sin confirmar, no se usan.
- Lo que la IA no puede convertir en regla (por ejemplo "comer despacio") se muestra como "esto no lo podemos aplicar al plan", sin inventar una regla.
- Las reglas confirmadas se aplican en código, como los demás filtros:
  - las de "evitar" son un filtro;
  - las de "mínimo", "máximo" y "en todas las comidas" pesan en el puntaje justo después de los favoritos.
  - Las alergias se siguen filtrando en código, nunca solo con la IA.
- Si una regla no se puede cumplir (no alcanza la plata o no hay recetas), el plan se arma igual y se avisa cuál regla no se cumplió y por qué.
- Para aplicar reglas como "sin frituras" o "carne magra", las recetas suman datos: cómo se cocina (frito, horno, plancha, hervido, guiso, crudo) y si la proteína es magra. Se cargan en toda la base, con tests, como la guarnición.
- **Decidido (2a):** si la lista y las reglas confirmadas se guardan para la semana siguiente.
  - Se decidió: sí, en un archivo local que no se sube (`data/nutricionista.json`), porque es un dato de salud personal.
- **Decidido (2b):** dónde pesan las reglas del nutricionista frente a los favoritos.
  - Se decidió: antes que los favoritos, porque es una indicación de salud.
- **Decidido (2c):** si el usuario puede escribir reglas a mano sin pasar por la IA.
  - Se decidió: sí, porque la pantalla de confirmación ya permite editarlas.
- Cómo sé que está terminada:
  - Pego "carne magra 3 veces por semana, sin frituras, verdura en todas las comidas", veo las tres reglas en español claro, las confirmo y el plan de 5 cenas con $40.000:
    - tiene 3 comidas con carne magra;
    - no tiene ninguna receta frita;
    - tiene verdura en cada comida; si no alcanza la plata para eso, avisa.
  - Si no confirmo, el plan es igual al de la versión 1.
  - Un texto que no es una indicación ("comer despacio") no genera reglas y se avisa.
  - Tests de cada tipo de regla con recetas de prueba, sin llamar a la API.

### Parte 3: carnicería y verdulería
- En una sección aparte del formulario, el usuario carga los precios de su carnicería y su verdulería: lugar, producto, precio por kilo o por unidad, y fecha. La fecha viene con el día de hoy y se puede cambiar.
- Cada producto cargado se asocia a un ingrediente de la base (por ejemplo "nalga" → carne para milanesa), eligiéndolo de una lista. Así no se adivina qué es cada cosa.
- Al armar la lista de compras, cada ingrediente se compra donde sale menos para la cantidad que hace falta: súper, carnicería o verdulería. En la carnicería y la verdulería se compra por peso, la cantidad justa, sin paquetes enteros.
- Si un precio cargado tiene más de 2 semanas, se avisa ("el precio de la nalga es del 1/3: actualizalo") y se le pide que lo actualice.
- La lista de compras se divide por lugar (cada súper, la carnicería y la verdulería), con el subtotal de cada uno y el total.
- Los precios cargados se guardan en un archivo local (`data/precios_locales.json`) que no se sube.
- **Decidido (3a):** qué pasa con un precio de más de 2 semanas.
  - Se decidió: se usa igual, con el aviso, porque es mejor que no tener precio.
  - La otra opción es no usarlo hasta que se actualice.
- **Decidido (3b):** cuándo conviene sumar la carnicería o la verdulería.
  - Se decidió: la misma regla que entre súper, es decir solo si ahorra más de $3.000. Así no te manda a tres lugares por $200.
- **Decidido (3c):** si se puede cargar más de una carnicería o verdulería. Se decidió: una de cada una en la versión 2.
- Cómo sé que está terminada:
  - Cargo la nalga a un precio más barato que el súper y el tomate a uno más caro. El plan con milanesas:
    - compra la carne en la carnicería y el tomate en el súper;
    - muestra la lista dividida por lugar con los subtotales;
    - el total sigue sin pasar el presupuesto.
  - Si la fecha de la nalga es de hace 15 días, aparece el aviso para actualizarla.
  - Si no cargo nada, el plan es igual al de la versión 1.
  - Tests de la comparación de precios, la regla de los $3.000 y el aviso de más de 2 semanas.

### Parte 4: Jumbo, Disco y Vea, y Coto al final
- Jumbo, Disco y Vea usan VTEX, como Carrefour y Día: se suman con el mismo código, con sus términos de búsqueda y la zona de Palermo (CP 1425). En el formulario dejan de aparecer como "próximamente".
- Como antes, se prueban los términos de búsqueda de todos los ingredientes en cada súper nuevo. Si algún súper necesita palabras para excluir distintas, se agregan sin romper los otros.
- La regla de comprar en un solo súper salvo que dividir ahorre más de $3.000 sigue igual con más súper.
- Coto va al final: usa otra plataforma (Endeca). Primero se averigua si se puede consultar sin clave. Si no se puede, sigue como "próximamente" y se avisa.
- **Decidido (4a):** en cuántos lugares como máximo se puede dividir la compra.
  - Se decidió: 2 súper, más la carnicería y la verdulería si se cargaron. Con 6 súper, dividir en 4 nunca es práctico.
- **Decidido (4b):** qué súper vienen tildados en el formulario. Se decidió: los mismos que la última vez, o Carrefour y Día la primera vez.
- Cómo sé que está terminada:
  - El caso de la versión 1 con Jumbo, Disco y Vea tildados (además de Carrefour y Día) devuelve precios reales de cada uno, con fecha y zona, y elige el más barato o divide entre 2 si ahorra más de $3.000.
  - Todos los ingredientes de la base se encuentran en al menos uno de los cinco súper.
  - Coto: o devuelve precios reales con fecha en el mismo caso, o queda como "próximamente" con una nota en este SPEC de por qué no se pudo.
  - Tests de cada súper nuevo con respuestas guardadas, sin internet.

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
- La compra va a un solo súper salvo que dividir ahorre más de $3.000; una receta se cocina como máximo 2 veces por semana; los recortes sacan los últimos días.
- El mismo día, almuerzo y cena nunca son la misma receta; las sobras se comen en la misma comida del siguiente día elegido.
- El presupuesto es un tope: si sobra plata, el plan mejora (favoritos, variedad, recetas más completas). Cada receta tiene un nivel de 1 a 3.
- Favoritos en texto libre: el plan los incluye si pasan los filtros y entran en el presupuesto; si no, avisa por qué.
- Base de unas 100 recetas con platos comunes de casa argentina. Cada receta tiene popularidad (1 a 3): funciona como filtro (las de popularidad 1 solo aparecen si no hay otra opción o si el usuario pidió fit), y entre las de 2 y 3 se ordena por variedad.
- Variedad por proteína y guarnición: si se puede, ninguna proteína ni guarnición más de 2 comidas por semana. A las guarniciones de la lista (puré, arroz, ensalada, fideos, verduras) se sumó "papas" (al horno o fritas) y "ninguna" para los platos solos.
- Si la plata no alcanza para la variedad, se avisa cuánto más haría falta ("Con $X más, el plan no repite ninguna proteína ni guarnición"). La búsqueda prueba también cambios de varias recetas a la vez, con tope de unos 2 segundos.
- Botón "cambiar" en cada comida del menú: otra receta válida que entre en el presupuesto, sin volver a llenar el formulario.
- Versión 2, en este orden: (1) IA para recetas fuera de la base y reemplazos: Gemini con su nivel gratuito por defecto, con el proveedor y la clave en `config_local.json`; (2) lista del nutricionista convertida en reglas que el usuario confirma; (3) carnicería y verdulería con precios cargados por el usuario, aviso si tienen más de 2 semanas y lista dividida por lugar; (4) Jumbo, Disco y Vea con VTEX, y Coto al final.
