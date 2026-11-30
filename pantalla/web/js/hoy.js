// La página de inicio: el día de un vistazo.
let reglas = {};

function tarjetaCaso(c) {
  return `<div class="caso-tarjeta" onclick="location.href='/caso.html?id=${c.id}'">
    <div>${FG.marcaNivel(c)}</div>
    <div><span class="mono"><b>${FG.esc(c.cuenta)}</b></span>
      <div>${c.reglas.map((r) => FG.patron(r, reglas)).join("")}</div></div>
    <div style="text-align: right"><b>${FG.dinero(c.importe)}</b><div class="pequeno suave">${FG.veces(c.alertas, "alerta")}</div></div>
  </div>`;
}

async function cargar() {
  const s = FG.sesion;
  const h = await FG.get("/api/hoy");
  const k = h.contadores;
  const i = s.dias.indexOf(s.dia);
  document.getElementById("titulo").textContent = `Hoy es ${FG.diaLargo(s.dia)}`;
  document.getElementById("subtitulo").textContent = `Día ${i + 1} de ${s.dias.length} de los datos. Esto es lo que ha llegado hasta hoy.`;
  const abiertos = k.bandeja - (k.estados.archivar || 0) - (k.estados.seguimiento || 0) - (k.estados.comunicar || 0) - (k.estados.reincidente || 0);
  const cuarta = s.papel === "responsable"
    ? `<div class="cifra clic ${h.pendientes ? "alerta-roja" : ""}" onclick="location.href='/pendientes.html'"><div class="etiqueta">Propuestas que esperan decisión</div><div class="valor">${FG.numero(h.pendientes)}</div><div class="nota">Tú las apruebas o las devuelves</div></div>`
    : `<div class="cifra clic" onclick="location.href='/bandeja.html'"><div class="etiqueta">Tus casos en curso</div><div class="valor">${FG.numero(h.mios.length)}</div><div class="nota">Los que estás estudiando</div></div>`;
  document.getElementById("cifras").innerHTML = `
    <div class="cifra"><div class="etiqueta">Alertas que han llegado hoy</div><div class="valor">${FG.numero(k.alertas_hoy)}</div><div class="nota">De las 12 reglas</div></div>
    <div class="cifra"><div class="etiqueta">Casos nuevos hoy</div><div class="valor">${FG.numero(k.casos_nuevos_hoy)}</div><div class="nota">Cuentas que saltan por primera vez</div></div>
    <div class="cifra clic" onclick="location.href='/bandeja.html'"><div class="etiqueta">Casos por revisar</div><div class="valor">${FG.numero(abiertos)}</div><div class="nota">Abiertos en la bandeja</div></div>
    ${cuarta}`;
  document.getElementById("vuelven").innerHTML = h.reincidentes.length ? `<div class="aviso-rojo">
      <h2>${h.reincidentes.length === 1 ? "Una cuenta vigilada ha vuelto a saltar" : `${h.reincidentes.length} cuentas vigiladas han vuelto a saltar`}</h2>
      <p>Estaban en seguimiento reforzado o comunicadas y hoy tienen alertas nuevas. Van antes que todo lo demás.</p>
      ${h.reincidentes.map(tarjetaCaso).join("")}</div>` : "";
  // Las barras de los 12 días
  const porDia = Object.fromEntries(h.alertas_por_dia.map((x) => [x.dia, x.alertas]));
  const maximo = Math.max(...Object.values(porDia), 1);
  document.getElementById("barras").innerHTML = s.dias.map((d, j) => {
    if (j > i) return `<div class="barra futuro" title="${FG.diaLargo(d)}: todavía no ha llegado"><span class="n">?</span><div class="relleno"></div></div>`;
    const n = porDia[d] || 0;
    return `<div class="barra ${j === i ? "hoy" : ""}" title="${FG.diaLargo(d)}: ${FG.numero(n)} alertas">
      <span class="n">${n >= 1000 ? FG.numero(n / 1000, 1) + " mil" : FG.numero(n)}</span><div class="relleno" style="height: ${Math.max(3, 100 * n / maximo)}%"></div></div>`;
  }).join("");
  document.getElementById("ejes").innerHTML = s.dias.map((d, j) => `<div class="${j === i ? "hoy" : ""}">${FG.inicial(d)}<br>${FG.fecha(d).getDate()}</div>`).join("");
  // Los escalones de prioridad
  const n = h.niveles, total = Object.values(n).reduce((a, b) => a + b, 0) || 1;
  const escalones = [["alta", "Alta", "1 de cada menos de 10", "#b42318"], ["media", "Media", "1 de cada menos de 100", "#b54708"],
                     ["baja", "Baja", "1 de cada 100 o más", "#667085"], ["observacion", "En observación", "no suben el caso", "#6941c6"]];
  document.getElementById("piramide").innerHTML = escalones.map(([id, nombre, nota, color]) => `
    <div class="escalon" onclick="location.href='/bandeja.html#${id}'">
      <div><b>${nombre}</b><div class="pequeno suave">${nota}</div></div>
      <div class="tubo"><i style="width: ${Math.max(1, 100 * (n[id] || 0) / total)}%; background: ${color}"></i></div>
      <div style="text-align: right"><b>${FG.numero(n[id] || 0)}</b></div>
    </div>`).join("");
  document.getElementById("empezar").innerHTML = h.empezar.length ? h.empezar.map(tarjetaCaso).join("")
    : '<p class="suave">No quedan casos sin revisar.</p>';
  if (s.papel === "responsable") document.getElementById("titulo-mios").textContent = "Tus casos en curso (si también estudias casos)";
  document.getElementById("mios").innerHTML = h.mios.length ? h.mios.map(tarjetaCaso).join("")
    : '<p class="suave pequeno">Todavía no estás estudiando ningún caso. Abre uno de la izquierda para empezar.</p>';
}

const VISITA = [
  { sel: ".hoy-texto", titulo: "Hoy es un día de los datos", texto: "La pantalla avanza día a día, como un banco de verdad: cada día llegan alertas nuevas y lo que pasará después todavía no se sabe." },
  { sel: ".dias", titulo: "Los 12 días", texto: "En azul, los que ya han pasado; en blanco, hoy; con interrogación, los que todavía no han llegado." },
  { sel: "#pasar", titulo: "Pasar al día siguiente", texto: "Cuando acabes con un día, pulsa aquí: llegan las alertas del día siguiente y la bandeja se ordena otra vez." },
  { sel: "#cifras", titulo: "El día de un vistazo", texto: "Cuántas alertas han llegado hoy, cuántos casos son nuevos y cuántos tienes en marcha." },
  { sel: "#piramide", titulo: "Prioridad", texto: "Alta, media o baja según lo que acertó su mejor regla en un examen con otros datos: \"1 de cada 6,2\" quiere decir que de cada 6,2 transferencias que marcó, una era blanqueo. Pulsa una barra para ver esos casos." },
  { sel: "#empezar", titulo: "Empieza por aquí", texto: "Los cinco casos sin revisar que van primero en la bandeja. Pulsa uno para abrirlo." },
  { sel: '.cabecera nav a[href="/bandeja.html"]', titulo: "La bandeja", texto: "Todos los casos de hoy, de más a menos prioridad, con filtros y buscador." },
  { sel: "#ver-guia", titulo: "Esta guía", texto: "Cada página tiene la suya. Vuelve a verla cuando quieras con este botón." },
];

(async () => {
  await FG.cabecera("hoy", () => cargar());
  reglas = await FG.reglas();
  await cargar();
  FG.visitaPagina("hoy", VISITA);
})();
