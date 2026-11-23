# Incidencias de los exámenes de la segunda ronda

Aquí apunto lo que pasa durante los exámenes y lo que decido, siempre antes de pedir las etiquetas del examen al que afecta. Cuando acaben los tres exámenes lo pasaré al pre-registro, que hasta entonces está congelado.

## 23/11/2026: R14 no cabe en la memoria de mi Mac

Al marcar R14 en HI-Large, mi Mac se quedó sin memoria. Lo intenté de varias formas, por semanas y por días y con 16, 8, 4 y 2 hilos, y siempre pasó lo mismo. Las otras 19 reglas se han marcado sin problema en HI-Large y en LI-Large, y no he pedido ninguna etiqueta de ninguno de los dos.

Para entender por qué, hice un diagnóstico que no usa etiquetas:
- Todo el problema está en la primera semana de HI-Large, del 29/8 al 4/9, y en dos cuentas enormes.
- Al principio del periodo medido solo hay 6 días de historia, así que casi todas las relaciones de esas cuentas parecen nuevas y R14 tiene que hacer miles de millones de sumas.
- El resto de semanas apenas le dan trabajo.

Lo que decido, el 23/11 a las 13:30, antes de pedir ninguna etiqueta de HI-Large y de LI-Large:
- Como dice el pre-registro para lo que no cabe en memoria, marco R14 en GitHub Codespaces, en una máquina con más memoria y con el mismo código. Allí solo se marca: las etiquetas las pido en mi Mac, como en el resto del examen. Si en LI-Large no pasa lo mismo, allí R14 se marca en mi Mac como las demás.
- Antes compruebo dos cosas: que los datos que subo son idénticos a los de mi Mac (misma huella SHA-256) y que otra regla, R04, marca allí exactamente lo mismo que aquí.
- Si a las 17:00 R14 no está marcada en alguno de los dos Large, en ese Large la dejo fuera y lo cuento. R14 sigue teniendo su examen en LI-Medium, donde pasó.

Nada de esto cambia ninguna regla, ni los datos, ni lo que se mide.

### Actualización, 23/11 a las 14:10
Al crear el codespace, GitHub solo me ofrece dos máquinas: de 2 núcleos y 8 GB de memoria, o de 4 núcleos y 16 GB. Con 16 GB, DuckDB se queda con la misma memoria que en mi Mac, donde R14 ya falló, y las máquinas más grandes no están disponibles para mi cuenta. Así que Codespaces no me sirve, y aplico lo que decidí para ese caso: R14 queda fuera del examen de HI-Large.

En LI-Large miro antes, sin etiquetas, si su primera semana tiene el mismo problema. Si no lo tiene, R14 se marca en mi Mac como las demás y entra en el examen; si lo tiene, también queda fuera.

En el Large donde R14 quede fuera, la corrección por comparaciones múltiples (Holm) se hace con una regla menos. Lo comprobaré también contando R14 como no superada, para ver si cambia algo.

### Actualización, 23/11 a las 19:00
He mirado la primera semana de LI-Large, sin etiquetas, y tiene el mismo problema que HI-Large: R14 tendría que guardar 1.870 millones de sumas a la vez, y el 95 % viene de dos cuentas enormes del banco 070. Así que, como decidí a las 14:10, R14 también queda fuera del examen de LI-Large. Los dos Large se examinan con las otras 19 reglas.

### Resultado
Lo completo cuando acabe.
