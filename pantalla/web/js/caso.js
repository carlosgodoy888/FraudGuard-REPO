// La ficha del caso, en cuatro pasos guiados: mirar, entender, escribir y proponer.
const id = Number(new URLSearchParams(location.search).get("id"));
let ficha = null, reglas = {}, informe = null, paso = null, elegida = null, resaltadas = new Set(), vista = "red";
let borrador = {}, porId = {}, conNumeros = false, leyendaEntera = false;
const OPCIONES = FG.OPCIONES;
const PASOS = [
  ["Mira qué ha pasado", "Las alertas y la red"],
  ["Entiende el caso", "El informe del asistente"],
  ["Escribe el examen especial", "Cuatro apartados"],
  ["Propón una decisión", "La aprueba otra persona"],
];
const APARTADOS = [
  ["hechos", "1. Hechos analizados", "Qué ha pasado, con las cifras de las alertas y de sus transferencias."],
  ["coherencia", "2. ¿Es coherente con lo que se sabe del cliente?", "Compáralo con su actividad de antes: lo habitual, sus cuentas de siempre, sus formas de pago."],
  ["informacion", "3. Información o documentos que se pedirían", "Al cliente no se le puede decir que se le está examinando (Ley 10/2010, artículo 24)."],
  ["conclusion", "4. Conclusión", "Tu valoración, con su porqué. Esta parte es tuya: el asistente no la escribe."],
];

// La visita guiada de cada paso (sale la primera vez que se llega a él)
const VISITAS = {
  mirar: [
    { sel: "#cabecera-caso", titulo: "El caso", texto: "Una cuenta con todas sus alertas: la cuenta, los patrones que han saltado (cada uno con su dibujo), el dinero que hay en juego y su prioridad." },
    { sel: "#pasos", titulo: "Cuatro pasos", texto: "El caso se trabaja en cuatro pasos. Se ponen en verde según los haces, y puedes ir y volver cuando quieras." },
    { sel: "#alertas", titulo: "Las alertas, en orden", texto: "Cada tarjeta es una alerta: qué patrón saltó, cuándo y la frase con los hechos. Púlsala y verás su camino en la red." },
    { sel: "#vistas", titulo: "La red y los detalles", texto: "La red dibuja por dónde va el dinero. Al lado tienes la cronología, las transferencias, lo que hacía la cuenta antes, los casos relacionados y el historial." },
    { sel: ".barra-pie button.principal", titulo: "Cuando lo hayas visto", texto: "Marca las alertas como vistas y pasa al paso 2: el asistente te explica el caso en sencillo." },
  ],
  entender: [
    { sel: "#i-pocas", titulo: "En pocas palabras", texto: "Lo principal del caso en una frase, y una línea por patrón: cuántas veces saltó y qué hizo el dinero." },
    { sel: "#i-datos", titulo: "Lo que dicen los datos", texto: "Compara lo de ahora con lo que hacía la cuenta antes. En naranja, lo que ha cambiado: no quiere decir sospechoso, sino que merece una pregunta." },
    { sel: "#i-dias", titulo: "Día a día", texto: "Cada alerta contada en una frase, por días. Con letras se lee mejor; si lo prefieres, cámbialo a los números de cuenta." },
    { sel: "#i-pocas .dato, #i-datos .dato", titulo: "Datos comprobados", texto: "Cada cifra resaltada en azul está en los hechos del caso. Púlsala y verás las transferencias de las que sale." },
    { sel: "#i-decidir", titulo: "Antes de decidir", texto: "Qué podría explicarlo de forma normal, qué comprobar y qué pedir. Desde aquí preparas la petición de información." },
  ],
  escribir: [
    { sel: ".campo", titulo: "El examen especial", texto: "La ley pide dejar el análisis por escrito. Son cuatro apartados; el último, la conclusión, es solo tuyo." },
    { sel: "#rellenar", titulo: "Un borrador para empezar", texto: "Rellena los apartados vacíos con lo que dice el informe del asistente. Después corrígelo con tus palabras." },
    { sel: "#peticion", titulo: "Pedir información", texto: "Si te falta algo, prepara la petición al gestor de la cuenta o al cliente. La pantalla te da el texto; tú lo envías por el canal del banco." },
    { sel: "#guardar", titulo: "Guardar", texto: "También se guarda al cambiar de paso. Si escribes una cifra que no está en los hechos del caso, te avisa." },
  ],
  proponer: [
    { sel: ".lista-control", titulo: "Lo que falta", texto: "Para proponer hacen falta todas las alertas vistas y los cuatro apartados escritos." },
    { sel: ".opciones-grandes", titulo: "Tres salidas", texto: "Archivar, vigilar la cuenta o comunicarla al SEPBLAC. Si eliges comunicar, verás el borrador de la comunicación." },
    { sel: "#motivo", titulo: "El motivo", texto: "Una o dos frases que expliquen por qué. Lo leerá el responsable." },
    { sel: "#proponer", titulo: "Decide otra persona", texto: "La propuesta va a un responsable, que la aprueba o la devuelve. Nadie aprueba lo que propone." },
  ],
};

// ---------- Carga y estado ----------

async function cargar(irAlPaso) {
  comunicaciones = null;
  try { ficha = await FG.get(`/api/casos/${id}`); }
  catch (e) {
    document.getElementById("cabecera-caso").innerHTML = `<h2>No se puede abrir</h2><p>${FG.esc(e.message)}</p>`;
    document.getElementById("pasos").innerHTML = document.getElementById("paso").innerHTML = "";
    return;
  }
  porId = Object.fromEntries(ficha.transferencias.map((t) => [t.id, t]));
  FGRed.nombres = ficha.nombres;
  if (irAlPaso) paso = irAlPaso;
  if (paso === null) paso = primerPasoPendiente();
  pintarCabecera(); pintarPasos(); pintarPaso();
}

function hechos() {
  const t = ficha.trabajo, e = t.estado.estado;
  return [ficha.sin_ver === 0, t.informe_pedido, !t.falta.some((f) => f.startsWith("Falta escribir")), ["propuesto", "cerrado"].includes(e)];
}

function primerPasoPendiente() {
  const h = hechos();
  if (h[3]) return 4;
  const i = h.findIndex((x) => !x);
  return i === -1 ? 4 : i + 1;
}

function irA(n) { paso = n; pintarPasos(); pintarPaso(); window.scrollTo({ top: 0, behavior: "smooth" }); }

// ---------- Cabecera y pasos ----------

