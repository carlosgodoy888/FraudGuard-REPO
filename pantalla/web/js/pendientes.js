// La bandeja del responsable: cada propuesta con su expediente y el informe, para aprobarla o devolverla.
let lista = [], elegida = null, sesion = null, reglas = {};

async function cargar() {
  lista = (await FG.get("/api/pendientes")).pendientes;
  document.getElementById("explicacion").textContent = sesion.papel === "responsable"
    ? "Las propuestas de las analistas. Lee el expediente y apruébalas o devuélvelas con un comentario. Las tuyas las decide otra persona."
    : "Solo un responsable puede decidir. Aquí ves las propuestas que esperan decisión.";
  document.getElementById("lista").innerHTML = lista.length ? lista.map((p) => {
    const o = FG.OPCIONES[p.opcion];
    return `<div class="alerta ${p.id === elegida ? "elegida" : ""}" data-id="${p.id}">
      <div class="arriba"><span class="dibujo-patron" style="padding: 8px">${o.icono}</span>
        <div><div class="titulo">${FG.esc(o.titulo)}</div><div class="hora">Propuesta por ${FG.esc(p.nombre_analista)} el ${FG.diaCorto(p.dia)}</div></div></div>
      <div><span class="mono"><b>${FG.esc(p.cuenta)}</b></span></div>
      <div class="pie"><span>Caso ${p.caso}</span>${p.puede_decidir ? '<span class="hoy-nuevo">te toca decidir</span>' : '<span class="suave">no la decides tú</span>'}</div>
    </div>`;
  }).join("") : '<div class="tarjeta suave">No hay propuestas pendientes. Cuando una analista proponga algo, aparecerá aquí.</div>';
  document.querySelectorAll("#lista .alerta").forEach((d) => d.onclick = () => { elegida = Number(d.dataset.id); cargar(); detalle(); });
  if (!elegida && lista.length) { elegida = lista[0].id; document.querySelector("#lista .alerta").classList.add("elegida"); detalle(); }
  if (!lista.find((p) => p.id === elegida)) { elegida = null; document.getElementById("detalle").innerHTML = ""; }
}

