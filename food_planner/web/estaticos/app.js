"use strict";

const DIAS = [
  ["lunes", "Lunes"], ["martes", "Martes"], ["miercoles", "Miércoles"], ["jueves", "Jueves"],
  ["viernes", "Viernes"], ["sabado", "Sábado"], ["domingo", "Domingo"],
];
const COMIDAS = [["almuerzo", "Almuerzo"], ["cena", "Cena"]];
const GUARDADO = "food-planner-formulario";

const formulario = document.getElementById("formulario");
const resultado = document.getElementById("resultado");
const cargando = document.getElementById("cargando");
const errorFormulario = document.getElementById("error-formulario");
const enviar = document.getElementById("enviar");

// Respuestas a "falta un producto", que se acumulan entre una vuelta y otra.
let decisiones = {};
let ultimoFormulario = null;
// Último plan mostrado y, para el botón "cambiar", las recetas que ya se descartaron en cada cocción.
let ultimoResultado = null;
let descartadas = {};

// ---------------------------------------------------------------- utilidades

function el(etiqueta, atributos = {}, ...hijos) {
  const nodo = document.createElement(etiqueta);
  for (const [clave, valor] of Object.entries(atributos)) {
    if (valor === null || valor === undefined || valor === false) continue;
    if (clave === "class") nodo.className = valor;
    else if (clave.startsWith("on")) nodo.addEventListener(clave.slice(2), valor);
    else nodo.setAttribute(clave, valor === true ? "" : valor);
  }
  for (const hijo of hijos.flat()) {
    if (hijo === null || hijo === undefined || hijo === false) continue;
    nodo.append(hijo instanceof Node ? hijo : document.createTextNode(String(hijo)));
  }
  return nodo;
}

function pesos(valor) {
  return "$" + Math.round(valor).toLocaleString("es-AR");
}

