// La red de cuentas y la cronología, dibujadas en SVG sin librerías de fuera.
const FGRed = {
  colores: { entra: "#2e6fbf", sale: "#c2410c", otras: "#98a2b3", caso: "#1f3a5f" },

  // Si el caso trae nombres cortos (la cuenta, A, B...), se dibujan esos; si no, el número recortado
  nombres: null,
  etiqueta(p, muchas) {
    const n = FGRed.nombres && FGRed.nombres[p.cuenta];
    if (n) return n === "la cuenta" ? "La cuenta" : n;
    return p.es_el_caso ? p.cuenta : FGRed.corta(p.cuenta, muchas);
  },
  corta(cuenta, muchas) {
    const [banco, numero] = cuenta.split("/");
    return muchas ? "…" + numero.slice(-5) : `${banco}/…${numero.slice(-4)}`;
  },

  tipo(f, caso) { return f.origen === caso ? "sale" : f.destino === caso ? "entra" : "otras"; },

  // Coloca las cuentas en anillos: la del caso en el centro, sus contrapartes alrededor y las demás fuera
  colocar(puntos, flechas, ancho, alto) {
    const cx = ancho / 2, cy = alto / 2;
    const radios = [0, Math.min(cx, cy) * 0.52, Math.min(cx, cy) * 0.8, Math.min(cx, cy) * 0.93];
    const pos = {};
    const vecinas = {};
    flechas.forEach((f) => {
      (vecinas[f.origen] = vecinas[f.origen] || new Set()).add(f.destino);
      (vecinas[f.destino] = vecinas[f.destino] || new Set()).add(f.origen);
    });
    const anillos = {};
    puntos.forEach((p) => (anillos[Math.min(p.distancia, 3)] = anillos[Math.min(p.distancia, 3)] || []).push(p));
    for (const d of [0, 1, 2, 3]) {
      const lista = anillos[d] || [];
      if (d === 0) { lista.forEach((p) => (pos[p.cuenta] = { x: cx, y: cy, angulo: 0 })); continue; }
      // Cada cuenta prefiere el ángulo medio de sus vecinas ya colocadas
      lista.forEach((p) => {
        const dentro = [...(vecinas[p.cuenta] || [])].filter((v) => pos[v] && v !== puntos.find((q) => q.es_el_caso)?.cuenta);
        if (dentro.length) {
          const sx = dentro.reduce((s, v) => s + Math.cos(pos[v].angulo), 0), sy = dentro.reduce((s, v) => s + Math.sin(pos[v].angulo), 0);
          p._angulo = Math.atan2(sy, sx);
        } else p._angulo = null;
      });
      lista.sort((a, b) => (a._angulo ?? 9) - (b._angulo ?? 9) || a.cuenta.localeCompare(b.cuenta));
      const inicio = lista.length && lista[0]._angulo !== null ? lista[0]._angulo : 0;
      lista.forEach((p, i) => {
        const angulo = inicio + (2 * Math.PI * i) / lista.length;
        pos[p.cuenta] = { x: cx + radios[d] * Math.cos(angulo), y: cy + radios[d] * Math.sin(angulo), angulo };
      });
    }
    return pos;
  },

  dibujar(caja, red, caso, alerta, alPulsar) {
    const ancho = 760, alto = 540, muchas = red.puntos.length > 25;
    const pos = FGRed.colocar(red.puntos, red.flechas, ancho, alto);
    const enAlerta = (f) => alerta !== null && f.alertas.includes(alerta);
    const cuentasAlerta = new Set(red.flechas.filter(enAlerta).flatMap((f) => [f.origen, f.destino]));
    const pares = new Set(red.flechas.map((f) => f.origen + ">" + f.destino));
    const grosor = (x) => Math.min(7, 1 + 1.6 * Math.log10(1 + x / 500));
    let svg = `<svg class="lienzo" viewBox="0 0 ${ancho} ${alto}" role="img" aria-label="Red de cuentas del caso">
      <defs>${Object.entries(FGRed.colores).map(([k, c]) => `<marker id="punta-${k}" viewBox="0 0 10 10" refX="9" refY="5"
        markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="${c}"/></marker>`).join("")}</defs>`;
    const ordenadas = [...red.flechas].sort((a, b) => enAlerta(a) - enAlerta(b));
    for (const f of ordenadas) {
      const a = pos[f.origen], b = pos[f.destino];
      if (!a || !b) continue;
      const t = FGRed.tipo(f, caso);
      const dx = b.x - a.x, dy = b.y - a.y, l = Math.hypot(dx, dy) || 1;
      const curva = pares.has(f.destino + ">" + f.origen) ? 26 : 8;
      const mx = (a.x + b.x) / 2 - (dy / l) * curva, my = (a.y + b.y) / 2 + (dx / l) * curva;
      const rb = b === pos[caso] ? 16 : 10;
      const ex = b.x - (dx / l) * rb, ey = b.y - (dy / l) * rb;
      const tenue = alerta !== null && !enAlerta(f);
      svg += `<path d="M${a.x},${a.y} Q${mx},${my} ${ex},${ey}" fill="none" stroke="${FGRed.colores[t]}"
        stroke-width="${grosor(f.importe) + (enAlerta(f) ? 1.5 : 0)}" opacity="${tenue ? 0.12 : 0.85}" marker-end="url(#punta-${t})">
        <title>${f.origen} → ${f.destino}: ${FG.veces(f.n, "transferencia")}, ${FG.dinero(f.importe)}</title></path>`;
    }
    for (const p of red.puntos) {
      const q = pos[p.cuenta];
      const tenue = alerta !== null && !cuentasAlerta.has(p.cuenta) && !p.es_el_caso;
      const r = p.es_el_caso ? 14 : 8;
      const ty = p.es_el_caso ? q.y - r - 8 : q.y + r + 14;
      svg += `<g class="punto" data-cuenta="${p.cuenta}" style="cursor: pointer" opacity="${tenue ? 0.25 : 1}">
        <circle cx="${q.x}" cy="${q.y}" r="${r}" fill="${p.es_el_caso ? FGRed.colores.caso : "#fff"}" stroke="${FGRed.colores.caso}" stroke-width="1.5"/>
        <text x="${q.x}" y="${ty}" font-size="${muchas ? 10 : 12}" font-weight="${p.es_el_caso ? 700 : 400}" text-anchor="middle" fill="#344054"
          paint-order="stroke" stroke="#fcfcfd" stroke-width="4">${FG.esc(FGRed.etiqueta(p, muchas))}</text>
        <title>${p.cuenta}${p.importe !== null ? " · mueve " + FG.dinero(p.importe) + " en este caso" : " · la cuenta del caso"}</title></g>`;
    }
    svg += "</svg>";
    caja.innerHTML = `<div class="leyenda">
        <span><i style="background:${FGRed.colores.entra}"></i>Entra en la cuenta del caso</span>
        <span><i style="background:${FGRed.colores.sale}"></i>Sale de la cuenta del caso</span>
        <span><i style="background:${FGRed.colores.otras}"></i>Entre otras cuentas</span>
        <span>El grosor crece con el importe.</span>
        ${red.sin_dibujar ? `<span><b>${FG.numero(red.sin_dibujar)} cuentas más</b> no se dibujan: solo las ${red.puntos.length} que más mueven.</span>` : ""}
      </div>${svg}<div class="info-punto" id="info-punto">${alerta !== null ? "Resaltado el camino de la alerta elegida." : "Pulsa una cuenta para ver qué mueve con la del caso."}</div>`;
    caja.querySelectorAll("g.punto").forEach((g) => g.onclick = () => alPulsar && alPulsar(g.dataset.cuenta));
  },

  cronologia(caja, transferencias, alertas, caso, alerta) {
    if (!transferencias.length) { caja.innerHTML = '<p class="suave">No hay transferencias.</p>'; return; }
    const ancho = 760, alto = 300, izq = 120, der = 16;
    const t = (x) => new Date(x.replace(" ", "T") + ":00").getTime();
    const tiempos = transferencias.map((x) => t(x.fecha_hora)).concat(alertas.map((a) => t(a.momento)));
    let t0 = Math.min(...tiempos), t1 = Math.max(...tiempos);
    if (t1 - t0 < 3600e3) { t0 -= 1800e3; t1 += 1800e3; }
    const x = (v) => izq + ((v - t0) / (t1 - t0)) * (ancho - izq - der);
    const carriles = { entra: 110, sale: 175, otras: 240 };
    const nombres = { entra: "Entra en la cuenta", sale: "Sale de la cuenta", otras: "Entre otras cuentas" };
    const elegidas = new Set(alerta === null ? [] : (alertas.find((a) => a.id === alerta)?.transferencias || []).map((x) => x.id));
    let svg = `<svg class="lienzo" viewBox="0 0 ${ancho} ${alto}" role="img" aria-label="Cronología del caso">`;
    // Las marcas de tiempo, más juntas cuanto más corto es el caso
    const horas = (t1 - t0) / 3600e3;
    const paso = horas <= 12 ? 1 : horas <= 48 ? 3 : horas <= 144 ? 12 : 24;
    const inicio = new Date(t0); inicio.setMinutes(0, 0, 0);
    if (paso >= 24) inicio.setHours(0);
    else inicio.setHours(Math.floor(inicio.getHours() / paso) * paso);
    const dos = (n) => String(n).padStart(2, "0");
    for (let d = inicio.getTime(); d <= t1; d += paso * 3600e3) {
      if (d < t0) continue;
      const f = new Date(d);
      const texto = paso >= 24 || f.getHours() === 0 ? `${dos(f.getDate())}/${dos(f.getMonth() + 1)}` : `${dos(f.getHours())}:00`;
      svg += `<line x1="${x(d)}" x2="${x(d)}" y1="70" y2="${alto - 30}" stroke="#eaecf0"/>
        <text x="${x(d) + 3}" y="${alto - 14}" font-size="11" fill="#667085">${texto}</text>`;
    }
    for (const [k, y] of Object.entries(carriles)) {
      svg += `<text x="8" y="${y + 4}" font-size="11" fill="#475467">${nombres[k]}</text><line x1="${izq}" x2="${ancho - der}" y1="${y}" y2="${y}" stroke="#f2f4f7"/>`;
    }
    // Las alertas, arriba
    alertas.forEach((a) => {
      const elegida = a.id === alerta;
      svg += `<g opacity="${alerta === null || elegida ? 1 : 0.3}"><line x1="${x(t(a.momento))}" x2="${x(t(a.momento))}" y1="34" y2="60" stroke="${elegida ? "#1f3a5f" : "#98a2b3"}" stroke-width="${elegida ? 2.5 : 1.2}"/>
        <title>${FG.momento(a.momento)} · ${a.regla} ${a.titulo}</title></g>`;
    });
    svg += `<text x="8" y="50" font-size="11" fill="#475467">Alertas</text>`;
    for (const tr of transferencias) {
      const k = tr.origen === caso ? "sale" : tr.destino === caso ? "entra" : "otras";
      const r = Math.min(10, 4.5 + 1.3 * Math.log10(1 + tr.importe_usd / 100));
      const tenue = alerta !== null && !elegidas.has(tr.id);
      svg += `<circle cx="${x(t(tr.fecha_hora))}" cy="${carriles[k]}" r="${r}" fill="${FGRed.colores[k]}" fill-opacity="${tenue ? 0.12 : 0.75}"
        stroke="#fff" stroke-width="1"><title>${FG.momento(tr.fecha_hora)} · ${tr.origen} → ${tr.destino} · ${FG.dinero(tr.importe_usd)}</title></circle>`;
    }
    svg += "</svg>";
    caja.innerHTML = `<div class="leyenda"><span>Cada punto es una transferencia; su tamaño crece con el importe. Arriba, el momento de cada alerta.</span></div>${svg}`;
  },
};