function pintarCabecera() {
  const c = ficha.caso, t = ficha.trabajo.estado;
  document.title = `FraudGuard · ${c.cuenta}`;
  const periodo = c.desde.slice(0, 10) === c.hasta.slice(0, 10) ? FG.momento(c.desde) : `${FG.momento(c.desde)} → ${FG.momento(c.hasta)}`;
  document.getElementById("cabecera-caso").innerHTML = `
    <div class="cabecera-caso">
      <div>
        <div class="suave pequeno">Caso ${c.id} · puesto ${FG.numero(c.orden)} de la bandeja de hoy · banco ${FG.esc(c.banco)} · titular ${FG.esc(c.titular || "")}</div>
        <h1 class="mono" style="margin: 2px 0 6px">${FG.esc(c.cuenta)}</h1>
        <div>${c.reglas.map((r) => FG.patron(r, reglas)).join("")}</div>
      </div>
      <div class="cifras-mini">
        <div><span>Alertas hasta hoy</span><b>${FG.numero(ficha.total_alertas)}</b>${c.nuevas ? ` <span class="hoy-nuevo">+${c.nuevas} hoy</span>` : ""}</div>
        <div><span>Dinero implicado</span><b>${FG.dinero(c.importe)}</b></div>
        <div><span>Cuándo</span><b style="font-size: 14px">${periodo}</b></div>
      </div>
      <div style="text-align: right">
        <div>${FG.marcaEstado(t)} ${t.asignado ? `<span class="pequeno suave">· ${FG.esc(FG.USUARIOS[t.asignado])}</span>` : ""}</div>
        <div style="margin-top: 6px">${FG.marcaNivel(c)}</div>
        <div class="pequeno suave" style="margin-top: 4px">${FG.esc(c.motivo)}</div>
      </div>
    </div>
    ${t.nota ? `<div class="aviso-rojo" style="margin: 12px 0 0; padding: 8px 12px">${FG.esc(t.nota)}</div>` : ""}
    ${!ficha.trabajo.puede_trabajar ? `<div class="recordatorio" style="margin-bottom: 0">${FG.esc(ficha.trabajo.motivo)} Puedes mirarlo, pero no cambiarlo.</div>` : ""}`;
}

function pintarPasos() {
  const h = hechos();
  document.getElementById("pasos").innerHTML = PASOS.map(([titulo, sub], i) => `
    <div class="paso ${h[i] ? "hecho" : ""} ${paso === i + 1 ? "actual" : ""}" data-n="${i + 1}">
      <div class="bola">${h[i] ? "✓" : i + 1}</div><div class="texto"><b>${titulo}</b><span>${sub}</span></div>
    </div>`).join("");
  document.querySelectorAll(".paso").forEach((d) => d.onclick = () => irA(Number(d.dataset.n)));
}

function queHacer(n, titulo, texto) {
  return `<div class="que-hacer"><div class="icono">${n}</div><div><b>${titulo}</b><span class="pequeno">${texto}</span></div></div>`;
}

function pie(anterior, siguiente, extra = "") {
  return `<div class="barra-pie"><div class="fila">${anterior ? `<button data-ir="${anterior}">← Paso anterior</button>` : ""}${extra}</div>
    ${siguiente ? `<button class="principal grande" data-ir="${siguiente}">Siguiente: ${PASOS[siguiente - 1][0].toLowerCase()} →</button>` : ""}</div>`;
}

function enlazarPie(caja) {
  caja.querySelectorAll("button[data-ir]").forEach((b) => b.onclick = () => irA(Number(b.dataset.ir)));
}

function pintarPaso() {
  ({ 1: pasoMirar, 2: pasoEntender, 3: pasoEscribir, 4: pasoProponer })[paso]();
}

// ---------- Paso 1: mirar ----------

function pasoMirar() {
  const caja = document.getElementById("paso");
  const vistas = ficha.alertas.filter((a) => a.vista).length;
  caja.innerHTML = queHacer(1, "Mira qué ha pasado",
      "Pulsa cada alerta: verás su camino en la red y sus transferencias resaltadas. Márcala como vista cuando la entiendas.") + `
    <div class="dos-columnas">
      <div>
        <div class="fila entre" style="margin-bottom: 8px"><h2 style="margin: 0">Alertas, en orden</h2>
          <span class="pequeno suave">${FG.numero(vistas)} de ${FG.numero(ficha.total_alertas)} vistas</span></div>
        ${ficha.total_alertas > ficha.alertas.length ? `<div class="pequeno suave">Se enseñan las ${FG.numero(ficha.alertas.length)} primeras de ${FG.numero(ficha.total_alertas)}.</div>` : ""}
        <div class="quien-es-quien" id="quien">${quienEsQuien()}</div>
        <div class="linea-tiempo" id="alertas">${ficha.alertas.map(tarjetaAlerta).join("")}</div>
      </div>
      <div class="tarjeta">
        <div class="subpestanas" id="vistas">
          ${[["red", "Red del dinero"], ["crono", "Cronología"], ["transferencias", "Transferencias"], ["perfil", "Antes de las alertas"],
             ["relacionados", "Casos relacionados"], ["historial", "Historial"]].map(([k, t]) => `<button data-v="${k}" class="${vista === k ? "activa" : ""}">${t}</button>`).join("")}
        </div>
        <div id="vista"></div>
      </div>
    </div>` + pie(null, 2, ficha.trabajo.puede_trabajar && ficha.sin_ver ? '<button id="todas">Marcar todas como vistas</button>' : "");
  enlazarPie(caja);
  caja.querySelectorAll(".alerta").forEach((d) => d.onclick = (ev) => {
    if (ev.target.closest("button")) return;
    const n = Number(d.dataset.id);
    elegida = elegida === n ? null : n;
    resaltadas = new Set(elegida === null ? [] : ficha.alertas.find((a) => a.id === elegida).transferencias.map((t) => t.id));
    caja.querySelectorAll(".alerta").forEach((x) => x.classList.toggle("elegida", Number(x.dataset.id) === elegida));
    if (vista === "perfil" || vista === "relacionados" || vista === "historial") vista = "red";
    pintarVista();
  });
  caja.querySelectorAll("button[data-vista]").forEach((b) => b.onclick = () => marcarVistas([Number(b.dataset.vista)]));
  const todas = document.getElementById("todas");
  if (todas) todas.onclick = () => marcarVistas(null);
  caja.querySelectorAll("#vistas button").forEach((b) => b.onclick = () => { vista = b.dataset.v; pintarVista(); });
  enlazarQuien();
  pintarVista();
  FG.visitaPagina("caso-1", VISITAS.mirar);
}

function colorDeLaElegida() {
  const a = elegida !== null && ficha.alertas.find((x) => x.id === elegida);
  return a ? FG.familia(a.regla).color : undefined;
}

function quienEsQuien() {
  const n = ficha.nombres, cuentas = Object.keys(n);
  const lista = leyendaEntera ? cuentas.slice(1) : cuentas.slice(1, 13);
  return `<div class="fila entre"><span class="pequeno">${FG.nombre(ficha.caso.cuenta, n)} es <span class="mono">${FG.esc(ficha.caso.cuenta)}</span>; las demás, A, B, C... (el número sale al pasar el ratón)</span>
      <div class="segmentado"><button data-numeros="0" class="${conNumeros ? "" : "activa"}">Letras</button><button data-numeros="1" class="${conNumeros ? "activa" : ""}">Números</button></div></div>
    ${lista.length ? `<details ${leyendaEntera ? "open" : ""}><summary class="pequeno enlace" style="cursor: pointer; margin-top: 6px">Ver qué cuenta es cada letra</summary>
      <div class="leyenda-letras">${lista.map((c) => `<span>${FG.nombre(c, n)} <span class="mono">${FG.esc(c)}</span></span>`).join("")}
      ${cuentas.length - 1 > lista.length ? `<button class="enlace pequeno" id="leyenda-entera">y ${FG.numero(cuentas.length - 1 - lista.length)} más</button>` : ""}</div></details>` : ""}`;
}