function fecha(iso) {
  return new Date(iso).toLocaleString("es-AR", {
    day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

function opcion(nombre, valor, texto, { marcada = false, deshabilitada = false, extra = null } = {}) {
  return el("label", { class: "opcion" },
    el("input", { type: "checkbox", name: nombre, value: valor, checked: marcada, disabled: deshabilitada }),
    el("span", {}, texto, extra));
}

function lista(texto) {
  return texto.split(",").map((x) => x.trim()).filter(Boolean);
}

function tildados(nombre) {
  return [...formulario.querySelectorAll(`input[name="${nombre}"]:checked`)].map((x) => x.value);
}

// ---------------------------------------------------------------- formulario

async function prepararFormulario() {
  document.getElementById("dias").append(...DIAS.map(([v, t]) => opcion("dias", v, t)));
  document.getElementById("comidas").append(...COMIDAS.map(([v, t]) => opcion("comidas", v, t)));

  const respuesta = await fetch("/api/opciones");
  const opciones = await respuesta.json();
  document.getElementById("electrodomesticos").append(
    ...opciones.electrodomesticos.map((e) => opcion("electrodomesticos", e, e[0].toUpperCase() + e.slice(1))));
  document.getElementById("alergias").append(...opciones.alergias.map((a) => opcion("alergias", a.id, a.nombre)));
  document.getElementById("basicos").append(
    ...opciones.basicos.map((b) => opcion("basicos_en_casa", b, b[0].toUpperCase() + b.slice(1))));
  document.getElementById("sugerencias-favoritos").append(
    ...opciones.recetas.map((nombre) => el("option", { value: nombre })));
  if (!opciones.ia_activa) {
    formulario.recetas_ia.checked = false;
    formulario.recetas_ia.disabled = true;
    formulario.recetas_ia.closest(".opcion").classList.add("deshabilitada");
    const aviso = document.getElementById("aviso-ia");
    aviso.textContent = `La IA no está activa. ${opciones.ia_aviso || ""}`;
    aviso.hidden = false;
  }
  document.getElementById("supermercados").append(
    ...opciones.supermercados.map((s) => opcion("supermercados", s, s, { marcada: s === "Carrefour" })),
    ...opciones.proximamente.map((s) => opcion("proximamente", s, s,
      { deshabilitada: true, extra: el("span", { class: "etiqueta-pronto" }, "próximamente") })));

  for (const boton of document.querySelectorAll(".atajo")) {
    boton.addEventListener("click", () => {
      const elegidos = boton.dataset.dias.split(",");
      for (const caja of formulario.querySelectorAll('input[name="dias"]')) caja.checked = elegidos.includes(caja.value);
    });
  }
  recuperar();
}

function leerFormulario() {
  return {
    presupuesto: formulario.presupuesto.value,
    personas: formulario.personas.value,
    dias: tildados("dias"),
    comidas: tildados("comidas"),
    electrodomesticos: tildados("electrodomesticos"),
    fit: formulario.fit.checked,
    alergias: tildados("alergias"),
    otras_alergias: lista(formulario.otras_alergias.value),
    no_le_gusta: lista(formulario.no_le_gusta.value),
    favoritos: lista(formulario.favoritos.value),
    recetas_ia: formulario.recetas_ia.checked && !formulario.recetas_ia.disabled,
    basicos_en_casa: tildados("basicos_en_casa"),
    supermercados: tildados("supermercados"),
  };
}

function validar(datos) {
  if (!(Number(datos.presupuesto) > 0)) return "Poné cuánta plata tenés para la semana.";
  if (!(Number(datos.personas) >= 1)) return "Poné para cuántas personas es.";
  if (!datos.dias.length) return "Elegí al menos un día.";
  if (!datos.comidas.length) return "Elegí almuerzo, cena o las dos.";
  if (!datos.electrodomesticos.length) return "Elegí con qué cocinás (por ejemplo, hornalla).";
  if (!datos.supermercados.length) return "Elegí al menos un súper.";
  return null;
}

function guardar(datos) {
  try { localStorage.setItem(GUARDADO, JSON.stringify(datos)); } catch (e) { /* sin almacenamiento: no pasa nada */ }
}

function recuperar() {
  let datos;
  try { datos = JSON.parse(localStorage.getItem(GUARDADO)); } catch (e) { return; }
  if (!datos) return;
  formulario.presupuesto.value = datos.presupuesto || "";
  formulario.personas.value = datos.personas || 1;
  formulario.fit.checked = !!datos.fit;
  formulario.otras_alergias.value = (datos.otras_alergias || []).join(", ");
  formulario.no_le_gusta.value = (datos.no_le_gusta || []).join(", ");
  formulario.favoritos.value = (datos.favoritos || []).join(", ");
  if (!formulario.recetas_ia.disabled) formulario.recetas_ia.checked = !!datos.recetas_ia;
  for (const nombre of ["dias", "comidas", "electrodomesticos", "alergias", "basicos_en_casa", "supermercados"]) {
    const elegidos = datos[nombre] || [];
    for (const caja of formulario.querySelectorAll(`input[name="${nombre}"]`)) caja.checked = elegidos.includes(caja.value);
  }
}

function mostrarError(texto) {
  errorFormulario.textContent = texto;
  errorFormulario.hidden = false;
  errorFormulario.scrollIntoView({ behavior: "smooth", block: "center" });
}

formulario.addEventListener("submit", (evento) => {
  evento.preventDefault();
  const datos = leerFormulario();
  const problema = validar(datos);
  if (problema) return mostrarError(problema);
  errorFormulario.hidden = true;
  guardar(datos);
  decisiones = {};
  pedirPlan(datos);
});

async function pedirPlan(datos) {
  ultimoFormulario = datos;
  enviar.disabled = true;
  resultado.hidden = true;
  cargando.hidden = false;
  cargando.scrollIntoView({ behavior: "smooth", block: "center" });
  try {
    const respuesta = await fetch("/api/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ formulario: datos, decisiones }),
    });
    const cuerpo = await respuesta.json();
    if (!respuesta.ok) throw new Error(cuerpo.error || "Algo salió mal.");
    ultimoResultado = cuerpo;
    descartadas = {};
    mostrarResultado(cuerpo);
  } catch (error) {
    mostrarError(error.message === "Failed to fetch"
      ? "No pudimos conectarnos con la app. ¿Está andando el servidor?"
      : error.message);
  } finally {
    enviar.disabled = false;
    cargando.hidden = true;
  }
}

// ---------------------------------------------------------------- resultado

function mostrarResultado(r, { desplazar = true, cambiadas = [] } = {}) {
  resultado.replaceChildren(
    seccionAvisos(r),
    seccionMenu(r),
    seccionCompras(r),
    seccionPreguntas(r),
    seccionRecetas(r),
    el("div", { class: "acciones" },
      el("button", { type: "button", class: "boton-secundario", onclick: () => window.scrollTo({ top: 0, behavior: "smooth" }) },
        "Cambiar mis datos"),
      el("button", { type: "button", class: "boton-secundario", onclick: () => window.print() }, "Imprimir")),
  );
  resultado.hidden = false;
  for (const indice of cambiadas) {
    for (const fila of resultado.querySelectorAll(`.menu li[data-coccion="${indice}"]`)) fila.classList.add("recien-cambiada");
  }
  if (desplazar) resultado.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function cambiar(indice, boton) {
  const coccion = ultimoResultado.asignacion[indice];
  const clave = JSON.stringify(coccion.comidas);
  const descartar = descartadas[clave] || [];
  const aviso = document.getElementById("aviso-cambio");
  for (const b of resultado.querySelectorAll(".boton-cambiar")) b.disabled = true;
  boton.textContent = "Buscando…";
  aviso.hidden = true;
  try {
    const respuesta = await fetch("/api/cambiar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ formulario: ultimoFormulario, decisiones, asignacion: ultimoResultado.asignacion,
        indice, descartar }),
    });
    const cuerpo = await respuesta.json();
    if (!respuesta.ok) throw new Error(cuerpo.error || "Algo salió mal.");
    descartadas[clave] = [...descartar, coccion.receta_id];
    // El recorte por presupuesto (si hubo) no cambia: es el mismo plan con otra receta.
    const nuevo = { ...cuerpo, alcanza: ultimoResultado.alcanza, falta: ultimoResultado.falta,
      recortes: ultimoResultado.recortes, total_sin_recortes: ultimoResultado.total_sin_recortes };
    // El aviso de "con $X más" se calculó para el plan entero: después de cambiar a mano ya no vale.
    nuevo.avisos = nuevo.avisos.filter((a) => !a.includes("más, el plan no repite"));
    ultimoResultado = nuevo;
    const arriba = boton.getBoundingClientRect().top;
    mostrarResultado(nuevo, { desplazar: false, cambiadas: [indice] });
    const fila = resultado.querySelector(`.menu li[data-coccion="${indice}"]`);
    if (fila) window.scrollBy(0, fila.getBoundingClientRect().top - arriba);
  } catch (error) {
    for (const b of resultado.querySelectorAll(".boton-cambiar")) b.disabled = false;
    boton.textContent = "cambiar";
    aviso.textContent = error.message === "Failed to fetch"
      ? "No pudimos conectarnos con la app. ¿Está andando el servidor?" : error.message;
    aviso.hidden = false;
  }
}

