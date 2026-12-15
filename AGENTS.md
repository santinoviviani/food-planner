# Food Planner: instrucciones para agentes

## Antes de tocar código
- Leer `SPEC.md`. Es la fuente de verdad: si algo no está ahí, se pregunta antes de inventarlo.
- Trabajar una versión a la vez. No adelantar cosas de "Qué NO hace todavía".
- Si un cambio contradice el spec, primero se actualiza el spec y después el código.

## Stack
- Backend en Python.
- Frontend web simple (HTML, CSS y JavaScript), servido por el mismo backend.
- Recetas en `data/recetas.json`.
- IA: Gemini con el nivel gratuito de Google AI Studio por defecto (el usuario no paga una API), llamado con la biblioteca estándar. El proveedor se elige en `config_local.json` (`gemini` o `claude`). Si se llega al límite gratuito o la IA falla, la app sigue andando sin IA y avisa.
- Las claves de la IA (`gemini_api_key`, `anthropic_api_key`) van en `config_local.json`, que nunca se sube (está en `.gitignore`). En el repo va `config_local.example.json` sin claves.

## Reglas
- Las alergias se filtran en código, con tests. La IA nunca es la única barrera.
- El total de la compra nunca supera el presupuesto; si no alcanza, se avisa.
- Cantidades en gramos, mililitros o unidades. Precios en pesos argentinos, con la fecha de consulta.
- No inventar precios: si no se pudo consultar un producto, se muestra como "sin precio".
- Las recetas que proponga la IA fuera de la base pasan por los mismos filtros (alergias, electrodomésticos, cosas que no le gustan, presupuesto) que las de la base.
- Si un producto no está en el súper, nunca elegir solo: preguntarle al usuario.
- Textos de la app en español rioplatense, claros para alguien que nunca cocinó.

## Cómo probar
- Cada función de filtrado (alergias, electrodomésticos, cosas que no le gustan, presupuesto) tiene su test.
- Antes de dar algo por terminado, correr el caso de "Cómo sé que la versión 1 está terminada" del spec.

## Commits
- Mensajes cortos en español que digan qué cambió.
- No subir claves, tokens ni datos personales.
- Después de cada commit, si los tests pasan, hacer push a origin main. Si el push pide iniciar sesión, avisarle al usuario para que lo haga en el navegador.