function enlazarQuien() {
  const caja = document.getElementById("quien");
  caja.querySelectorAll("button[data-numeros]").forEach((b) => b.onclick = () => {
    conNumeros = b.dataset.numeros === "1";
    caja.innerHTML = quienEsQuien(); enlazarQuien();
    document.querySelectorAll("#alertas .alerta").forEach((d) => {
      const a = ficha.alertas.find((x) => x.id === Number(d.dataset.id));
      d.querySelector(".frase").innerHTML = FG.conNombres(a.frase, ficha.nombres, conNumeros);
    });
  });
  const entera = document.getElementById("leyenda-entera");
  if (entera) entera.onclick = () => { leyendaEntera = true; caja.innerHTML = quienEsQuien(); enlazarQuien(); };
}

function tarjetaAlerta(a) {
  const puede = ficha.trabajo.puede_trabajar, n = ficha.nombres;
  const ts = a.transferencias.filter((x) => porId[x.id]).map((x) => ({ ...porId[x.id], papel: x.papel }))
    .sort((p, q) => p.fecha_hora.localeCompare(q.fecha_hora));
  const camino = ts.slice(0, 5).map((t) => `<div class="t ${t.papel === "dispara" ? "dispara" : ""}" title="${t.papel === "dispara" ? "La transferencia que hace saltar la alerta" : "Una de las transferencias que la justifican"}">
      <span>${FG.momento(t.fecha_hora)}</span>${FG.nombre(t.origen, n)}<span class="suave">→</span>${FG.nombre(t.destino, n)}<span class="imp">${FG.dinero(t.importe_usd)}</span></div>`).join("");
  return `<div class="alerta ${a.id === elegida ? "elegida" : ""} ${a.vista ? "vista" : ""}" data-id="${a.id}">
    <div class="arriba"><span class="dibujo-patron" style="background: ${FG.familia(a.regla).fondo}">${FG.dibujo(a.regla, 58)}</span>
      <div><div class="titulo">${FG.esc(FG.corto(a.regla))}</div><div class="hora">${FG.momento(a.momento)} · ${FG.esc(a.regla)}${a.nueva ? ' · <span class="hoy-nuevo">nueva hoy</span>' : ""}</div>
        <div class="familia"><span class="familia-punto" style="background: ${FG.familia(a.regla).color}"></span>${FG.esc(FG.familia(a.regla).nombre)}</div></div></div>
    ${a.estado_regla === "en observación" ? `<div class="obs-nota">En observación: ${FG.esc(a.motivo_observacion)}</div>` : ""}
    <div class="frase">${FG.conNombres(a.frase, n, conNumeros)}</div>
    ${camino ? `<div class="camino">${camino}${ts.length > 5 ? `<div class="mas">y ${FG.veces(ts.length - 5, "transferencia")} más</div>` : ""}</div>` : ""}
    <div class="pie"><span>${FG.veces(ts.length, "transferencia")}; marcada, la que la hace saltar</span>
      ${a.vista ? '<span class="vista-boton hecha">✓ Vista</span>' : puede ? `<button class="vista-boton" data-vista="${a.id}">Marcar como vista</button>` : ""}</div>
  </div>`;
}

async function marcarVistas(ids) {
  try {
    const r = await FG.post(`/api/casos/${id}/vistas`, ids ? { alertas: ids } : { todas: true });
    if (!ids) FG.avisar(`${FG.numero(r.marcadas)} alertas marcadas como vistas.`);
    const antes = elegida;
    await cargar();
    elegida = antes;
    if (ficha.sin_ver === 0 && paso === 1) FG.avisar("Has visto todas las alertas. Sigue con el paso 2: entender el caso.");
  } catch (e) { FG.avisar(e.message, true); }
}

function pintarVista() {
  document.querySelectorAll("#vistas button").forEach((b) => b.classList.toggle("activa", b.dataset.v === vista));
  const caja = document.getElementById("vista");
  const caso = ficha.caso.cuenta;
  if (vista === "red") {
    FGRed.dibujar(caja, ficha.red, caso, elegida, (cuenta) => {
      const flechas = ficha.red.flechas.filter((f) => f.origen === cuenta || f.destino === cuenta);
      const sale = flechas.filter((f) => f.origen === cuenta).reduce((s, f) => s + f.importe, 0);
      const entra = flechas.filter((f) => f.destino === cuenta).reduce((s, f) => s + f.importe, 0);
      const otro = ficha.relacionados.find((r) => r.cuenta === cuenta);
      document.getElementById("info-punto").innerHTML = `${FG.nombre(cuenta, ficha.nombres)} <span class="cu">${FG.esc(cuenta)}</span> envía ${FG.dinero(sale)} y recibe ${FG.dinero(entra)} en este caso
        ${otro ? ` · tiene su propio caso: <a href="/caso.html?id=${otro.id}">caso ${otro.id}</a> (${FG.esc(FG.textoEstado(otro))})` : ""}
        ${ficha.perfil && ficha.perfil.habituales.includes(cuenta) ? " · era una de sus cuentas habituales" : ""}`;
    }, colorDeLaElegida());
  } else if (vista === "crono") {
    FGRed.cronologia(caja, ficha.transferencias, ficha.alertas, caso, elegida);
  } else if (vista === "transferencias") {
    const cuenta = (c) => `${FG.nombre(c, ficha.nombres)} <span class="cu pequeno">${FG.esc(c)}</span>`;
    caja.innerHTML = `<p class="pequeno suave">Las ${FG.numero(ficha.transferencias.length)} transferencias que justifican las alertas. El importe va en dólares y la columna Moneda dice en qué moneda se pagó.
        ${resaltadas.size ? "Resaltadas, las de la alerta o el dato elegido." : ""}</p>
      <div class="tabla-marco" style="max-height: 520px"><table>
        <thead><tr><th>Cuándo</th><th>Sale de</th><th>Llega a</th><th class="num">Importe</th><th>Moneda</th><th>Forma de pago</th></tr></thead>
        <tbody>${ficha.transferencias.map((t) => `<tr id="t-${t.id}" class="${resaltadas.has(t.id) ? "resaltada" : ""}">
          <td class="sin-cortar">${FG.momento(t.fecha_hora)}</td><td>${cuenta(t.origen)}</td><td>${cuenta(t.destino)}</td>
          <td class="num"><b>${FG.dinero(t.importe_usd)}</b></td>
          <td>${FG.esc(FG.moneda(t.moneda_pago))}${t.moneda_recibida !== t.moneda_pago ? " → " + FG.esc(FG.moneda(t.moneda_recibida)) : ""}</td>
          <td>${FG.esc(FG.forma(t.formato_pago))}</td></tr>`).join("")}</tbody></table></div>`;
    const primera = caja.querySelector("tr.resaltada");
    if (primera) primera.scrollIntoView({ block: "center" });
  } else if (vista === "perfil") {
    caja.innerHTML = antesYAhora();
  } else if (vista === "relacionados") {
    const r = ficha.relacionados;
    caja.innerHTML = `<p class="pequeno suave">Otros casos abiertos hasta hoy cuya cuenta sale en este.</p>
      ${r.length ? `<div class="tabla-marco"><table><tbody>${r.map((x) => `<tr class="clic" onclick="location.href='/caso.html?id=${x.id}'">
        <td>${FG.marcaNivel(x)}</td><td><span class="mono">${FG.esc(x.cuenta)}</span></td><td>${x.reglas.map((g) => FG.patron(g, reglas)).join("")}</td>
        <td>${FG.marcaEstado(x)}</td><td class="flecha-fila">›</td></tr>`).join("")}</tbody></table></div>` : '<p class="suave">Ninguno.</p>'}`;
  } else if (vista === "historial") {
    caja.innerHTML = '<p class="suave">Cargando...</p>';
    FG.get(`/api/casos/${id}/registro`).then((r) => {
      const c = r.cadena;
      caja.innerHTML = `<p class="${c.integro ? "cadena-bien" : "cadena-mal"}">${c.integro ? `✓ Registro íntegro: ${FG.numero(c.filas)} apuntes comprobados.`
          : `✗ El registro se rompe en el apunte ${c.rota_en}: ${FG.esc(c.motivo)}.`}</p>
        ${r.filas.length ? `<div class="momento-lista">${r.filas.map((f) => `<div><div class="cuando">${f.momento.replace("T", " ")} · día ${f.dia ? FG.diaCorto(f.dia) : ""}</div>
          <b>${FG.esc(f.nombre)}</b>: ${FG.esc(f.accion)}${resumenCambio(f.despues)}</div>`).join("")}</div>` : '<p class="suave">Todavía no se ha hecho nada en este caso.</p>'}`;
    });
  }
}