function seccionAvisos(r) {
  const avisos = r.avisos.filter((a) => !(a.startsWith("Con $") && a.includes("no alcanza")));
  const items = avisos.map((a) => el("li", { class: "aviso" }, "⚠ ", a));
  if (!r.alcanza) {
    const recortes = r.recortes.map((x) =>
      el("li", {}, x.comidas.map((c) => c.texto).join(", "), `: el resto de la semana se reorganiza y ahorrás ${pesos(x.ahorro)}.`));
    items.unshift(el("li", { class: "aviso aviso-peligro" },
      el("strong", {}, `Con ${pesos(r.presupuesto)} no alcanza para toda la semana: faltan ${pesos(r.falta)}.`),
      el("p", {}, "Para entrar en el presupuesto, te proponemos sacar los últimos días:"),
      el("ul", {}, recortes),
      el("p", {}, "Abajo está el plan con ese recorte. Si preferís, cambiá el presupuesto o los días y volvé a armarlo.")));
  }
  return items.length ? el("ul", { class: "avisos" }, items) : "";
}

function seccionMenu(r) {
  const filas = r.menu.map((m) => {
    let marca;
    if (!m.receta) marca = el("span", { class: "marca marca-sin" }, "sin receta");
    else if (m.se_cocina) marca = el("span", { class: "marca" }, "se cocina");
    else marca = el("span", { class: "marca marca-sobra" }, `sobra de ${m.sobra_de}`);
    const otras = m.coccion === null ? [] : r.asignacion[m.coccion].comidas;
    const tambien = otras.length > 1 ? " (cambia las dos comidas, porque es la misma cocción)" : "";
    return el("li", { "data-coccion": m.coccion },
      el("span", { class: "cuando" }, `${m.dia_texto} · ${m.comida}`),
      el("span", { class: "que" }, m.favorita ? el("span", { class: "estrella", title: "Favorito" }, "★ ") : "",
        m.receta || "—", m.de_la_ia ? el("span", { class: "marca marca-ia", title: "Receta propuesta por la IA" }, "propuesta por la IA") : "", marca),
      m.receta ? el("button", {
        type: "button", class: "boton-cambiar", title: `Cambiar por otra receta${tambien}`,
        "aria-label": `Cambiar ${m.receta} de ${m.texto}${tambien}`,
        onclick: (e) => cambiar(m.coccion, e.currentTarget),
      }, "cambiar") : "");
  });
  return el("section", { class: "tarjeta" }, el("h2", {}, "Menú de la semana"),
    el("p", { class: "ayuda" }, "¿No te gusta alguna? Tocá \"cambiar\" y te proponemos otra que entre en la plata."),
    el("p", { class: "aviso", id: "aviso-cambio", role: "alert", hidden: true }),
    el("ul", { class: "menu" }, filas));
}

