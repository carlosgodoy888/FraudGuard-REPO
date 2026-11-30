// Lo común a todas las páginas: hablar con el servidor, la cabecera con los días, los dibujos de los patrones
// y los formatos.
const FG = {
  sesion: null,

  async pedir(metodo, ruta, cuerpo) {
    const opciones = { method: metodo, headers: {} };
    if (cuerpo !== undefined) {
      opciones.headers["Content-Type"] = "application/json";
      opciones.body = JSON.stringify(cuerpo);
    }
    const r = await fetch(ruta, opciones);
    if (r.status === 401 && !ruta.startsWith("/api/sesion")) {
      location.href = "/index.html";
      throw new Error("Sin sesión");
    }
    const datos = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(datos.detail || "Algo ha fallado");
    return datos;
  },
  get: (ruta) => FG.pedir("GET", ruta),
  post: (ruta, cuerpo) => FG.pedir("POST", ruta, cuerpo || {}),
  put: (ruta, cuerpo) => FG.pedir("PUT", ruta, cuerpo || {}),

  // ---------- Formatos, iguales que los del servidor ----------
  numero(n, decimales = 0) {
    const [entero, resto] = Math.abs(n).toFixed(decimales).split(".");
    return (n < 0 ? "-" : "") + entero.replace(/\B(?=(\d{3})+(?!\d))/g, ".") + (resto ? "," + resto : "");
  },
  dinero: (x) => FG.numero(Math.round(x)) + " $",
  veces: (n, singular, plural) => `${FG.numero(n)} ${n === 1 ? singular : plural || singular + "s"}`,
  momento: (t) => `${t.slice(8, 10)}/${t.slice(5, 7)} ${t.slice(11, 16)}`,
  diaCorto: (t) => `${t.slice(8, 10)}/${t.slice(5, 7)}`,
  SEMANA: ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"],
  MESES: ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
  fecha: (t) => new Date(t.slice(0, 10) + "T12:00:00"),
  diaLargo: (t) => { const d = FG.fecha(t); return `${FG.SEMANA[d.getDay()]} ${d.getDate()} de ${FG.MESES[d.getMonth()]}`; },
  inicial: (t) => "DLMXJVS"[FG.fecha(t).getDay()],
  monedas: { "US Dollar": "dólares estadounidenses", "Euro": "euros", "UK Pound": "libras esterlinas", "Yuan": "yuanes",
    "Yen": "yenes", "Rupee": "rupias", "Ruble": "rublos", "Canadian Dollar": "dólares canadienses", "Australian Dollar": "dólares australianos",
    "Swiss Franc": "francos suizos", "Mexican Peso": "pesos mexicanos", "Brazil Real": "reales brasileños", "Saudi Riyal": "riales saudíes",
    "Shekel": "séqueles", "Bitcoin": "bitcoines" },
  formas: { "ACH": "ACH", "Cheque": "cheque", "Credit Card": "tarjeta de crédito", "Cash": "efectivo", "Wire": "transferencia",
    "Reinvestment": "reinversión", "Bitcoin": "bitcoin" },
  moneda: (m) => FG.monedas[m] || m,
  forma: (f) => FG.formas[f] || f,
  esc: (texto) => String(texto ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])),
  USUARIOS: { lucia: "Lucía", jorge: "Jorge", marta: "Marta" },
  // Las tres salidas de un caso
  OPCIONES: {
    archivar: { titulo: "Archivar sin indicios", texto: "No hay nada raro. El caso se cierra; si la cuenta vuelve a saltar, vuelve a la bandeja como nuevo.",
      icono: '<svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="2.5" y="4" width="15" height="4" rx="1"/><path d="M4 8v8h12V8M8 11.5h4"/></svg>' },
    seguimiento: { titulo: "Seguimiento reforzado", texto: "No basta para comunicarla, pero la cuenta queda vigilada: si vuelve a saltar, sale la primera de la bandeja.",
      icono: '<svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M1.5 10S5 4 10 4s8.5 6 8.5 6-3.5 6-8.5 6-8.5-6-8.5-6z"/><circle cx="10" cy="10" r="2.6"/></svg>' },
    comunicar: { titulo: "Comunicar al SEPBLAC", texto: "Hay indicio de blanqueo. Se comunica sin demora (artículo 18) y sin avisar al cliente (artículo 24).",
      icono: '<svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M2 9.5 18 2l-4.5 16-4-6.5z"/><path d="M9.5 11.5 18 2"/></svg>' },
  },

  // ---------- Estados y prioridad ----------
  claseEstado: (e) => (e || "nuevo").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/ /g, "-"),
  textoEstado(fila) {
    const resultados = { archivar: "Archivado", seguimiento: "Vigilada", comunicar: "Comunicado al SEPBLAC" };
    if (fila.estado === "cerrado") return resultados[fila.resultado] || "Cerrado";
    return { "nuevo": "Por revisar", "en estudio": "En estudio", "esperando información": "Esperando información",
             "propuesto": "Propuesto", "devuelto": "Devuelto", "reincidente": "Vuelve a saltar" }[fila.estado] || fila.estado;
  },
  marcaEstado: (fila) => `<span class="estado ${FG.claseEstado(fila.estado)}">${FG.esc(FG.textoEstado(fila))}</span>`,
  marcaNivel(fila) {
    if (!fila.nivel) return `<span class="pastilla nivel-obs" title="${FG.esc(fila.motivo)}">En observación</span>`;
    const de = FG.numero(fila.de_cada, fila.de_cada % 1 ? 1 : 0);
    const nombre = { alta: "Alta", media: "Media", baja: "Baja" }[fila.nivel];
    return `<span class="pastilla nivel-${fila.nivel}" title="${FG.esc(fila.motivo)}">${nombre} <span class="de">· 1 de cada ${de}</span></span>`;
  },

  // ---------- Los patrones: nombre corto y dibujo ----------
  CORTOS: { R01: "Ida y vuelta", R02: "Ciclo largo", R03: "Salto de moneda", R04: "Paso rápido", R06: "Abanico de entrada",
    R07: "Abanico de salida", R08: "Salida a cuentas nuevas", R09: "Reparto y reunión", R10: "Reunión y reparto", R11: "Cadena",
    R13: "Pagos nuevos tras una alerta", R14: "Cuenta puente" },
  codigo: (regla) => regla.split(" ")[0],
  corto: (regla) => FG.CORTOS[FG.codigo(regla)] || regla,
  // Cuatro familias según lo que hace el dinero, cada una con su color
  FAMILIAS: {
    vuelta: { nombre: "El dinero vuelve", color: "#0f9f6e", fondo: "#e7f6ef" },
    paso: { nombre: "El dinero pasa de largo", color: "#6250d6", fondo: "#efedfb" },
    abanico: { nombre: "El dinero se abre o se junta", color: "#d55181", fondo: "#fbecf2" },
    contagio: { nombre: "Después de otra alerta", color: "#b77d00", fondo: "#f8f0dc" },
  },
  FAMILIA: { R01: "vuelta", R02: "vuelta", R03: "paso", R04: "paso", R11: "paso", R06: "abanico", R07: "abanico",
    R08: "abanico", R09: "abanico", R10: "abanico", R14: "abanico", R13: "contagio" },
  familia: (regla) => FG.FAMILIAS[FG.FAMILIA[FG.codigo(regla)]] || { nombre: "", color: "#667085", fondo: "#f2f4f7" },
  // Cada patrón como un dibujo pequeño: puntos (cuentas) y flechas (dinero). c = la cuenta del caso,
  // d = una cuenta nueva para ella, a = una cuenta que ya tenía una alerta.
  DIBUJOS: {
    R01: { p: [[14, 18, "c"], [50, 18]], f: [[0, 1, -9], [1, 0, -9]] },
    R02: { p: [[14, 9, "c"], [50, 9], [50, 27], [14, 27]], f: [[0, 1], [1, 2], [2, 3], [3, 0]] },
    R03: { p: [[8, 18], [32, 18, "c"], [56, 18]], f: [[0, 1], [1, 2, 0, true]] },
    R04: { p: [[8, 18], [32, 18, "c"], [56, 18]], f: [[0, 1], [1, 2]] },
    R06: { p: [[10, 6], [10, 18], [10, 30], [52, 18, "c"]], f: [[0, 3], [1, 3], [2, 3]] },
    R07: { p: [[12, 18, "c"], [54, 6], [54, 18], [54, 30]], f: [[0, 1], [0, 2], [0, 3]] },
    R08: { p: [[12, 18, "c"], [54, 6, "d"], [54, 18, "d"], [54, 30, "d"]], f: [[0, 1], [0, 2], [0, 3]] },
    R09: { p: [[8, 18, "c"], [32, 6], [32, 18], [32, 30], [56, 18]], f: [[0, 1], [0, 2], [0, 3], [1, 4], [2, 4], [3, 4]] },
    R10: { p: [[8, 6], [8, 18], [8, 30], [32, 18, "c"], [56, 6], [56, 18], [56, 30]], f: [[0, 3], [1, 3], [2, 3], [3, 4], [3, 5], [3, 6]] },
    R11: { p: [[6, 18, "c"], [23, 18], [40, 18], [57, 18]], f: [[0, 1], [1, 2], [2, 3]] },
    R13: { p: [[14, 18, "a"], [52, 18, "d"]], f: [[0, 1]] },
    R14: { p: [[8, 6], [8, 18], [8, 30], [32, 18, "c"], [56, 11], [56, 25]], f: [[0, 3], [1, 3], [2, 3], [3, 4], [3, 5]] },
  },
  dibujo(regla, ancho = 54) {
    const codigo = FG.codigo(regla), d = FG.DIBUJOS[codigo];
    if (!d) return "";
    const r = 4, color = FG.familia(regla).color, punta = `url(#fg-punta-${FG.FAMILIA[codigo]})`;
    let svg = `<svg width="${ancho}" height="${Math.round(ancho * 36 / 64)}" viewBox="0 0 64 36" aria-hidden="true">`;
    for (const [a, b, curva = 0, guion] of d.f) {
      const [x1, y1] = d.p[a], [x2, y2] = d.p[b];
      const l = Math.hypot(x2 - x1, y2 - y1), ux = (x2 - x1) / l, uy = (y2 - y1) / l;
      const sx = x1 + ux * (r + 1), sy = y1 + uy * (r + 1), ex = x2 - ux * (r + 2.5), ey = y2 - uy * (r + 2.5);
      const mx = (sx + ex) / 2 - uy * curva, my = (sy + ey) / 2 + ux * curva;
      svg += `<path d="M${sx},${sy} Q${mx},${my} ${ex},${ey}" fill="none" stroke="${color}" stroke-width="1.6" ${guion ? 'stroke-dasharray="3 2"' : ""} marker-end="${punta}"/>`;
    }
    for (const [x, y, tipo] of d.p) {
      const relleno = tipo === "c" || tipo === "a" ? color : "#fff";
      svg += `<circle cx="${x}" cy="${y}" r="${r}" fill="${relleno}" stroke="${color}" stroke-width="1.4" ${tipo === "d" ? 'stroke-dasharray="2 1.6"' : ""}/>`;
      if (tipo === "a") svg += `<circle cx="${x + 4}" cy="${y - 4}" r="2.6" fill="#d92d20"/>`;
    }
    return svg + "</svg>";
  },
  patron(regla, reglas, conDibujo = true) {
    const r = reglas && reglas[regla];
    const obs = r && r.estado !== "aprobada";
    const titulo = `${regla} · ${r ? r.titulo : ""}${obs ? " · En observación: " + r.motivo : ""}`;
    const f = FG.familia(regla);
    return `<span class="patron ${obs ? "obs" : ""}" title="${FG.esc(titulo + " · " + f.nombre)}" style="--familia: ${f.color}; --familia-fondo: ${f.fondo}">${conDibujo ? FG.dibujo(regla, 40) : ""}${FG.esc(FG.corto(regla))}${obs ? " (en observación)" : ""}</span>`;
  },
  // Las cuentas con su nombre corto en el caso: la suya es "la cuenta" y las demás A, B, C... El número entero sale al
  // pasar el ratón; con numeros = true se enseñan los números.
  conNombres(texto, nombres, numeros = false) {
    const monedas = new RegExp(` en (${Object.keys(FG.monedas).join("|")})\\b`, "g");
    let html = FG.esc(texto).replace(monedas, (m, x) => ` en ${FG.moneda(x)}`);
    html = html.replace(/\b\d+\/[0-9A-Za-z_]{4,}\b/g, (c, pos, todo) => {
      const n = nombres && nombres[c];
      if (!n || numeros) return `<span class="cu ${n === "la cuenta" ? "la-del-caso" : ""}" title="${n ? (n === "la cuenta" ? "La cuenta del caso" : "Cuenta " + n) : ""}">${c}</span>`;
      const inicio = pos === 0 || /\.\s$/.test(todo.slice(Math.max(0, pos - 2), pos));
      return `<span class="cu-nombre ${n === "la cuenta" ? "la-del-caso" : ""}" title="${c}">${n === "la cuenta" && inicio ? "La cuenta" : n}</span>`;
    });
    return html.replace(/(\d{1,3}(?:\.\d{3})*|\d+) \$/g, '<b class="ci">$1 $</b>').replace(/(\d+,\d) h\b/g, "<b>$1 h</b>");
  },
  nombre(cuenta, nombres) {
    const n = nombres && nombres[cuenta];
    return `<span class="cu-nombre ${n === "la cuenta" ? "la-del-caso" : ""}" title="${FG.esc(cuenta)}">${FG.esc(n || cuenta)}</span>`;
  },

  avisar(texto, error = false) {
    let caja = document.getElementById("avisos");
    if (!caja) {
      caja = document.createElement("div");
      caja.id = "avisos";
      document.body.appendChild(caja);
    }
    const t = document.createElement("div");
    t.className = "toast" + (error ? " error" : "");
    t.textContent = texto;
    caja.appendChild(t);
    while (caja.children.length > 2) caja.firstChild.remove();
    setTimeout(() => t.remove(), error ? 7000 : 4000);
  },

  async reglas() {
    if (!FG._reglas) {
      const r = await FG.get("/api/reglas");
      FG._reglas = Object.fromEntries(r.reglas.map((x) => [x.nombre, x]));
      FG._ayuda = r;
    }
    return FG._reglas;
  },

  // ---------- Cabecera: navegación, quién está dentro y la tira de los 12 días ----------
  async cabecera(activa, alCambiarDeDia) {
    const s = (FG.sesion = await FG.get("/api/sesion"));
    let pendientes = 0;
    try { pendientes = (await FG.get("/api/pendientes")).pendientes.filter((p) => p.puede_decidir).length; } catch (e) {}
    const i = s.dias.indexOf(s.dia);
    const ultimo = i === s.dias.length - 1;
    const enlaces = [["hoy", "Inicio"], ["bandeja", "Bandeja"], ["pendientes", "Pendientes de decidir"], ["registro", "Registro"],
      ["ayuda", "Cómo funciona"], ["tarjetas", "Tarjetas"]];
    const dias = s.dias.map((d, j) => `<div class="dia-punto ${j < i ? "pasado" : j === i ? "hoy" : "futuro"}" title="${FG.diaLargo(d)}${j > i ? " (todavía no ha llegado)" : ""}">
        <b>${j > i ? "?" : FG.fecha(d).getDate()}</b>${FG.inicial(d)}</div>`).join("");
    document.getElementById("cabecera").innerHTML = `
      <header class="cabecera">
        <div class="fila-1">
          <a class="logo" href="/hoy.html"><span class="escudo">FG</span>FraudGuard</a>
          <nav>${enlaces.map(([id, texto]) => `<a href="/${id}.html" class="${id === activa ? "activa" : ""}">${texto}${id === "pendientes" && pendientes ? ` <span class="numero">${pendientes}</span>` : ""}</a>`).join("")}</nav>
          <div class="quien">
            <button class="claro" id="ver-guia" title="La visita guiada de esta página">? Guía</button>
            <div class="avatar">${FG.esc(s.nombre[0])}</div>
            <div class="texto">${FG.esc(s.nombre)}<span>${FG.esc(s.papel)} · espacio ${FG.esc(s.espacio)}</span></div>
            <button class="claro" id="salir">Salir</button>
          </div>
        </div>
        <div class="fila-2">
          <div class="hoy-texto"><b>Hoy es ${FG.diaLargo(s.dia)}</b><span>Día ${i + 1} de ${s.dias.length}. Lo que llega después todavía no se sabe.</span></div>
          <div class="dias">${dias}</div>
          <button class="claro" id="pasar" ${ultimo ? "disabled" : ""} title="${ultimo ? "Es el último día de los datos" : "Llegan las alertas del día siguiente"}">Pasar al día siguiente →</button>
        </div>
      </header>`;
    document.getElementById("salir").onclick = async () => { await FG.pedir("DELETE", "/api/sesion"); location.href = "/index.html"; };
    document.getElementById("ver-guia").onclick = () => (FG.visitaDeLaPagina ? FG.visitaDeLaPagina() : FG.guia());
    document.getElementById("pasar").onclick = async () => {
      try {
        const r = await FG.post("/api/dia/siguiente");
        let texto = `Ya es ${FG.diaLargo(r.dia)}: han llegado las alertas de este día.`;
        if (r.reincidentes.length) texto += r.reincidentes.length === 1 ? " Una cuenta vigilada ha vuelto a saltar y sale la primera." : ` ${r.reincidentes.length} cuentas vigiladas han vuelto a saltar y salen las primeras.`;
        if (r.reabiertos.length) texto += r.reabiertos.length === 1 ? " Un caso archivado vuelve con alertas nuevas." : ` ${r.reabiertos.length} casos archivados vuelven con alertas nuevas.`;
        FG.avisar(texto);
        await FG.cabecera(activa, alCambiarDeDia);
        if (alCambiarDeDia) alCambiarDeDia(r);
      } catch (e) { FG.avisar(e.message, true); }
    };
    try { if (!localStorage.getItem(FG.clave("guia"))) { localStorage.setItem(FG.clave("guia"), "1"); FG.guia(true); } } catch (e) {}
    if (s.espacio.startsWith("prueba-")) FG.panelPrueba();
    return s;
  },

  // ---------- Guía de bienvenida ----------
  // Las marcas de la guía son de cada persona en cada espacio
  clave: (que) => `fg_${que}_${(FG.sesion || {}).espacio}_${(FG.sesion || {}).usuario}`,

  guia(primeraVez = false) {
    const s = FG.sesion || { papel: "analista", nombre: "Lucía" };
    const quien = s.papel === "responsable"
      ? "Eres Jorge, responsable de prevención del blanqueo. Las analistas te mandan sus propuestas y tú las apruebas o las devuelves."
      : "Eres Lucía, analista de prevención del blanqueo en un banco. Cada día llegan alertas: la pantalla las junta en casos y te los ordena.";
    const pasos = s.papel === "responsable"
      ? [["Abre las propuestas", "En Pendientes de decidir están las que te mandan las analistas."],
         ["Mira qué proponen", "La salida, el motivo y el examen especial, con lo que dice el asistente al lado."],
         ["Comprueba que encaja", "Si el examen cita un dato que no está en los hechos del caso, la pantalla te avisa."],
         ["Aprueba o devuelve", "Para devolver hace falta un comentario. Nadie decide sobre una propuesta suya."]]
      : [["Elige un caso", "En la bandeja, los de arriba son los que más merece la pena mirar."],
         ["Mira qué ha pasado", "Cada alerta trae su dibujo y su frase. La red enseña por dónde va el dinero."],
         ["Entiéndelo y escríbelo", "El asistente ordena los hechos y te deja un borrador del examen especial."],
         ["Propón una decisión", "Archivar, vigilar la cuenta o comunicarla al SEPBLAC. Decide otra persona."]];
    const velo = document.createElement("div");
    velo.className = "velo";
    velo.innerHTML = `<div class="guia" role="dialog" aria-label="Cómo funciona">
      <h1>Cómo se trabaja en FraudGuard</h1>
      <p class="suave">${quien}</p>
      <div class="pasos-guia" style="margin: 16px 0">${pasos.map(([titulo, texto], i) =>
        `<div><div class="num">${i + 1}</div><b>${titulo}</b><p class="pequeno suave">${texto}</p>${FG.dibujo(["R07", "R01", "R11", "R13"][i], 64)}</div>`).join("")}</div>
      <p class="pequeno suave">La pantalla avanza día a día con el botón de arriba. Nunca sabe qué transferencias son blanqueo: quien decide es siempre una persona.</p>
      <div class="fila entre" style="margin-top: 10px"><a href="/ayuda.html">Saber más</a>
        <div class="fila">${primeraVez ? '<button id="sin-visita">Saltar la guía</button>' : ""}
          <button class="principal grande" id="cerrar-guia">${primeraVez ? "Empezar la visita guiada" : "Entendido"}</button></div></div>
      ${primeraVez ? '<p class="pequeno suave" style="margin: 10px 0 0">La visita te enseña cada pantalla la primera vez que entras. Puedes saltarla y verla cuando quieras con el botón "? Guía" de arriba.</p>' : ""}
    </div>`;
    document.body.appendChild(velo);
    const cerrar = (conVisita) => {
      velo.remove();
      if (!primeraVez) return;
      if (!conVisita) { try { localStorage.setItem(FG.clave("sin_visitas"), "1"); } catch (e) {} return; }
      if (FG.visitaDeLaPagina) FG.visitaDeLaPagina();
    };
    velo.querySelector("#cerrar-guia").onclick = () => cerrar(true);
    const sin = velo.querySelector("#sin-visita");
    if (sin) sin.onclick = () => cerrar(false);
    velo.onclick = (e) => { if (e.target === velo) cerrar(true); };
  },

  // ---------- Visita guiada ----------
  // Cada página registra la suya con FG.visitaPagina(nombre, pasos). Sale sola la primera vez que se entra en la
  // página (salvo que se haya saltado la guía) y se repite con "? Guía". Cada paso señala un elemento y lo explica.
  visitaPagina(nombre, pasos) {
    FG.visitaDeLaPagina = () => FG.visita(nombre, typeof pasos === "function" ? pasos() : pasos);
    let pendiente = false;
    try { pendiente = !localStorage.getItem(FG.clave("visita_" + nombre)) && !localStorage.getItem(FG.clave("sin_visitas"))
                      && localStorage.getItem(FG.clave("guia")); } catch (e) {}
    if (pendiente && !document.querySelector(".velo")) setTimeout(() => FG.visitaDeLaPagina(), 350);
  },

  visita(nombre, pasos) {
    if (FG._visita) FG._visita();
    const validos = pasos.filter((p) => !p.sel || document.querySelector(p.sel));
    if (!validos.length) return;
    try { localStorage.setItem(FG.clave("visita_" + nombre), "1"); } catch (e) {}
    let i = 0;
    const capa = document.createElement("div"), foco = document.createElement("div"), burbuja = document.createElement("div");
    capa.className = "visita-capa"; foco.className = "visita-foco"; burbuja.className = "visita-burbuja";
    burbuja.setAttribute("role", "dialog");
    document.body.append(capa, foco, burbuja);
    const colocar = () => {
      const p = validos[i], el = p.sel && document.querySelector(p.sel);
      const b = burbuja.getBoundingClientRect(), margen = 10;
      if (!el) {
        Object.assign(foco.style, { left: "50%", top: "40%", width: "0px", height: "0px" });
        Object.assign(burbuja.style, { left: `${(innerWidth - b.width) / 2}px`, top: `${Math.max(20, innerHeight * 0.3)}px` });
        return;
      }
      const r = el.getBoundingClientRect();
      Object.assign(foco.style, { left: `${r.left - 6}px`, top: `${r.top - 6}px`, width: `${r.width + 12}px`, height: `${r.height + 12}px` });
      let top = r.bottom + margen + 6;
      if (top + b.height > innerHeight - 8) top = Math.max(8, r.top - b.height - margen - 6);
      const left = Math.min(Math.max(8, r.left), innerWidth - b.width - 8);
      Object.assign(burbuja.style, { left: `${left}px`, top: `${top}px` });
    };
    const pintar = () => {
      const p = validos[i], ultimo = i === validos.length - 1;
      burbuja.innerHTML = `<div class="visita-paso">${i + 1} de ${validos.length}</div><h3>${p.titulo}</h3><p>${p.texto}</p>
        <div class="visita-botones"><button class="enlace" data-v="saltar">${ultimo ? "" : "Saltar la guía"}</button>
          <span class="fila">${i ? '<button data-v="atras">← Anterior</button>' : ""}
          <button class="principal" data-v="sig">${ultimo ? "Terminar" : "Siguiente →"}</button></span></div>`;
      const el = p.sel && document.querySelector(p.sel);
      if (el) el.scrollIntoView({ block: "center", behavior: "instant" });
      requestAnimationFrame(colocar);
      burbuja.querySelector('[data-v="sig"]').focus();
    };
    const ir = (n) => { if (n >= validos.length) return cerrar(); i = Math.max(0, n); pintar(); };
    const teclas = (e) => {
      if (e.key === "Escape") cerrar();
      else if (e.key === "ArrowRight") ir(i + 1);
      else if (e.key === "ArrowLeft") ir(i - 1);
    };
    const cerrar = () => {
      capa.remove(); foco.remove(); burbuja.remove();
      removeEventListener("resize", colocar); removeEventListener("scroll", colocar, true);
      document.removeEventListener("keydown", teclas); FG._visita = null;
    };
    burbuja.onclick = (e) => {
      const v = e.target.closest("[data-v]");
      if (!v) return;
      if (v.dataset.v === "sig") ir(i + 1); else if (v.dataset.v === "atras") ir(i - 1); else cerrar();
    };
    addEventListener("resize", colocar); addEventListener("scroll", colocar, true);
    document.addEventListener("keydown", teclas);
    FG._visita = cerrar;
    pintar();
  },

  // ---------- Prueba con usuarios: el panel de las tareas ----------
  // Una tarea detrás de otra: se empieza, se termina (con su respuesta si la pide) o se deja. Todo queda apuntado.
  async panelPrueba() {
    let estado = await FG.get("/api/prueba");
    if (!estado.es_prueba) return;
    let caja = document.getElementById("panel-prueba");
    if (!caja) { caja = document.createElement("aside"); caja.id = "panel-prueba"; document.body.appendChild(caja); }
    const apuntar = async (tipo, datos) => { estado.eventos = (await FG.post("/api/prueba/evento", { tipo, datos })).eventos; };
    const pintar = () => {
      const terminadas = new Set(estado.eventos.filter((e) => e.tipo === "tarea_termina").map((e) => e.datos.n));
      const t = estado.tareas.find((x) => !terminadas.has(x.n));
      const plegado = sessionStorage.getItem("fg_panel_plegado") === "1";
      if (!t) {
        caja.innerHTML = `<b>Prueba · tareas terminadas</b><p>Ya solo queda el cuestionario final.</p>
          <a class="boton principal" href="/prueba.html#cuestionario">Ir al cuestionario</a>`;
        return;
      }
      const empezada = estado.eventos.find((e) => e.tipo === "tarea_empieza" && e.datos.n === t.n);
      const otroUsuario = t.usuario !== FG.sesion.usuario;
      caja.className = plegado ? "plegado" : "";
      caja.innerHTML = `<div class="fila entre"><b>Prueba · tarea ${t.n} de ${estado.tareas.length}</b>
          <button class="enlace pequeno" id="plegar">${plegado ? "Ver" : "Ocultar"}</button></div>
        ${plegado ? "" : `<p>${FG.esc(t.texto)}</p>
        ${!empezada ? (otroUsuario
          ? `<button class="principal" id="cambiar">Entrar como ${t.usuario === "jorge" ? "Jorge" : "Lucía"} y empezar</button>`
          : '<button class="principal" id="empezar-tarea">Empezar la tarea</button>')
        : `${t.respuesta ? '<textarea id="respuesta" rows="3" placeholder="Tu respuesta"></textarea>' : ""}
          <div class="fila" style="margin-top: 8px"><button class="principal" id="terminar">He terminado</button><button id="dejar">La dejo</button></div>`}`}`;
      document.getElementById("plegar").onclick = () => { sessionStorage.setItem("fg_panel_plegado", plegado ? "0" : "1"); pintar(); };
      const en = (id, f) => { const b = document.getElementById(id); if (b) b.onclick = f; };
      en("empezar-tarea", async () => { await apuntar("tarea_empieza", { n: t.n }); if (t.pagina && location.pathname !== t.pagina) location.href = t.pagina; else pintar(); });
      en("cambiar", async () => {
        await FG.post("/api/prueba/cambiar", { usuario: t.usuario });
        await apuntar("tarea_empieza", { n: t.n });
        location.href = t.pagina || "/hoy.html";
      });
      const acabar = async (como) => {
        const r = document.getElementById("respuesta");
        if (como === "hecha" && t.respuesta && r && !r.value.trim()) { FG.avisar("Escribe tu respuesta antes de terminar.", true); return; }
        await apuntar("tarea_termina", { n: t.n, como, respuesta: r ? r.value.trim() : "" });
        pintar();
      };
      en("terminar", () => acabar("hecha"));
      en("dejar", () => acabar("dejada"));
    };
    pintar();
  },

  // ---------- Documentos: copiar y descargar ----------
  documento(d, fichero) {
    return `<div class="documento-caja" data-fichero="${FG.esc(fichero)}">
      <pre class="documento">${FG.esc(d.texto)}</pre>
      <div class="fila"><button data-doc="copiar">Copiar el texto</button><button data-doc="descargar">Descargar</button></div></div>`;
  },
  enlazarDocumentos(caja) {
    caja.querySelectorAll(".documento-caja").forEach((d) => {
      const texto = () => d.querySelector("pre").textContent;
      d.querySelector('[data-doc="copiar"]').onclick = () => FG.copiar(texto());
      d.querySelector('[data-doc="descargar"]').onclick = () => FG.descargar(d.dataset.fichero, texto());
    });
  },
  async copiar(texto) {
    try { await navigator.clipboard.writeText(texto); FG.avisar("Copiado. Pégalo donde lo necesites."); return; } catch (e) {}
    const t = document.createElement("textarea");
    t.value = texto; document.body.appendChild(t); t.select();
    try { document.execCommand("copy"); FG.avisar("Copiado. Pégalo donde lo necesites."); }
    catch (e) { FG.avisar("No se ha podido copiar: selecciona el texto y cópialo a mano.", true); }
    t.remove();
  },
  descargar(nombre, texto) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([texto], { type: "text/plain;charset=utf-8" }));
    a.download = nombre; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  },
};

// La punta de flecha de los dibujos, una vez para toda la página
document.addEventListener("DOMContentLoaded", () => {
  document.body.insertAdjacentHTML("afterbegin", `<svg width="0" height="0" style="position: absolute" aria-hidden="true"><defs>
    ${Object.entries(FG.FAMILIAS).map(([k, f]) => `<marker id="fg-punta-${k}" viewBox="0 0 6 6" refX="5" refY="3" markerWidth="4.5"
      markerHeight="4.5" orient="auto-start-reverse"><path d="M0,0 L6,3 L0,6 z" fill="${f.color}"/></marker>`).join("")}</defs></svg>`);
});