function resumenCambio(v) {
  if (!v) return "";
  const partes = Object.entries(v).filter(([k]) => !["estado", "asignado"].includes(k))
    .map(([k, x]) => `${FG.esc(k)}: ${FG.esc(typeof x === "string" && x.length > 90 ? x.slice(0, 90) + "…" : x)}`);
  return partes.length ? `<div class="pequeno suave">${partes.join(" · ")}</div>` : "";
}

function antesYAhora() {
  const p = ficha.perfil, c = ficha.caso;
  if (!p) return '<p class="suave">No hay datos de su actividad anterior.</p>';
  const enAlertas = new Set(ficha.alertas.flatMap((a) => a.cuentas));
  const habituales = p.habituales.filter((x) => enAlertas.has(x));
  return `<div class="antes-ahora">
    <div class="antes"><b>Antes: lo habitual</b><div class="pequeno suave">Los ${p.dias_de_historia} días anteriores a su primera alerta</div>
      <ul class="pequeno">
        <li>Envió <b>${FG.numero(p.envios)}</b> transferencias (${FG.numero(p.envios_por_dia, 1)} al día) a <b>${FG.numero(p.destinos_distintos)}</b> cuentas</li>
        <li>De <b>${p.importe_medio_envio === null ? "—" : FG.dinero(p.importe_medio_envio)}</b> de media</li>
        <li>Recibió <b>${FG.numero(p.recibos)}</b> de <b>${FG.numero(p.ordenantes_distintos)}</b> cuentas</li>
        <li>Con ${p.formas_de_pago.map((f) => FG.esc(FG.forma(f))).join(", ") || "—"}, en ${p.monedas.map((m) => FG.esc(FG.moneda(m))).join(", ") || "—"}</li>
      </ul></div>
    <div class="ahora"><b>Ahora: lo que ha saltado</b><div class="pequeno suave">Desde su primera alerta hasta hoy</div>
      <ul class="pequeno">
        <li><b>${FG.numero(ficha.total_alertas)}</b> alertas de <b>${c.reglas.length}</b> patrones</li>
        <li><b>${FG.numero(ficha.transferencias.length)}</b> transferencias por <b>${FG.dinero(c.importe)}</b></li>
        <li>${habituales.length ? `<b>${habituales.length}</b> de sus cuentas habituales salen en las alertas` : "Ninguna de sus cuentas habituales sale en las alertas"}</li>
      </ul></div>
  </div>
  ${p.habituales.length ? `<h3>Sus cuentas habituales (a las que más envió)</h3><div>${p.habituales.map((x) => `<span class="cu" style="margin-right: 6px">${FG.esc(x)}</span>${enAlertas.has(x) ? '<span class="pastilla nivel-media" style="margin-right: 10px">sale en las alertas</span>' : ""}`).join(" ")}</div>` : ""}
  <p class="pequeno suave" style="margin-top: 10px">Calculado con sus transferencias, sin etiquetas. Sirve para el apartado 2 del examen especial.</p>`;
}

// ---------- Paso 2: entender ----------

function conDatos(texto, datos, desde = 0) {
  let html = "", i = desde;
  for (const d of (datos || []).filter((x) => x.inicio >= desde)) {
    html += FG.esc(texto.slice(i, d.inicio));
    html += `<span class="dato ${d.respaldo ? "" : "sin"}" data-t="${d.transferencias.join(",")}" title="${d.respaldo ? "Está en los hechos del caso: púlsalo para ver de dónde sale" : "No está en los hechos del caso"}">${FG.esc(texto.slice(d.inicio, d.fin))}</span>`;
    i = d.fin;
  }
  return html + FG.esc(texto.slice(i));
}

async function pedirInforme() {
  try {
    informe = await FG.post(`/api/casos/${id}/explicar`);
    ficha.trabajo.informe_pedido = true;
    pintarPasos();
  } catch (e) { FG.avisar(e.message, true); }
}

const mayuscula = (t) => t ? t[0].toUpperCase() + t.slice(1) : "";
const trozos = (texto) => texto.split(/; /).map((x) => mayuscula(x.replace(/\.$/, "")));
const sinRepetir = (lista) => [...new Set(lista)];

function comoSeHace() {
  const pasos = (FG._ayuda && FG._ayuda.como_se_hace) || [];
  const titulos = ["Coge los hechos", "Rellena las plantillas", "Comprueba cada dato"];
  return `<div class="como-se-hace">${pasos.map((t, i) => `<div><div class="num">${i + 1}</div><b>${titulos[i]}</b><p>${FG.esc(t)}</p></div>`).join("")}</div>`;
}

