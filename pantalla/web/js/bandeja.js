// La bandeja: los casos del día, ordenados por prioridad, con sus filtros y sus páginas.
let reglas = {};
const filtro = { apartado: "bandeja", estado: "abiertos", prioridad: "", regla: "", cuenta: "", pagina: 1 };

function fila(c) {
  const asignado = c.asignado ? `<div class="suave pequeno">${FG.esc(FG.USUARIOS[c.asignado] || c.asignado)}</div>` : "";
  const nota = c.nota ? `<div class="pequeno" style="color: var(--alta)">${FG.esc(c.nota)}</div>` : "";
  const hoy = c.nuevas ? `<div class="hoy-nuevo">${c.nuevas === c.alertas ? "nuevo hoy" : "+" + c.nuevas + " hoy"}</div>` : "";
  return `<tr class="clic" data-id="${c.id}">
    <td class="num suave">${FG.numero(c.orden)}</td>
    <td>${FG.marcaNivel(c)}</td>
    <td><span class="mono"><b>${FG.esc(c.cuenta)}</b></span><div class="suave pequeno">titular ${FG.esc(c.titular || "")}</div></td>
    <td>${c.reglas.map((r) => FG.patron(r, reglas)).join("")}</td>
    <td class="num"><b>${FG.numero(c.alertas)}</b>${hoy}</td>
    <td class="num">${FG.dinero(c.importe)}<div class="suave pequeno">${FG.diaCorto(c.desde)}${c.desde.slice(0, 10) !== c.hasta.slice(0, 10) ? " → " + FG.diaCorto(c.hasta) : ""}</div></td>
    <td>${FG.marcaEstado(c)}${asignado}${nota}</td>
    <td class="flecha-fila">›</td>
  </tr>`;
}

async function cargar() {
  const q = new URLSearchParams(Object.entries(filtro).filter(([, v]) => v !== "" && v !== null));
  let datos;
  try { datos = await FG.get("/api/casos?" + q); } catch (e) { FG.avisar(e.message, true); return; }
  const k = datos.contadores, e = k.estados;
  const obs = filtro.apartado === "observacion";
  document.getElementById("resumen-dia").textContent = obs
    ? "Casos que solo tienen alertas de reglas en observación: se enseñan aparte porque esas reglas aún no deciden el orden."
    : `Hoy han llegado ${FG.numero(k.alertas_hoy)} alertas y ${FG.numero(k.casos_nuevos_hoy)} casos nuevos. Van primero los que más merece mirar; pulsa uno para estudiarlo.`;
  const cerrados = (e.archivar || 0) + (e.seguimiento || 0) + (e.comunicar || 0);
  const pestanas = [["abiertos", "Por revisar", k.bandeja - cerrados - (e.reincidente || 0)], ["en estudio", "En estudio", e["en estudio"] || 0],
    ["esperando información", "Esperando información", e["esperando información"] || 0], ["propuesto", "Propuestos", e.propuesto || 0],
    ["devuelto", "Devueltos", e.devuelto || 0], ["archivar", "Archivados", e.archivar || 0], ["seguimiento", "Vigiladas", e.seguimiento || 0],
    ["comunicar", "Comunicados", e.comunicar || 0]];
  document.getElementById("estados").innerHTML = pestanas.map(([id, texto, n]) =>
    `<button class="pestana ${filtro.estado === id ? "activa" : ""}" data-estado="${id}">${texto} <b>${FG.numero(n)}</b></button>`).join("");
  document.querySelectorAll(".pestana").forEach((b) => b.onclick = () => { filtro.estado = b.dataset.estado; filtro.pagina = 1; cargar(); });
  document.getElementById("ver-observacion").textContent = obs ? "← Volver a la bandeja" : `Solo en observación (${FG.numero(k.observacion)})`;
  const re = datos.reincidentes;
  document.getElementById("reincidentes").innerHTML = re.length && !obs ? `<div class="aviso-rojo">
      <h2>Vuelven a saltar (${re.length})</h2>
      <p class="pequeno">Cuentas vigiladas o comunicadas que hoy tienen alertas nuevas. Van antes que todo lo demás.</p>
      <div class="tabla-marco"><table><tbody>${re.map(fila).join("")}</tbody></table></div></div>` : "";
  document.getElementById("filas").innerHTML = datos.casos.length ? datos.casos.map(fila).join("")
    : `<tr><td colspan="8" class="suave" style="padding: 24px">No hay casos con estos filtros.</td></tr>`;
  document.querySelectorAll("tr.clic").forEach((tr) => tr.onclick = () => location.href = `/caso.html?id=${tr.dataset.id}`);
  document.getElementById("total").textContent = `${FG.numero(datos.total)} casos`;
  document.getElementById("pagina").textContent = `Página ${FG.numero(datos.pagina)} de ${FG.numero(datos.paginas)}`;
  document.getElementById("anterior").disabled = datos.pagina <= 1;
  document.getElementById("siguiente").disabled = datos.pagina >= datos.paginas;
  document.querySelectorAll("#f-prioridad button").forEach((b) => b.classList.toggle("activa", b.dataset.v === filtro.prioridad));
  try { sessionStorage.setItem("fg_bandeja", JSON.stringify(filtro)); } catch (er) {}
}