async function detalle() {
  const p = lista.find((x) => x.id === elegida);
  const caja = document.getElementById("detalle");
  if (!p) { caja.innerHTML = ""; return; }
  caja.innerHTML = '<div class="tarjeta suave">Cargando...</div>';
  const [ficha, inf] = await Promise.all([FG.get(`/api/casos/${p.caso}`), FG.post(`/api/casos/${p.caso}/explicar?apuntar=0`)]);
  const o = FG.OPCIONES[p.opcion], c = ficha.caso, avisos = ficha.trabajo.avisos;
  const campos = [["hechos", "Hechos analizados"], ["coherencia", "¿Coherente con lo que se sabe del cliente?"],
                  ["informacion", "Información o documentos que se pedirían"], ["conclusion", "Conclusión"]];
  const sec = Object.fromEntries(inf.secciones.map((x) => [x.id, x]));
  const peticiones = ficha.trabajo.peticiones;
  caja.innerHTML = `<div class="tarjeta">
      <div class="cabecera-caso"><div><div class="suave pequeno">Caso ${p.caso}</div><h1 class="mono">${FG.esc(c.cuenta)}</h1>
        <div>${c.reglas.map((r) => FG.patron(r, reglas)).join("")}</div></div>
        <div style="text-align: right">${FG.marcaNivel(c)}<div style="margin-top: 8px"><a href="/caso.html?id=${p.caso}">Abrir la ficha completa</a></div></div></div>
      <div class="cifras-mini" style="margin-top: 12px"><div><span>Alertas</span><b>${FG.numero(ficha.total_alertas)}</b></div>
        <div><span>Dinero implicado</span><b>${FG.dinero(c.importe)}</b></div><div><span>Transferencias</span><b>${FG.numero(ficha.transferencias.length)}</b></div></div>
    </div>
    <div class="tarjeta" style="margin-top: 14px">
      <h2>${FG.esc(p.nombre_analista)} propone</h2>
      <div class="opcion ${p.opcion} elegida" style="cursor: default"><div class="icono">${o.icono}</div><b>${o.titulo}</b><p>${o.texto}</p></div>
      <h3>Su motivo</h3><p>"${FG.esc(p.motivo)}"</p>
      ${peticiones.length ? `<h3>Información que pidió</h3>${peticiones.map((x) => `<div class="peticion-pasada"><b>${FG.diaCorto(x.dia)}</b>, ${x.para === "cliente" ? "al cliente" : x.para === "gestor" ? "al gestor de la cuenta" : ""}: ${FG.esc(x.texto.split("\n")[0])}
        <br><span class="suave">${x.dia_respuesta ? `Respuesta del ${FG.diaCorto(x.dia_respuesta)}:` : "Sin respuesta."}</span> ${FG.esc(x.respuesta || "")}</div>`).join("")}` : ""}
    </div>
    <div class="rejilla dos" style="margin-top: 14px">
      <div class="tarjeta"><h2>Su examen especial</h2>${campos.map(([k, t]) => `<h3>${t}</h3><p style="white-space: pre-wrap" class="pequeno">${FG.esc(p.expediente[k] || "—")}</p>
        ${avisos[k] && avisos[k].length ? `<div class="avisos">Estos datos no están en los hechos del caso: ${avisos[k].map(FG.esc).join(", ")}</div>` : ""}`).join("")}</div>
      <div class="tarjeta"><h2>Lo que dice el asistente</h2><span class="pie-informe">✓ ${FG.esc(inf.pie)}</span>
        <h3>En pocas palabras</h3>${sec.pocas.parrafos.map((x) => `<p class="pequeno" style="margin: 2px 0">${FG.esc(x)}</p>`).join("")}
        <h3>Lo que dicen los datos</h3>${sec.datos.preguntas.map((x) => `<p class="pequeno" style="margin: 2px 0"><b>${FG.esc(x.marca)}.</b> ${FG.esc(x.respuesta)}</p>`).join("")}
        <h3>Qué ha pasado</h3>${sec.ocurrido.parrafos.slice(0, 8).map((x) => `<p class="pequeno">${FG.esc(x)}</p>`).join("")}</div>
    </div>
    ${p.opcion === "comunicar" ? '<div class="tarjeta" style="margin-top: 14px" id="borrador-sepblac"><p class="suave">Preparando el borrador de la comunicación...</p></div>' : ""}
    <div class="tarjeta" style="margin-top: 14px" id="decision">
      ${p.puede_decidir ? `<h2>Tu decisión</h2>
        <textarea id="comentario" placeholder="Comentario para ${FG.esc(p.nombre_analista)} (obligatorio si la devuelves)"></textarea>
        <div class="fila" style="margin-top: 10px" id="botones"><button class="bien grande" id="aprobar">✓ Aprobar</button>
          <button class="peligro grande" id="devolver">Devolver a ${FG.esc(p.nombre_analista)}</button></div>`
      : `<p class="suave">${sesion.papel !== "responsable" ? "Solo un responsable puede decidir." : "Es una propuesta tuya: la decide otra persona."}</p>`}
    </div>`;
  if (p.opcion === "comunicar") {
    FG.get(`/api/casos/${p.caso}/comunicaciones`).then((k) => {
      const d = k.sepblac, caja2 = document.getElementById("borrador-sepblac");
      if (!caja2) return;
      caja2.innerHTML = `<div class="fila entre"><h2 style="margin: 0">El borrador de la comunicación al SEPBLAC</h2>
          <span class="pastilla ${d.completo ? "nivel-baja" : "nivel-media"}">${d.completo ? "Con todos los apartados" : "Faltan apartados del examen especial"}</span></div>
        <p class="pequeno suave">${FG.esc(d.aviso)} Si apruebas, lo pasas al formulario oficial y lo envías por sus cauces.</p>${FG.documento(d, `comunicacion_caso_${p.caso}.txt`)}`;
      FG.enlazarDocumentos(caja2);
    });
  }
  if (!p.puede_decidir) return;
  const decidir = async (decision) => {
    try {
      await FG.post(`/api/propuestas/${p.id}/decision`, { decision, comentario: document.getElementById("comentario").value });
      FG.avisar(decision === "aprobar" ? `Aprobada: el caso queda cerrado como "${o.titulo}".` : `Devuelta a ${p.nombre_analista} con tu comentario.`);
      elegida = null; await cargar(); await FG.cabecera("pendientes", () => cargar());
    } catch (e) { FG.avisar(e.message, true); }
  };
  document.getElementById("aprobar").onclick = () => {
    document.getElementById("botones").innerHTML = `<span>¿Aprobar "<b>${FG.esc(o.titulo)}</b>"? El caso quedará cerrado.</span>
      <button class="bien" id="si">Sí, aprobar</button><button id="no">Cancelar</button>`;
    document.getElementById("si").onclick = () => decidir("aprobar");
    document.getElementById("no").onclick = () => detalle();
  };
  document.getElementById("devolver").onclick = () => decidir("devolver");
}

(async () => {
  sesion = await FG.cabecera("pendientes", () => cargar());
  reglas = await FG.reglas();
  await cargar();
  FG.visitaPagina("pendientes", () => [
    { sel: "#lista", titulo: "Las propuestas", texto: "Cada propuesta de una analista espera aquí la decisión de un responsable." },
    { sel: "#detalle .opcion", titulo: "Qué propone y por qué", texto: "La salida que propone y su motivo, con su examen especial y lo que dice el asistente al lado, para ver si encaja con los hechos." },
    { sel: "#decision", titulo: "Tu decisión", texto: "Apruébala o devuélvela. Para devolverla hace falta un comentario. Nadie decide sobre una propuesta suya." },
  ]);
})();