function pasoEntender() {
  const caja = document.getElementById("paso");
  const cabeza = queHacer(2, "Entiende el caso",
    "El asistente te cuenta en sencillo qué ha pasado, qué ha cambiado respecto a antes y qué conviene mirar. No decide nada: eso lo haces tú.");
  if (!informe) {
    caja.innerHTML = cabeza + `<div class="tarjeta explicar">
        <div>
          <h2>El asistente te explica el caso</h2>
          <p class="suave">En un momento: qué ha pasado en pocas palabras, lo que dicen los datos comparado con antes, el día a día y qué comprobar antes de decidir.</p>
          <button class="principal grande" id="explicar">✦ Explicar el caso</button>
          <p class="pequeno suave" style="margin-top: 10px">Hecho con plantillas a partir de los hechos del caso. No usa inteligencia artificial.</p>
        </div>
        <div><b class="pequeno suave">Cómo lo hace</b>${comoSeHace()}</div>
      </div>` + pie(1, 3);
    enlazarPie(caja);
    document.getElementById("explicar").onclick = async () => { await pedirInforme(); pasoEntender(); };
    return;
  }
  if (!informe.se_enseña) {
    caja.innerHTML = cabeza + `<div class="pie-informe mal">${FG.esc(informe.pie)}</div>
      <ul>${informe.sin_respaldo.map((d) => `<li>${FG.esc(d.dato)} (${FG.esc(d.seccion)})</li>`).join("")}</ul>` + pie(1, 3);
    enlazarPie(caja);
    return;
  }
  const s = Object.fromEntries(informe.secciones.map((x) => [x.id, x]));
  const puede = ficha.trabajo.puede_trabajar;
  caja.innerHTML = cabeza + `<div class="tarjeta informe">
      <div class="informe-cabeza"><span class="etiqueta-ia">✦ Informe del asistente · hecho con plantillas, sin inteligencia artificial</span>
        <span class="pie-informe">✓ ${FG.esc(informe.pie)}</span></div>
      <section id="i-pocas"><h2>En pocas palabras</h2>${bloquePocas(s.pocas)}</section>
      <section id="i-datos"><h2>Lo que dicen los datos <span class="sub">Comparado con lo que hacía la cuenta antes de su primera alerta</span></h2>${bloqueDatos(s.datos)}</section>
      <section id="i-dias"><h2>Qué ha pasado, día a día</h2><div id="dia-a-dia"></div></section>
      ${s.encajan ? `<section><h2>Cómo encajan <span class="sub">${FG.esc(s.encajan.nota)}</span></h2><div class="encajan">${s.encajan.parrafos.map((x, j) => `<p style="margin: 2px 0">${conDatos(x, s.encajan.datos[j])}</p>`).join("")}</div></section>` : ""}
      <section id="i-reglas"><h2>Por qué llama la atención</h2><div class="reglas-compactas">${informe.tarjetas.map(reglaCompacta).join("")}</div></section>
      <section id="i-decidir"><h2>Antes de decidir</h2>${bloqueDecidir()}</section>
      <section><details class="plegable"><summary>Lo que dice la norma</summary>${s.norma.parrafos.map((x) => `<p class="pequeno" style="margin-top: 8px">${FG.esc(x)}</p>`).join("")}</details></section>
      <section><details class="plegable"><summary>Cómo se ha hecho este informe</summary><div style="margin-top: 10px">${comoSeHace()}</div></details></section>
      <div class="aviso-gris" style="margin-top: 16px">${FG.esc(informe.aviso_final)} Los datos resaltados en azul están comprobados: pulsa uno para ver sus transferencias.</div>
      ${puede ? `<div class="fila" style="margin-top: 12px"><button data-copiar="hechos">Copiar los hechos al expediente</button>
        <button data-copiar="informacion">Copiar lo que se pediría al expediente</button></div>` : ""}
    </div>` + pie(1, 3);
  enlazarPie(caja);
  pintarDiaADia(s, "letras");
  enlazarDatos(caja);
  const ir = document.getElementById("a-peticion");
  if (ir) ir.onclick = () => { irA(3); setTimeout(() => { const t = document.getElementById("peticion"); if (t) t.scrollIntoView({ block: "start", behavior: "smooth" }); }, 60); };
  caja.querySelectorAll("button[data-copiar]").forEach((b) => b.onclick = () => {
    const destino = b.dataset.copiar;
    const actual = borrador[destino] !== undefined ? borrador[destino] : (ficha.trabajo.expediente[destino] || "");
    borrador[destino] = (actual ? actual + "\n\n" : "") + informe.borrador[destino];
    FG.avisar(`Copiado en el apartado "${destino === "hechos" ? "Hechos analizados" : "Información que se pediría"}". Revísalo en el paso 3 y guárdalo.`);
  });
  FG.visitaPagina("caso-2", VISITAS.entender);
}

function enlazarDatos(caja) {
  caja.querySelectorAll(".dato").forEach((d) => d.onclick = () => {
    const ids = d.dataset.t ? d.dataset.t.split(",").map(Number) : [];
    if (!ids.length) { FG.avisar("Este dato sale de las cifras del caso, no de una transferencia concreta."); return; }
    elegida = null; resaltadas = new Set(ids); vista = "transferencias"; irA(1);
  });
}

function bloquePocas(p) {
  const lineas = p.reglas.map((r, j) => {
    if (!r) return "";
    const n = ficha.alertas_por_regla[r] || 0, obs = reglas[r] && reglas[r].estado !== "aprobada";
    return `<div class="linea-patron"><span class="dibujo-patron">${FG.dibujo(r, 64)}</span>
      <div class="veces">${n === 1 ? "1 vez" : FG.numero(n) + " veces"}<small>${FG.esc(FG.corto(r))}</small></div>
      <div>${FG.esc(mayuscula(p.fijos[j]))}.${obs ? '<span class="obs-marca">en observación</span>' : ""}</div></div>`;
  }).join("");
  return `<p class="titular-caso">${conDatos(p.parrafos[0], p.datos[0])}</p><div class="lineas-patron">${lineas}</div>`;
}

function bloqueDatos(d) {
  return `<div class="preguntas">${d.preguntas.map((x, j) => `<div class="pregunta ${x.atencion ? "atencion" : x.atencion === false ? "igual" : ""}">
      <div class="q">${FG.esc(x.pregunta)}</div><div class="marca">${FG.esc(x.marca)}</div><p>${conDatos(x.respuesta, d.datos[j])}</p></div>`).join("")}</div>
    <p class="nota-suave">En naranja, lo que ha cambiado respecto a antes. Distinto no quiere decir sospechoso: es lo que merece una pregunta.</p>`;
}

function pintarDiaADia(s, modo) {
  const caja = document.getElementById("dia-a-dia");
  const letras = modo === "letras", d = letras ? s.sencillo : s.ocurrido;
  const grupos = [];
  d.parrafos.forEach((texto, j) => {
    let cuando, regla, desde = 0;
    if (letras) { cuando = d.momentos[j]; regla = d.reglas[j]; }
    else {
      const m = texto.match(/^(\d\d)\/(\d\d) a las (\d\d:\d\d), ([^:]+): /);
      if (!m) { grupos.push({ dia: null, sucesos: [{ texto, datos: d.datos[j], desde: 0 }] }); return; }
      cuando = `${ficha.caso.desde.slice(0, 4)}-${m[2]}-${m[1]} ${m[3]}`; regla = m[4]; desde = m[0].length;
    }
    const dia = cuando.slice(0, 10);
    if (!grupos.length || grupos[grupos.length - 1].dia !== dia) grupos.push({ dia, sucesos: [] });
    grupos[grupos.length - 1].sucesos.push({ hora: cuando.slice(11, 16), regla, texto, datos: d.datos[j], desde });
  });
  const resto = letras && s.ocurrido.parrafos.length && s.ocurrido.parrafos[s.ocurrido.parrafos.length - 1].startsWith("Y ")
    ? s.ocurrido.parrafos[s.ocurrido.parrafos.length - 1] : "";
  caja.innerHTML = `<div class="fila" style="margin-bottom: 8px"><div class="segmentado" id="modo-dias">
        <button data-m="letras" class="${letras ? "activa" : ""}">Con letras</button><button data-m="cuentas" class="${letras ? "" : "activa"}">Con los números de cuenta</button></div>
      <span class="pequeno suave">${letras ? '"La cuenta" es la del caso; A, B, C... son las demás, en el orden en que aparecen.' : "Como en los datos, con cada cuenta escrita entera."}</span></div>
    ${letras && informe.leyenda.length ? `<div class="leyenda-letras">${informe.leyenda.slice(0, 30).map((l) => `<span><b>${l.letra}</b> = <span class="mono">${FG.esc(l.cuenta)}</span></span>`).join("")}${informe.leyenda.length > 30 ? `<span>y ${informe.leyenda.length - 30} más</span>` : ""}</div>` : ""}
    <div class="dia-a-dia">${grupos.map((g) => `<div class="dia-grupo">${g.dia ? `<div class="dia-titulo">${mayuscula(FG.diaLargo(g.dia))}</div>` : ""}
      ${g.sucesos.map((x) => `<div class="suceso"><span class="hora">${x.hora || ""}</span>${x.regla ? `<span class="dibujo-patron">${FG.dibujo(x.regla, 44)}</span>` : "<span></span>"}
        <div>${x.regla ? `<b>${FG.esc(FG.corto(x.regla))}</b>` : ""}<p>${conDatos(x.texto, x.datos, x.desde)}</p></div></div>`).join("")}</div>`).join("")}</div>
    ${resto ? `<p class="nota-suave">${FG.esc(resto)} Se cuentan una a una las ${FG.numero(d.parrafos.length)} primeras.</p>` : ""}`;
  caja.querySelectorAll("#modo-dias button").forEach((b) => b.onclick = () => { pintarDiaADia(s, b.dataset.m); enlazarDatos(caja); });
  enlazarDatos(caja);
}

