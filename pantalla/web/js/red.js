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

  // Coloca las cuentas por columnas, de izquierda a derecha: en el centro la del caso, a la izquierda las que le
  // envían (y las que envían a esas) y a la derecha las que reciben. Una cuenta que envía y recibe sale en los dos lados.
  columnas(red, caso) {
    const adelante = {}, atras = {};
    red.flechas.forEach((f) => {
      (adelante[f.origen] = adelante[f.origen] || []).push(f.destino);
      (atras[f.destino] = atras[f.destino] || []).push(f.origen);
    });
    const recorrer = (vecinas) => {
      const nivel = { [caso]: 0 };
      let frontera = [caso];
      for (let d = 1; d <= 3 && frontera.length; d++) {
        const siguiente = [];
        frontera.forEach((c) => (vecinas[c] || []).forEach((v) => { if (nivel[v] === undefined) { nivel[v] = d; siguiente.push(v); } }));
        frontera = siguiente;
      }
      delete nivel[caso];
      return nivel;
    };
    return { derecha: recorrer(adelante), izquierda: recorrer(atras) };
  },

  dibujar(caja, red, caso, alerta, alPulsar, colorAlerta = "#2e6fbf") {
    const { derecha, izquierda } = FGRed.columnas(red, caso);
    const nombre = (c) => (FGRed.nombres && FGRed.nombres[c]) || c;
    const orden = (a, b) => { const x = nombre(a), y = nombre(b); return x.length - y.length || x.localeCompare(y); };
    // Cada aparición de una cuenta: su lado (-1 izquierda, 1 derecha) y su columna
    const sitios = {};
    red.puntos.forEach((p) => {
      if (p.es_el_caso) return;
      if (izquierda[p.cuenta]) sitios[p.cuenta + "|i"] = { cuenta: p.cuenta, col: -izquierda[p.cuenta] };
      if (derecha[p.cuenta]) sitios[p.cuenta + "|d"] = { cuenta: p.cuenta, col: derecha[p.cuenta] };
      if (!izquierda[p.cuenta] && !derecha[p.cuenta]) sitios[p.cuenta + "|d"] = { cuenta: p.cuenta, col: 3 };
    });
    const porColumna = {};
    Object.entries(sitios).forEach(([k, s]) => (porColumna[s.col] = porColumna[s.col] || []).push(k));
    const cols = Object.keys(porColumna).map(Number);
    const masLlena = Math.max(1, ...Object.values(porColumna).map((l) => l.length));
    const ancho = 760, alto = Math.min(1200, Math.max(420, 90 + masLlena * 30)), centro = ancho / 2;
    const paso = Math.min(150, (ancho / 2 - 50) / Math.max(1, ...cols.map(Math.abs)));
    const pos = { [caso + "|c"]: { x: centro, y: (alto + 30) / 2 } };
    Object.entries(porColumna).forEach(([col, lista]) => {
      lista.sort((a, b) => orden(sitios[a].cuenta, sitios[b].cuenta));
      const hueco = (alto - 70) / lista.length;
      lista.forEach((k, i) => (pos[k] = { x: centro + Number(col) * paso, y: 50 + hueco * (i + 0.5) }));
    });
    // Por dónde se dibuja cada flecha: hacia la derecha si el dinero se aleja de la cuenta, hacia ella si se acerca
    const sitio = (c, lado) => (c === caso ? caso + "|c" : pos[c + "|" + lado] ? c + "|" + lado : pos[c + "|d"] ? c + "|d" : c + "|i");
    const tramo = (f) => {
      if (f.destino === caso) return [sitio(f.origen, "i"), caso + "|c"];
      if (f.origen === caso) return [caso + "|c", sitio(f.destino, "d")];
      if (derecha[f.origen] && derecha[f.destino] === derecha[f.origen] + 1) return [f.origen + "|d", f.destino + "|d"];
      if (izquierda[f.destino] && izquierda[f.origen] === izquierda[f.destino] + 1) return [f.origen + "|i", f.destino + "|i"];
      return [sitio(f.origen, "d"), sitio(f.destino, "d")];
    };
    const enAlerta = (f) => alerta !== null && f.alertas.includes(alerta);
    const enCamino = new Set();
    red.flechas.filter(enAlerta).forEach((f) => tramo(f).forEach((k) => enCamino.add(k)));
    const grosor = (x) => Math.min(7, 1.2 + 1.6 * Math.log10(1 + x / 500));
    let svg = `<svg class="lienzo" viewBox="0 0 ${ancho} ${alto}" role="img" aria-label="Red del dinero del caso: a la izquierda las cuentas que le envían y a la derecha las que reciben">
      <defs>${Object.entries({ ...FGRed.colores, alerta: colorAlerta }).map(([k, c]) => `<marker id="punta-${k}" viewBox="0 0 10 10" refX="9" refY="5"
        markerUnits="userSpaceOnUse" markerWidth="11" markerHeight="11" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="${c}"/></marker>`).join("")}</defs>
      <text class="red-columnas" x="${centro - paso}" y="22" text-anchor="middle">${cols.some((c) => c < 0) ? "Le envían" : ""}</text>
      <text class="red-columnas" x="${centro}" y="22" text-anchor="middle">La cuenta del caso</text>
      <text class="red-columnas" x="${centro + paso}" y="22" text-anchor="middle">${cols.some((c) => c > 0) ? "Recibe" : ""}</text>`;
    const ordenadas = [...red.flechas].sort((a, b) => enAlerta(a) - enAlerta(b));
    for (const f of ordenadas) {
      const [ka, kb] = tramo(f), a = pos[ka], b = pos[kb];
      if (!a || !b) continue;
      const t = FGRed.tipo(f, caso), marcada = enAlerta(f), tenue = alerta !== null && !marcada;
      const rb = kb === caso + "|c" ? 24 : 14, ra = ka === caso + "|c" ? 24 : 14;
      const sentido = b.x >= a.x ? 1 : -1;
      let d;
      if (Math.abs(b.x - a.x) < 1) {
        const sale = a.x + 16, curva = a.x + 60;
        d = `M${sale},${a.y} C${curva},${a.y} ${curva},${b.y} ${b.x + rb},${b.y}`;
      } else {
        const x1 = a.x + sentido * ra, x2 = b.x - sentido * rb, mx = (x1 + x2) / 2;
        d = `M${x1},${a.y} C${mx},${a.y} ${mx},${b.y} ${x2},${b.y}`;
      }
      svg += `<path d="${d}" fill="none" stroke="${marcada ? colorAlerta : FGRed.colores[t]}" stroke-width="${grosor(f.importe) + (marcada ? 1.5 : 0)}"
        opacity="${tenue ? 0.12 : 0.85}" marker-end="url(#punta-${marcada ? "alerta" : t})">
        <title>${nombre(f.origen)} → ${nombre(f.destino)}: ${FG.veces(f.n, "transferencia")}, ${FG.dinero(f.importe)}</title></path>`;
    }
    const muchas = masLlena > 24;
    for (const [k, q] of Object.entries(pos)) {
      const cuenta = k.split("|")[0], esCaso = cuenta === caso;
      const tenue = alerta !== null && !esCaso && !enCamino.has(k);
      const n = esCaso ? "la cuenta" : nombre(cuenta), r = esCaso ? 24 : muchas ? 11 : 14;
      svg += `<g class="punto" data-cuenta="${FG.esc(cuenta)}" style="cursor: pointer" opacity="${tenue ? 0.25 : 1}">
        <circle cx="${q.x}" cy="${q.y}" r="${r}" fill="${esCaso ? FGRed.colores.caso : "#fff"}" stroke="${!esCaso && enCamino.has(k) ? colorAlerta : esCaso ? FGRed.colores.caso : "#98a2b3"}" stroke-width="${enCamino.has(k) && !esCaso ? 2.5 : 1.5}"/>
        <text x="${q.x}" y="${q.y + (esCaso ? 4 : 4.5)}" font-size="${esCaso ? 11 : muchas ? 10 : 12.5}" font-weight="700" text-anchor="middle" fill="${esCaso ? "#fff" : "#101828"}">${FG.esc(n.length > 4 && !esCaso ? n.slice(-4) : n)}</text>
        <title>${FG.esc(n)}: ${FG.esc(cuenta)}${esCaso ? " · la cuenta del caso" : ""}</title></g>`;
    }
    svg += "</svg>";
    caja.innerHTML = `<div class="leyenda">
        <span>A la izquierda, las que le envían; a la derecha, las que reciben.</span>
        <span><i style="background:${FGRed.colores.entra}"></i>Entra</span>
        <span><i style="background:${FGRed.colores.sale}"></i>Sale</span>
        <span><i style="background:${FGRed.colores.otras}"></i>Entre otras cuentas</span>
        ${alerta !== null ? `<span><i style="background:${colorAlerta}"></i>La alerta elegida</span>` : ""}
        <span>El grosor crece con el importe.</span>
        ${red.sin_dibujar ? `<span><b>${FG.numero(red.sin_dibujar)} cuentas más</b> no se dibujan: solo las ${red.puntos.length} que más mueven.</span>` : ""}
      </div>${svg}<div class="info-punto" id="info-punto">${alerta !== null ? "En color, el camino de la alerta elegida. Una cuenta que envía y recibe sale a los dos lados." : "Pulsa una alerta para ver su camino, o una cuenta para ver qué mueve con la del caso."}</div>`;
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
