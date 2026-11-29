// Tarjetas: el modelo supervisado con datos reales de la ULB, con los resultados tal como están en el repositorio.
const coma = (x, d = 2) => FG.numero(x, d);

function nombre(c) {
  if (c === "suelo") return "Suelo: puntúa todo igual";
  const m = c.match(/^logistica_C([\d.]+)_(\w+)$/);
  if (m) return `Logística, C = ${m[1].replace(".", ",")}${m[2] === "compensada" ? ", compensando el poco fraude" : ""}`;
  const x = c.match(/^xgboost_prof(\d)_peso_(\w+)$/);
  if (x) return `XGBoost, profundidad ${x[1]}${{ "1": "", raiz: ", peso del fraude ≈ 22", proporcion: ", peso del fraude ≈ 500" }[x[2]]}`;
  return c;
}

function figura(fichero, pie) {
  return `<figure class="figura" style="margin: 0"><img src="/figuras/tarjetas/${fichero}" alt="${FG.esc(pie)}" loading="lazy"><figcaption>${pie}</figcaption></figure>`;
}

function pintar(t) {
  const p = t.prueba, e = t.eleccion;
  const de100 = Math.round(p.precision_100.valor * 100);
  document.getElementById("t-cifras").innerHTML = `
    <h2>El resultado, en dos cifras</h2>
    <div class="cifra-grande">${de100} de 100</div>
    <p class="pequeno">De las 100 compras más sospechosas de la prueba, ${de100} eran fraude (entre ${Math.round(p.precision_100.inf * 100)} y ${Math.round(p.precision_100.sup * 100)}).</p>
    <div class="cifra-grande">${Math.round(p.exhaustividad_100.valor * 100)} %</div>
    <p class="pequeno">de todos los fraudes de la prueba (${de100} de ${FG.numero(p.fraudes)}) están en esas 100, que son el ${coma(100 / p.compras * 100)} % de las compras.</p>
    <p class="pequeno suave" style="margin: 0">Prueba de ${FG.numero(p.compras)} compras, abierta una sola vez.</p>`;

  const filas = t.ajuste.filter((x) => x.candidato !== "suelo");
  const max = Math.max(...filas.map((x) => Number(x.pr_auc)));
  const suelo = t.ajuste.find((x) => x.candidato === "suelo");
  const [logistica, sencillo] = e.comparaciones;
  document.getElementById("t-eleccion").innerHTML = `
    <h2>Cómo se eligió el modelo</h2>
    <p class="pequeno">Doce candidatos entrenados con diseño y medidos en ajuste con la PR-AUC: cuánta precisión mantiene la lista según va encontrando fraudes. La exactitud no sirve: decir siempre "no es fraude" acierta más del 99,8 %.</p>
    ${filas.map((x) => {
      const v = Number(x.pr_auc), elegido = x.candidato === e.elegido, mejor = x.candidato === e.mejor_en_ajuste;
      return `<div style="display: grid; grid-template-columns: 250px minmax(0, 1fr) 44px; gap: 8px; align-items: center; margin: 3px 0; font-size: 12.5px">
        <span ${elegido ? 'style="font-weight: 700"' : ""}>${FG.esc(nombre(x.candidato))}${elegido ? " ✓" : ""}</span>
        <div class="tubo" style="height: 10px; background: var(--fondo); border-radius: 999px; overflow: hidden">
          <i style="display: block; height: 100%; width: ${(v / max) * 100}%; background: ${elegido ? "var(--marca-2)" : mejor ? "#6b93c9" : "#c3d3e8"}"></i></div>
        <span class="num">${coma(v)}</span></div>`;
    }).join("")}
    <p class="pequeno suave">Suelo: ${coma(Number(suelo.pr_auc), 3)}. ✓ El elegido.</p>
    <p class="pequeno"><b>La regla, escrita antes de entrenar:</b> ${FG.esc(e.regla)}</p>
    <p class="pequeno">El mejor en ajuste fue ${FG.esc(nombre(e.mejor_en_ajuste))}. La mejor logística queda ${coma(logistica.diferencia, 3)} por debajo (entre ${coma(logistica.inf, 3)} y ${coma(logistica.sup, 3)}): claramente peor. XGBoost de profundidad 3 queda solo ${coma(sencillo.diferencia, 3)} por debajo (entre ${coma(sencillo.inf, 3)} y ${coma(sencillo.sup, 3)}, que incluye el cero): no es claramente peor y es más sencillo, así que es el elegido.</p>`;

  const c = p.casos;
  document.getElementById("t-prueba").innerHTML = `
    <h2>La prueba, abierta una sola vez</h2>
    <p class="pequeno">El elegido se volvió a entrenar con diseño y ajuste juntos (${FG.numero(p.fraudes_entrenamiento)} fraudes) y se pasó por las ${FG.numero(p.compras)} compras de la prueba, que no se habían mirado.</p>
    <div class="rejilla cuatro">
      <div class="cifra"><div class="etiqueta">PR-AUC</div><div class="valor">${coma(p.pr_auc.valor)}</div><div class="nota">entre ${coma(p.pr_auc.inf)} y ${coma(p.pr_auc.sup)}; el azar daría ${coma(p.suelo, 4)}</div></div>
      <div class="cifra"><div class="etiqueta">Fraudes entre las 100 primeras</div><div class="valor">${de100}</div><div class="nota">entre ${Math.round(p.precision_100.inf * 100)} y ${Math.round(p.precision_100.sup * 100)}</div></div>
      <div class="cifra"><div class="etiqueta">Primera falsa alarma</div><div class="valor">Puesto ${c.falsa_alarma.puesto}</div><div class="nota">las ${c.falsa_alarma.puesto - 1} primeras de la lista son fraude</div></div>
      <div class="cifra"><div class="etiqueta">ROC-AUC (como referencia)</div><div class="valor">${coma(p.roc_auc.valor, 3)}</div><div class="nota">sale casi perfecta en todos los candidatos: aquí no distingue</div></div>
    </div>
    <div class="rejilla dos" style="margin-top: 14px; align-items: start">
      ${figura("pr_prueba.png", "Precisión según se van encontrando fraudes. Arriba del todo hasta encontrar unos 8 de cada 10; después cae, porque los fraudes que quedan se parecen mucho a compras normales.")}
      <div class="pequeno"><p><b>Cómo leer la curva.</b> De izquierda a derecha, la lista va bajando y encuentra cada vez más fraudes (exhaustividad). La altura es qué parte de lo marcado hasta ese punto es fraude (precisión).</p>
        <p>El área bajo la curva es la PR-AUC: ${coma(p.pr_auc.valor)}, frente a ${coma(p.suelo, 4)} del azar (la línea gris de abajo).</p>
        <p>En ajuste salió ${coma(e.pr_auc_ajuste)}: casi lo mismo, así que el modelo no se viene abajo fuera de los datos con los que se eligió.</p></div>
    </div>`;

  document.getElementById("t-shap").innerHTML = `
    <h2>Por qué marca cada compra: SHAP</h2>
    <p class="pequeno">SHAP reparte la puntuación de cada compra entre sus variables. En rojo, lo que la empuja hacia fraude; en azul, hacia compra normal. En toda la prueba pesan sobre todo V14, V4, V12 y V10.</p>
    <div class="rejilla dos" style="align-items: start">
      ${figura("shap_importancia.png", "Lo que más pesa en toda la prueba.")}
      ${figura("shap_acierto.png", `El acierto, puesto ${c.acierto.puesto} (puntuación ${coma(c.acierto.puntuacion, 3)}): casi todo viene de un V14 muy bajo, con V10, V12 y V4 empujando en el mismo sentido.`)}
      ${figura("shap_falsa_alarma.png", `La primera falsa alarma, puesto ${c.falsa_alarma.puesto} (${coma(c.falsa_alarma.puntuacion, 3)}): tiene el perfil de un fraude. Para descartarla haría falta información que estos datos no tienen.`)}
      ${figura("shap_fallo.png", `El fallo, puesto ${FG.numero(c.fallo.puesto)} de ${FG.numero(p.compras)}: salvo un V14 algo bajo, todo apunta a compra normal. Con estas variables no hay forma de verlo.`)}
    </div>`;
}

(async () => {
  await FG.cabecera("tarjetas");
  const t = await FG.get("/api/tarjetas");
  if (!t.disponible) {
    ["t-cifras", "t-eleccion", "t-prueba", "t-shap"].forEach((x) => (document.getElementById(x).innerHTML =
      '<p class="suave">Los resultados de tarjetas no están en esta copia (faltan los ficheros de "experimentos/tarjetas").</p>'));
    return;
  }
  pintar(t);
  FG.visitaPagina("tarjetas", [
    { sel: "#t-porque", titulo: "Una parte aparte", texto: "Las tarjetas tienen respuestas reales y sirven para enseñar un modelo que aprende de ellas. No se comparan con el blanqueo." },
    { sel: "#t-revisan", titulo: "Se revisan distinto", texto: "En tarjetas se pregunta al titular enseguida; en blanqueo, nunca se le avisa." },
    { sel: "#t-prueba", titulo: "El resultado", texto: "Medido una sola vez, con datos que no se habían mirado." },
    { sel: "#t-shap", titulo: "La explicación", texto: "Por qué el modelo puso arriba cada compra: un acierto, una falsa alarma y un fallo." },
  ]);
})();