function reglaCompacta(t) {
  const obs = t.estado !== "aprobada";
  return `<div class="regla-compacta ${obs ? "obs" : ""}">
    <div class="cabeza"><span class="dibujo-patron">${FG.dibujo(t.nombre, 72)}</span>
      <div><b>${FG.esc(FG.corto(t.nombre))}</b><div class="pequeno suave">${FG.esc(t.nombre)} · ${FG.esc(t.titulo)}</div></div>
      ${t.de_cada ? `<span class="acierta" title="En el examen con HI-Large, de cada ${FG.numero(t.de_cada, t.de_cada % 1 ? 1 : 0)} transferencias que marcó, una era blanqueo">acierta 1 de cada ${FG.numero(t.de_cada, t.de_cada % 1 ? 1 : 0)}</span>` : obs ? '<span class="acierta obs">en observación</span>' : ""}</div>
    <p class="en-sencillo">${FG.esc(mayuscula(t.en_sencillo))}.</p>
    <p class="pequeno">${FG.esc(t.por_que)}</p>
    ${obs ? `<p class="pequeno" style="color: var(--obs)">En observación: ${FG.esc(t.motivo)}</p>` : ""}
    <details><summary>Qué busca exactamente</summary><p class="pequeno" style="margin-top: 6px">${FG.esc(t.que_busca)}</p>
      <p class="pequeno suave">Indicador: ${FG.esc(t.indicador)}${t.pendiente ? " (con nuestras palabras; falta copiar el texto oficial del catálogo)" : ""}.</p></details>
  </div>`;
}

function bloqueDecidir() {
  const t = informe.tarjetas;
  const porPatron = (campo) => t.map((x) => `<div class="por-patron"><b>${FG.esc(FG.corto(x.nombre))}</b>
      <ul>${trozos(x[campo]).map((y) => `<li>${FG.esc(y)}</li>`).join("")}</ul></div>`).join("");
  const pedir = sinRepetir(t.map((x) => x.pedir.replace(/\.$/, "")));
  return `<div class="antes-de-decidir">
      <div class="normal"><h3>Podría tener una explicación normal</h3>${porPatron("legitimas")}
        <p class="nota-suave">Si los datos o el cliente lo confirman, el caso se puede archivar con ese motivo.</p></div>
      <div class="mirar"><h3>Qué comprobar</h3>${porPatron("comprobar")}
        <h3>Qué se podría pedir</h3><ul>${pedir.map((x) => `<li>${FG.esc(x)}</li>`).join("")}</ul>
        ${ficha.trabajo.puede_trabajar ? '<button id="a-peticion">Preparar la petición de información →</button>' : ""}</div>
    </div>`;
}

// ---------- Paso 3: escribir ----------

function valor(k) { return borrador[k] !== undefined ? borrador[k] : (ficha.trabajo.expediente[k] || ""); }

function pasoEscribir() {
  const caja = document.getElementById("paso"), t = ficha.trabajo, lectura = !t.puede_trabajar;
  const escritos = APARTADOS.filter(([k]) => valor(k).trim()).length;
  const guardado = t.expediente.actualizado ? `Guardado por ${FG.esc(FG.USUARIOS[t.expediente.autor])} el ${t.expediente.actualizado.replace("T", " ")}` : "Sin guardar todavía";
  caja.innerHTML = queHacer(3, "Escribe el examen especial",
      "La ley pide dejar por escrito el análisis (artículo 17). Empieza con un borrador hecho con el informe y corrígelo con tus palabras; la conclusión es solo tuya.") + `
    <div class="dos-columnas" style="grid-template-columns: minmax(0, 1fr) 420px">
      <div class="tarjeta">
        <div class="fila entre"><div style="min-width: 240px; flex: 1"><b>${escritos} de 4 apartados escritos</b>
          <div class="progreso" style="margin-top: 6px"><i style="width: ${25 * escritos}%"></i></div></div>
          ${lectura ? "" : '<button id="rellenar">✦ Rellenar con un borrador del informe</button>'}</div>
        <div style="margin-top: 16px">${APARTADOS.map(([k, titulo, ayuda]) => `<div class="campo">
          <label for="e-${k}">${titulo}</label><div class="ayuda">${ayuda}</div>
          <textarea id="e-${k}" ${lectura ? "disabled" : ""} rows="${k === "hechos" ? 7 : 4}">${FG.esc(valor(k))}</textarea>
          ${t.avisos[k] && t.avisos[k].length ? `<div class="avisos">Estos datos no están en los hechos del caso: ${t.avisos[k].map(FG.esc).join(", ")}</div>` : ""}
        </div>`).join("")}</div>
        <div class="fila entre"><span class="suave pequeno">${guardado}</span>${lectura ? "" : '<button class="principal" id="guardar">Guardar</button>'}</div>
      </div>
      <div class="tarjeta" id="peticion">${tarjetaPeticion(lectura)}</div>
    </div>` + pie(2, 4);
  enlazarPie(caja);
  APARTADOS.forEach(([k]) => { const el = document.getElementById("e-" + k); el.oninput = () => (borrador[k] = el.value); });
  const guardar = document.getElementById("guardar");
  if (guardar) guardar.onclick = () => guardarExpediente(true);
  const rellenar = document.getElementById("rellenar");
  if (rellenar) rellenar.onclick = async () => {
    if (!informe) await pedirInforme();
    if (!informe) return;
    let n = 0;
    for (const [k] of APARTADOS) if (!valor(k).trim() && informe.borrador[k]) { borrador[k] = informe.borrador[k]; n++; }
    FG.avisar(n ? `Borrador puesto en ${n === 1 ? "el apartado vacío" : n + " apartados vacíos"}. Revísalo, escribe la conclusión y guarda.` : "Los apartados ya tenían texto: no se ha cambiado nada.");
    pasoEscribir();
  };
  enlazarPeticion(lectura);
  // Antes de cambiar de paso, se guarda lo escrito
  caja.querySelectorAll("button[data-ir]").forEach((b) => b.onclick = async () => {
    if (!lectura && Object.keys(borrador).length) await guardarExpediente(false);
    irA(Number(b.dataset.ir));
  });
  FG.visitaPagina("caso-3", VISITAS.escribir);
}