function seccionCompras(r) {
  const c = r.compras;
  const supers = c.por_super.map((s) => el("div", { class: "super" },
    el("h3", {}, el("span", {}, s.supermercado), el("span", {}, pesos(s.subtotal))),
    el("ul", { class: "productos" }, s.items.map((i) => {
      const p = i.producto;
      const id = `compra-${s.supermercado}-${i.ingrediente}`.replace(/\W+/g, "-");
      return el("li", { class: "producto" },
        el("input", { type: "checkbox", id, "aria-label": `Ya compré ${p.nombre}` }),
        el("label", { class: "detalle", for: id },
          el("div", { class: "nombre" }, `${i.paquetes} × ${p.nombre}`,
            p.en_oferta ? el("span", { class: "oferta" }, `oferta, antes ${pesos(p.precio_lista)}`) : ""),
          el("div", { class: "chico" }, `${pesos(p.precio)} c/u${p.contenido ? ` (${p.contenido}${p.por_medida ? `, sale ${p.por_medida}` : ""})` : ""} · para ${i.ingrediente}: necesitás ${i.necesitas}`),
          i.alternativas.length ? el("div", { class: "chico alternativas" }, "Si no lo encontrás: ",
            i.alternativas.map((a) => `${a.paquetes} × ${a.producto.nombre} (${pesos(a.costo)})`).join(" o ")) : ""),
        el("span", { class: "precio" }, pesos(i.costo)));
    }))));

  const productos = c.por_super.flatMap((s) => s.items.map((i) => i.producto));
  const sinZona = productos.filter((p) => !p.zona || !p.zona.startsWith("Palermo") || p.zona.includes("sin confirmar"));
  const zona = sinZona.length
    ? ` Ojo: ${sinZona.length === productos.length ? "no" : `para ${sinZona.length} de los productos no`} pudimos confirmar el precio de la zona de Palermo, así que se muestra el precio por defecto de la página del súper.`
    : ", para Palermo (CABA).";
  const fechaPrecios = c.fecha_desde
    ? `Precios consultados el ${fecha(c.fecha_desde)}${c.fecha_hasta && fecha(c.fecha_hasta) !== fecha(c.fecha_desde) ? ` al ${fecha(c.fecha_hasta)}` : ""}${sinZona.length ? "." : ""}${zona}`
    : "";
  return el("section", { class: "tarjeta" },
    el("h2", {}, "Lista de compras"),
    c.por_super.length ? supers : el("p", {}, "No hay nada para comprar."),
    c.ya_tenes.length ? el("p", { class: "ayuda" }, `Ya tenés en casa: ${c.ya_tenes.join(", ")}.`) : "",
    el("div", { class: "total" },
      el("span", {}, "Total"),
      el("span", {}, pesos(c.total), " ", el("small", {}, `de ${pesos(r.presupuesto)} · te sobran ${pesos(c.sobra)}`))),
    c.aviso ? el("p", { class: "aviso" }, c.aviso) : "",
    fechaPrecios ? el("p", { class: "ayuda" }, fechaPrecios) : "");
}