(async () => {
  try { Object.assign(filtro, JSON.parse(sessionStorage.getItem("fg_bandeja") || "{}")); } catch (e) {}
  const ancla = location.hash.slice(1);
  if (["alta", "media", "baja"].includes(ancla)) Object.assign(filtro, { apartado: "bandeja", prioridad: ancla, estado: "abiertos", pagina: 1 });
  if (ancla === "observacion") Object.assign(filtro, { apartado: "observacion", prioridad: "", pagina: 1 });
  await FG.cabecera("bandeja", () => { filtro.pagina = 1; cargar(); });
  reglas = await FG.reglas();
  const sel = document.getElementById("f-regla");
  sel.innerHTML += Object.values(reglas).map((r) =>
    `<option value="${r.nombre}">${FG.esc(FG.corto(r.nombre))} (${r.nombre})${r.estado === "aprobada" ? "" : ", en observación"}</option>`).join("");
  sel.value = filtro.regla;
  sel.onchange = () => { filtro.regla = sel.value; filtro.pagina = 1; cargar(); };
  document.querySelectorAll("#f-prioridad button").forEach((b) => b.onclick = () => { filtro.prioridad = b.dataset.v; filtro.pagina = 1; cargar(); });
  const cuenta = document.getElementById("f-cuenta");
  cuenta.value = filtro.cuenta;
  let espera;
  cuenta.oninput = () => { clearTimeout(espera); espera = setTimeout(() => { filtro.cuenta = cuenta.value.trim(); filtro.pagina = 1; cargar(); }, 300); };
  document.getElementById("ver-observacion").onclick = () => {
    filtro.apartado = filtro.apartado === "observacion" ? "bandeja" : "observacion"; filtro.pagina = 1; cargar();
  };
  document.getElementById("anterior").onclick = () => { filtro.pagina--; cargar(); };
  document.getElementById("siguiente").onclick = () => { filtro.pagina++; cargar(); };
  await cargar();
  FG.visitaPagina("bandeja", [
    { sel: "#estados", titulo: "Los casos por estado", texto: "Por revisar, en estudio, esperando información, propuestos, devueltos... Pulsa uno para ver solo esos." },
    { sel: "#f-prioridad", titulo: "Prioridad", texto: "Quédate con los de prioridad alta, media o baja." },
    { sel: "#f-regla", titulo: "Patrón", texto: "Solo los casos de un patrón, por ejemplo la ida y vuelta." },
    { sel: "#f-cuenta", titulo: "Buscar una cuenta", texto: "Escribe parte de su número." },
    { sel: "#filas tr.clic", titulo: "Un caso por fila", texto: "La cuenta, sus patrones con su dibujo, cuántas alertas, cuánto dinero y en qué estado está. Arriba, los que más merece la pena mirar. Pulsa la fila para abrirlo." },
    { sel: "#ver-observacion", titulo: "Reglas en observación", texto: "Los casos que solo tienen reglas que todavía se están probando van aparte: se enseñan, pero no suben en la bandeja." },
  ]);
})();