async function guardarExpediente(avisar) {
  try {
    const datos = Object.fromEntries(APARTADOS.map(([k]) => [k, valor(k)]));
    ficha.trabajo = await FG.put(`/api/casos/${id}/expediente`, datos);
    borrador = {}; comunicaciones = null;
    if (avisar) FG.avisar("Expediente guardado.");
    pintarCabecera(); pintarPasos();
    if (paso === 3) pasoEscribir();
  } catch (e) { FG.avisar(e.message, true); }
}

async function informacion(accion, texto, para) {
  try {
    ficha.trabajo = await FG.post(`/api/casos/${id}/informacion`, { accion, texto, para });
    comunicaciones = null;
    FG.avisar(accion === "pedir" ? "Apuntado: el caso queda esperando la respuesta." : "Respuesta apuntada: el caso vuelve a estudio.");
    pintarCabecera(); pasoEscribir();
  } catch (e) { FG.avisar(e.message, true); }
}

// ---------- Pedir información: al gestor de la cuenta o al cliente ----------

let comunicaciones = null, destino = null;

async function cargarComunicaciones() {
  if (!comunicaciones) comunicaciones = await FG.get(`/api/casos/${id}/comunicaciones`);
  return comunicaciones;
}

const DESTINOS = { gestor: "del gestor de la cuenta", cliente: "del cliente" };

function tarjetaPeticion(lectura) {
  const t = ficha.trabajo, pet = t.peticiones, ultima = pet[pet.length - 1];
  const esperando = t.estado.estado === "esperando información";
  const pasadas = pet.filter((x) => x.dia_respuesta).map((x) => `<div class="peticion-pasada"><b>${FG.diaCorto(x.dia)}</b>, pedida ${x.para ? "al " + (x.para === "gestor" ? "gestor" : "cliente") : ""}:
      ${FG.esc(x.texto.split("\n")[0])}<br><span class="suave">Respuesta del ${FG.diaCorto(x.dia_respuesta)}:</span> ${FG.esc(x.respuesta || "—")}</div>`).join("");
  let cuerpo;
  if (esperando && ultima) {
    cuerpo = `<div class="aviso-amarillo">Esperando la respuesta ${DESTINOS[ultima.para] || ""} desde el ${FG.diaCorto(ultima.dia)}.</div>
      <details class="plegable" style="margin: 8px 0"><summary>Lo que se pidió</summary><pre class="documento">${FG.esc(ultima.texto)}</pre></details>
      <label for="recibido">¿Qué ha respondido?</label>
      <textarea id="recibido" rows="3" placeholder="Resume la respuesta: qué ha contado o qué documentos ha mandado" ${lectura ? "disabled" : ""}></textarea>
      <button class="principal" id="recibida" style="margin-top: 8px" ${lectura ? "disabled" : ""}>Apuntar la respuesta</button>`;
  } else {
    cuerpo = `<p class="pequeno suave">Si te falta algo para decidir, pídelo. Elige a quién:</p>
      <div class="destinos">
        <button class="destino ${destino === "gestor" ? "elegido" : ""}" data-destino="gestor" ${lectura ? "disabled" : ""}><b>Al gestor de la cuenta</b><span>Dentro del banco. Sabe a qué se dedica el cliente.</span></button>
        <button class="destino ${destino === "cliente" ? "elegido" : ""}" data-destino="cliente" ${lectura ? "disabled" : ""}><b>Al cliente</b><span>Como una revisión normal, sin decirle que se le examina.</span></button>
      </div><div id="carta"></div>`;
  }
  return `<h2>Pedir información</h2>${cuerpo}${pasadas ? `<h3>Peticiones anteriores</h3>${pasadas}` : ""}
    <div class="recordatorio">Al cliente nunca se le dice que se le examina ni por qué (Ley 10/2010, artículo 24).</div>`;
}

async function pintarCarta(lectura) {
  const caja = document.getElementById("carta");
  if (!caja || !destino) return;
  caja.innerHTML = '<p class="suave pequeno">Preparando el borrador...</p>';
  const c = (await cargarComunicaciones())[destino];
  caja.innerHTML = `<div class="carta-cabeza"><b>Para:</b> ${FG.esc(c.titulo)} · <b>Asunto:</b> ${FG.esc(c.asunto)}</div>
    <textarea id="carta-texto" rows="13" ${lectura ? "disabled" : ""}>${FG.esc(c.texto)}</textarea>
    <div class="aviso-amarillo">${FG.esc(c.aviso)}</div>
    <div class="fila"><button id="copiar-carta">Copiar el texto</button>
      <button class="principal" id="enviar-carta" ${lectura ? "disabled" : ""}>Ya la he enviado: dejar el caso en espera</button></div>
    <p class="pequeno suave" style="margin-top: 6px">La pantalla no envía nada: copia el texto, corrígelo si quieres y mándalo por el canal del banco. Al marcarlo, queda en el registro.</p>`;
  document.getElementById("copiar-carta").onclick = () => FG.copiar(document.getElementById("carta-texto").value);
  const enviar = document.getElementById("enviar-carta");
  if (enviar) enviar.onclick = () => informacion("pedir", document.getElementById("carta-texto").value, destino);
}

function enlazarPeticion(lectura) {
  document.querySelectorAll("button[data-destino]").forEach((b) => b.onclick = () => {
    destino = b.dataset.destino;
    document.querySelectorAll("button[data-destino]").forEach((x) => x.classList.toggle("elegido", x === b));
    pintarCarta(lectura);
  });
  const recibida = document.getElementById("recibida");
  if (recibida) recibida.onclick = () => informacion("recibida", document.getElementById("recibido").value);
  if (destino) pintarCarta(lectura);
}

// ---------- Paso 4: proponer ----------

function cabezaSepblac(d) {
  return `<div class="fila entre"><b>Así quedaría el borrador de la comunicación al SEPBLAC</b>
      <span class="pastilla ${d.completo ? "nivel-baja" : "nivel-media"}">${d.completo ? "Con todos los apartados" : "Faltan apartados del examen especial"}</span></div>
    <p class="pequeno suave" style="margin: 4px 0 0">${FG.esc(d.aviso)} Se rellena con los hechos del caso y con lo que has escrito.</p>`;
}