function seccionPreguntas(r) {
  if (!r.faltantes.length) return "";
  const tarjetas = r.faltantes.map((f) => {
    const nombre = `decision-${f.receta_id}`;
    const actual = decisiones[f.receta_id];
    const respuestas = [];
    if (f.otro_super.length) {
      respuestas.push(el("label", { class: "respuesta" },
        el("input", { type: "radio", name: nombre, value: "otro_super", checked: actual?.accion === "otro_super" }),
        `Buscarlo en ${f.otro_super.join(" y ")}`));
    }
    const conReemplazo = f.faltan.every((x) => x.reemplazos.length);
    if (conReemplazo) {
      respuestas.push(el("div", { class: "respuesta" },
        el("input", { type: "radio", name: nombre, value: "reemplazar", id: `${nombre}-reemplazar`,
          checked: actual?.accion === "reemplazar" }),
        el("label", { for: `${nombre}-reemplazar` }, "Reemplazarlo por:"),
        ...f.faltan.map((x) => el("select", {
          "data-ingrediente": x.ingrediente, "aria-label": `Reemplazo para ${x.ingrediente}`,
          onchange: (e) => { e.target.closest(".pregunta").querySelector('input[value="reemplazar"]').checked = true; },
        }, el("option", { value: "" }, f.faltan.length > 1 ? `(${x.ingrediente}) elegí…` : "elegí…"),
          x.reemplazos.map((o) => el("option", { value: o, selected: actual?.reemplazos?.[x.ingrediente] === o }, o))))));
    }
    respuestas.push(el("label", { class: "respuesta" },
      el("input", { type: "radio", name: nombre, value: "sacar", checked: actual?.accion === "sacar" }),
      "Sacar la receta"));

    return el("div", { class: "tarjeta pregunta", "data-receta": f.receta_id },
      el("h3", {}, f.receta),
      el("p", {}, "Falta: ", f.faltan.map((x) => `${x.ingrediente} (${x.motivo})`).join("; ")),
      el("fieldset", {}, el("legend", {}, "¿Qué hacemos?"), respuestas));
  });

  const error = el("p", { class: "error", role: "alert", hidden: true });
  return el("section", {},
    el("h2", {}, "Recetas que no entraron porque falta algo"),
    el("p", { class: "ayuda" }, "Si respondés, volvemos a armar el plan. La receta puede entrar al menú si es de las más baratas."),
    tarjetas, error,
    el("button", { type: "button", class: "boton-principal", onclick: () => responderPreguntas(error) },
      "Volver a armar con estas respuestas"));
}

function responderPreguntas(error) {
  const nuevas = { ...decisiones };
  for (const tarjeta of resultado.querySelectorAll(".pregunta")) {
    const id = tarjeta.dataset.receta;
    const elegida = tarjeta.querySelector("input[type=radio]:checked");
    if (!elegida) continue;
    if (elegida.value === "reemplazar") {
      const reemplazos = {};
      for (const select of tarjeta.querySelectorAll("select")) {
        if (!select.value) {
          error.textContent = `Elegí el reemplazo para ${select.dataset.ingrediente}.`;
          error.hidden = false;
          return;
        }
        reemplazos[select.dataset.ingrediente] = select.value;
      }
      nuevas[id] = { accion: "reemplazar", reemplazos };
    } else {
      nuevas[id] = { accion: elegida.value };
    }
  }
  if (Object.keys(nuevas).length === Object.keys(decisiones).length) {
    error.textContent = "Elegí qué hacer con al menos una receta.";
    error.hidden = false;
    return;
  }
  decisiones = nuevas;
  pedirPlan(ultimoFormulario);
}

function seccionRecetas(r) {
  if (!r.recetas.length) return "";
  const tarjetas = r.recetas.map((c, n) => el("details", { class: "tarjeta receta", open: n === 0 },
    el("summary", {},
      el("span", { class: "titulo" }, el("span", {}, c.favorita ? "★ " : "", c.nombre)),
      c.de_la_ia ? el("span", { class: "marca marca-ia" }, "receta propuesta por la IA") : "",
      el("span", { class: "chico" },
        `${c.porciones} ${c.porciones === 1 ? "porción" : "porciones"} · ${c.tiempo_minutos} minutos · ${c.electrodomesticos.join(", ")}`),
      el("span", { class: "chico" }, `Para: ${c.comidas.map((x) => x.texto).join(", ")}`)),
    el("div", { class: "cuerpo" },
      c.descripcion ? el("p", {}, c.descripcion) : "",
      c.avisos.length ? el("ul", { class: "avisos" }, c.avisos.map((a) => el("li", { class: "aviso" }, a))) : "",
      el("h3", {}, "Ingredientes"),
      el("ul", { class: "ingredientes" }, c.ingredientes.map((i) => el("li", {},
        `${i.nombre}: ${i.cantidad}`, i.por_porcion ? ` (por porción: ${i.por_porcion})` : "", i.opcional ? " — opcional" : ""))),
      el("h3", {}, "Paso a paso"),
      c.de_la_ia || c.pasos_de_la_ia ? el("p", { class: "ayuda" },
        c.de_la_ia ? "Esta receta la escribió la IA. Las cantidades y los productos los revisa la app, pero leé los pasos antes de empezar."
          : "La IA ajustó estos pasos por el reemplazo.") : "",
      el("ol", { class: "pasos" }, c.pasos.map((p) => el("li", {}, p))))));
  return el("section", {}, el("h2", {}, "Recetas"), tarjetas);
}

prepararFormulario().catch(() => mostrarError("No pudimos cargar el formulario. ¿Está andando el servidor?"));