async function pintarDocumentos(opcion) {
  const caja = document.getElementById("documentos");
  if (!caja) return;
  const k = await cargarComunicaciones();
  caja.innerHTML = `${opcion === "comunicar" ? `<div class="tarjeta" style="margin-top: 14px">${cabezaSepblac(k.sepblac)}${FG.documento(k.sepblac, `comunicacion_caso_${id}.txt`)}
      <p class="pequeno suave">El representante ante el SEPBLAC la pasa al formulario oficial y la envía por sus cauces (artículo 18). Si después el SEPBLAC pide más datos, están en el expediente.</p></div>` : ""}
    <div class="tarjeta" style="margin-top: 14px"><details class="plegable"><summary>El expediente completo del caso, para guardarlo</summary>
      <p class="pequeno suave" style="margin-top: 8px">Los cuatro apartados, las gestiones, las decisiones y el registro. Se conserva diez años (artículo 25).</p>
      ${FG.documento(k.expediente, `expediente_caso_${id}.txt`)}</details></div>`;
  FG.enlazarDocumentos(caja);
}

function pasoProponer() {
  const caja = document.getElementById("paso"), t = ficha.trabajo, e = t.estado;
  const historial = t.propuestas.length ? `<div class="tarjeta" style="margin-top: 14px"><h2>Propuestas de este caso</h2><div class="momento-lista">
    ${t.propuestas.map((p) => `<div><div class="cuando">${FG.diaCorto(p.dia)} · ${FG.esc(FG.USUARIOS[p.analista])} propone</div><b>${FG.esc(OPCIONES[p.opcion].titulo)}</b>: "${FG.esc(p.motivo)}"
      <div class="pequeno ${p.estado === "devuelta" ? "" : "suave"}" ${p.estado === "devuelta" ? 'style="color: var(--alta)"' : ""}>${p.estado === "pendiente" ? "Pendiente de decidir"
        : p.estado === "aprobada" ? `Aprobada por ${FG.esc(FG.USUARIOS[p.responsable])}` : `Devuelta por ${FG.esc(FG.USUARIOS[p.responsable])}: "${FG.esc(p.comentario)}"`}</div></div>`).join("")}
    </div></div>` : "";
  if (e.estado === "propuesto" || e.estado === "cerrado") {
    const p = t.propuestas[t.propuestas.length - 1];
    const o = OPCIONES[e.estado === "cerrado" ? e.resultado : p.opcion];
    caja.innerHTML = `<div class="tarjeta resultado">
        <div class="icono">${o.icono}</div>
        <h2>${e.estado === "cerrado" ? "Caso cerrado: " + FG.esc(o.titulo) : "Propuesta enviada: " + FG.esc(o.titulo)}</h2>
        <p class="suave">${e.estado === "cerrado" ? FG.esc(o.texto) : "Espera la decisión de un responsable. Mientras, el caso no se puede cambiar."}</p>
        <a class="boton" href="/bandeja.html">Volver a la bandeja</a>
      </div><div id="documentos"></div>` + historial;
    pintarDocumentos(e.estado === "cerrado" ? e.resultado : p.opcion);
    return;
  }
  const lectura = !t.puede_trabajar;
  const checks = [[ficha.sin_ver === 0, `Todas las alertas vistas${ficha.sin_ver ? ` (faltan ${FG.numero(ficha.sin_ver)})` : ""}`, 1],
                  [t.informe_pedido, "Informe del asistente leído (recomendable)", 2],
                  [!t.falta.some((f) => f.startsWith("Falta escribir")), "Los cuatro apartados del examen especial escritos", 3],
                  [e.estado !== "esperando información", "Sin información pendiente de respuesta", 3]];
  const listo = checks[0][0] && checks[2][0] && checks[3][0];
  caja.innerHTML = queHacer(4, "Propón una decisión",
      "Elige una de las tres salidas y explica por qué. La decide un responsable: nadie aprueba lo que propone.") + `
    <div class="dos-columnas" style="grid-template-columns: 320px minmax(0, 1fr)">
      <div class="tarjeta"><h2>Antes de proponer</h2><ul class="lista-control">
        ${checks.map(([ok, texto, ir]) => `<li><span class="${ok ? "ok" : "no"}">${ok ? "✓" : "✗"}</span><span>${texto}</span>${ok ? "" : ` <button class="enlace pequeno" data-ir="${ir}">ir</button>`}</li>`).join("")}
      </ul></div>
      <div class="tarjeta">
        <h2>¿Qué propones?</h2>
        <div class="opciones-grandes">${Object.entries(OPCIONES).map(([k, o]) => `<button class="opcion ${k}" data-opcion="${k}" ${lectura ? "disabled" : ""}>
          <div class="icono">${o.icono}</div><b>${o.titulo}</b><p>${o.texto}</p></button>`).join("")}</div>
        <div id="vista-comunicacion"></div>
        <label for="motivo" style="display: block; margin-top: 14px">Motivo</label>
        <textarea id="motivo" placeholder="Por qué propones esta salida, en una o dos frases" ${lectura ? "disabled" : ""}></textarea>
        <div class="fila" id="zona-proponer" style="margin-top: 10px">
          <button class="principal grande" id="proponer" ${lectura || !listo ? "disabled" : ""}>Enviar a un responsable</button>
          <span class="pequeno suave">${listo ? "Lo aprobará o lo devolverá con un comentario." : "Completa antes lo que falta a la izquierda."}</span>
        </div>
      </div>
    </div>` + historial + pie(3, null);
  caja.querySelectorAll("button[data-ir]").forEach((b) => b.onclick = () => irA(Number(b.dataset.ir)));
  let opcion = null;
  caja.querySelectorAll(".opcion").forEach((b) => b.onclick = async () => {
    opcion = b.dataset.opcion;
    caja.querySelectorAll(".opcion").forEach((x) => x.classList.toggle("elegida", x === b));
    const vistaPrevia = document.getElementById("vista-comunicacion");
    vistaPrevia.innerHTML = "";
    if (opcion !== "comunicar") return;
    const d = (await cargarComunicaciones()).sepblac;
    vistaPrevia.innerHTML = `<div class="tarjeta" style="margin-top: 12px; box-shadow: none">${cabezaSepblac(d)}${FG.documento(d, `comunicacion_caso_${id}.txt`)}</div>`;
    FG.enlazarDocumentos(vistaPrevia);
  });
  document.getElementById("proponer").onclick = () => {
    const motivo = document.getElementById("motivo").value.trim();
    if (!opcion || !motivo) { FG.avisar("Elige una de las tres salidas y escribe el motivo.", true); return; }
    // Confirmación en la propia página, sin ventanas emergentes
    document.getElementById("zona-proponer").innerHTML = `<span>¿Enviar "<b>${FG.esc(OPCIONES[opcion].titulo)}</b>" a un responsable?</span>
      <button class="principal" id="si">Sí, enviar</button><button id="no">Cancelar</button>`;
    document.getElementById("no").onclick = () => { pasoProponer(); document.querySelector(`.opcion[data-opcion="${opcion}"]`).click(); document.getElementById("motivo").value = motivo; };
    document.getElementById("si").onclick = async () => {
      try {
        ficha.trabajo = await FG.post(`/api/casos/${id}/propuesta`, { opcion, motivo });
        FG.avisar("Propuesta enviada. Queda pendiente de un responsable.");
        await cargar(4);
      } catch (er) { FG.avisar(er.message, true); pasoProponer(); }
    };
  };
  FG.visitaPagina("caso-4", VISITAS.proponer);
}

(async () => {
  await FG.cabecera("bandeja", () => { informe = null; cargar(); });
  reglas = await FG.reglas();
  await cargar();
})();
