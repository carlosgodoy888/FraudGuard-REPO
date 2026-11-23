# Plan de evaluación de la segunda ronda

## Para qué sirve

La primera ronda salió bien: las 8 reglas de "freeze-v1" encuentran más blanqueo que el azar en HI-Small, LI-Small y HI-Medium. Pero dejó huecos, y esta segunda ronda va a por ellos: pruebo reglas nuevas y vuelvo a examinar las 8 antiguas, sin tocarlas, en tres conjuntos que nunca he abierto.

Como en el primer plan, aquí dejo escrito antes de mirar qué pruebo, cómo lo mido y qué cuenta como éxito. Si lo decidiera después, podría ajustar las reglas al examen sin darme cuenta. La fecha que cuenta es la del commit que añade este fichero, anterior a cualquier petición de etiquetas de la segunda ronda. Si cambio algo después de ese commit, siempre antes de pedir etiquetas, lo apunto con su fecha y su motivo en "Cambios desde el primer commit". Se congela con "freeze-v2" y no se toca después de abrir los exámenes. "plan_evaluacion.md" sigue congelado: lo que no cambio aquí funciona como allí.

## De dónde salen las reglas nuevas

Salen de los huecos de la primera ronda. Usar esos resultados para pensar reglas nuevas es legítimo, porque el examen va en datos que no he abierto. Lo que no hago es volver a medir con etiquetas lo que ya fue examen: la prueba de HI-Small, LI-Small y HI-Medium.

| Hueco | Lo que se vio | Qué pruebo |
| --- | --- | --- |
| R10 da demasiado trabajo | En HI-Medium, 810 alertas con 1.225.787 marcas, unas 1.513 por alerta; en diseño eran de 6 a 8 | R10 v3 |
| R13 da demasiado trabajo | Marca el 11,4 % del tráfico en la prueba de HI-Small y el 4,9 % en HI-Medium, con lift de 1,7 a 2,2 | R13 v2 y R13 como prioridad (H11) |
| El abanico de entrada no sale | En la prueba, R05 da lift 2,5 y R06, con contexto, 1,6 (H2) | R14, R06 v2 y R16 |
| Formas que casi no se tocan | Abanico de entrada, 2 a 4 de 18 montajes; bipartito, 3 a 6 de 16; pila, 4 a 11 de 22 | R14, R16 y R17 |
| Reglas que marcan muy poco | R02 y R09 no llegaban a 20 marcas al día, aunque R09 acertó 17 de 17 en diseño | R02 v2, R09 v2 y un criterio para ellas |
| Blanqueo sin forma | El 39 % del blanqueo de la prueba de HI-Small no está en ningún montaje | R13 v2 y R18 |

## Los datos

| | HI-Small | LI-Medium | HI-Large | LI-Large |
| --- | --- | --- | --- | --- |
| Para qué | Diseñar y ajustar | Examen | Examen | Examen |
| Transferencias | 5,1 millones | 31,3 millones | 179,7 millones | 176,1 millones |
| Historia, sin medir | Días 1 a 4 | Del 1 al 4/9 | Del 1 al 28/8 | Del 1 al 28/8 |
| Diseño y ajuste | Días 5-6 y 7-8 | No se usa | No se usa | No se usa |
| Examen | Ya abierto en la primera ronda | Del 5 al 16/9: 22.284.021 | Del 29/8 al 5/11: 128.341.676 | Del 29/8 al 5/11: 125.750.539 |
| Cola, que no se usa | Desde el 11/9 | Desde el 17/9 | Del 6/11 al 12/1/2023 | Del 6/11 al 12/1/2023 |
| Blanqueo, según IBM, en todo el fichero | 1 de cada 981 | 1 de cada 1.948 | 1 de cada 797 | 1 de cada 1.750 |

- Diseño y ajusto con los mismos días de HI-Small que en la primera ronda, para que las dos rondas se puedan comparar.
- Las fechas de los Large salen de la ficha de Kaggle y las comprobé sin etiquetas con "calidad_datos.md": hasta el 5/11 hay casi 2 millones de transferencias al día, y el 6/11 caen a unas 2.000 en HI-Large y a unas 300 en LI-Large.
- En los Large dejo un mes de historia porque sobra tiempo y porque R18 compara a cada cuenta con sus 4 semanas anteriores.
- LI-Small, HI-Medium y los días 9 y 10 de HI-Small ya están abiertos: ahora solo sirven para mirar volumen sin etiquetas (el diagnóstico de R10 y R13, la escala y el troceo).
- Cada Large pesa unos 17 GB de CSV, así que los pasos 2, 3 y 4 los procesan por semanas o por días. Antes comprobé con HI-Medium, con "--comprobar", que sale exactamente lo mismo, fila a fila.

## Lo que no cambia

- Las reglas solo usan la estructura: quién envía a quién, cuándo y cuánto. Nada de forma de pago, moneda concreta, día de la semana ni hora. Por ejemplo, en el simulador el 83 % del blanqueo va por ACH, que es solo el 11 % del tráfico: una regla que mirara eso aprendería el simulador, no el blanqueo.
- Se mide por transferencias, con los mismos señuelos (mismo día, mismo tipo y cuenta igual de activa), el mismo lift, la misma p exacta y la corrección de Holm. Los señuelos del mismo día importan: en los Large, de lunes a jueves hay unos 1,9 millones de transferencias al día, en fin de mes más del doble y en fin de semana menos de la mitad.
- En diseño solo valen las variantes que marcan al menos 20 transferencias cada día, y gana la de más lift entre las que superan 1 cada día.
- En ajuste, cada versión se mide una sola vez y se queda si su lift es mayor que 1, su p después de Holm menor que 0,05 y su lift mayor que 1 en cada uno de los dos días. En ese Holm cuentan todas las versiones de esta ronda que se midan, también las descartadas.
- Las 8 reglas de "freeze-v1" no se tocan. Las nuevas van al lado, con código propio.

## Las reglas nuevas

| Código | Regla | Qué busca | Variantes |
| --- | --- | --- | --- |
| R14 | Colectora | Recibe de varias cuentas en 24 h, la mayoría nuevas para ella, y en las 6 h siguientes saca casi todo hacia una o dos cuentas. Es lo que hace una mula: recoger y pasar | Mínimo de 3 o 5 cuentas; saca el 80 % o el 90 % |
| R06 v2 | Abanico de entrada con un solo filtro | Como R05, pero pidiendo solo que la mayoría de quienes envían sean nuevos, sin lo de la moneda. Comprueba si R06 fallaba por llevar dos filtros, la explicación que dejé abierta en H2 | 24 o 72 h; mínimo de 3 o 5 |
| R16 | Ordenantes de un solo uso | Como R05, pero la mayoría de quienes le envían no han enviado a nadie más en los 6 días anteriores: cuentas que solo existen para un envío | 24 o 72 h; mínimo de 3 o 5 |
| R10 v3 | Reunión y reparto con cambio brusco | Recibe de al menos el mínimo de cuentas y paga a al menos el mínimo, y las dos cifras son como mínimo el doble que en el plazo anterior. Marca solo la primera transferencia de cada cuenta que le envía y la primera a cada cuenta a la que paga. No salta si en el plazo trata con más de 50 cuentas distintas, como R17, para no saltar con los centros de pago | 24 o 72 h; mínimo de 3 o 5 |
| R17 | Grupo coordinado | Un grupo de cuentas que no se conocían envía en menos de 24 h a los mismos destinos nuevos. Con capas, además, ese grupo reenvía a otro en las 48 h siguientes. No cuentan las cuentas con más de 50 contrapartes, para no saltar con los centros de pago | Grupo de 2 por 2 o de 3 por 3; con o sin capas |
| R02 v2 | Ciclo largo | El ciclo en orden de R02, que llegaba a 5 saltos, ahora hasta 8 | 48 o 96 h; importe parecido al 10 % o al 20 % |
| R09 v2 | Reparto y reunión | La misma regla de la primera ronda, que solo cayó por volumen | 72 o 120 h; mínimo de 3 o 5 |
| R13 v2 | Contagio afinado | Parte solo de las alertas de R01, R03 y R08, con sus versiones congeladas. Señala, como R13, la cuenta que envía la transferencia que dispara la alerta, y marca solo sus envíos a destinos nuevos para ella dentro del plazo | 6, 24, 48 o 72 h; basta una fuente o hacen falta dos distintas |
| R18 | Cambio de conducta, solo en los Large | Ese día la cuenta envía a 3 o 5 veces más cuentas distintas, o 3 o 5 veces más importe, que su media diaria de los 28 días anteriores. Marca sus envíos de ese día, sin contar autotransferencias | Destinos o importe; 3 o 5 veces |

Algunos detalles:

- **Nuevo** quiere decir lo mismo que en R06 y R08: es la primera vez que esa pareja de cuentas aparece en la historia que mira la regla.
- **R10 v3.** Una cuenta que cada semana recibe de 30 y paga a 30 es un negocio con mucho movimiento: R10 v2 saltaba con ella y marcaba sus 1.500 transferencias, y R10 v3 no salta, porque no ha cambiado. Una que solía tratar con 3 y un día recibe de 8 y paga a 8 sí salta, con 16 marcas, una por cuenta. Y una que trata con más de 50 cuentas en el plazo no salta nunca. El doble no basta para frenarla, porque una cuenta de nóminas puede pasar de pagar a pocas a pagar a miles a fin de mes. En HI-Medium la alerta típica de R10 tenía 11 contrapartes, pero la más grande tenía 36.008: aun con una marca por cuenta, 100 alertas de 16 marcas y una así darían una media de 372.
- **R13 v2.** Las fuentes son R01, R03 y R08 porque son las de más lift en la prueba de HI-Small (de 53 a 120) y con menos de 25 revisadas por acierto, mientras que R13 partía casi siempre de R04, la que más marca. Con dos fuentes, la cuenta tiene que haber hecho saltar dos de las tres en el plazo. Un ejemplo: R03 salta porque A recibe en euros y reenvía en yuanes; si después A paga a una cuenta a la que nunca había pagado, se marca, y si paga a su proveedor de siempre, no.
- **R13 v2 no pasa de 72 h.** R13 marca todo lo que envía la cuenta, y en plazos largos se cuela su actividad normal: es justo lo que estropeó a R10 con 72 h. Además, en el simulador el dinero de un montaje se mueve en horas o en pocos días. R02 v2 y R09 v2 sí llegan a 96 y 120 h, porque solo marcan un ciclo o un reparto completo, que es raro que salga por casualidad.
- **R18** lleva un mínimo para no saltar con cuentas que casi no se mueven: al menos 5 cuentas distintas ese día en la variante de destinos, el mismo mínimo que los abanicos, y al menos 10.000 $ en la de importe, el umbral de declaración que ya usa R12. Ninguno sale de mirar etiquetas. Una cuenta sin actividad en esos 28 días tiene media 0 y salta en cuanto llega al mínimo: es la cuenta dormida que se despierta, que el catálogo de indicadores recoge y que en la primera ronda dejé fuera porque con 10 días no se podía medir.

## Cómo se elige cada regla

- Todas menos R18 siguen la elección en diseño y el criterio de ajuste de siempre.
- En R13 v2, en diseño solo valen además las variantes que marcan menos del 1 % de las transferencias del diseño. El plazo lo eligen los datos, no yo.
- R02 v2 y R09 v2 marcan poco. Si ninguna de sus variantes llega a 20 marcas cada día, en vez de descartarse pasa a ajuste la de más lift en diseño entre las que marcan algo. Se queda si, contando diseño y ajuste, tiene al menos 5 marcas y el límite inferior del intervalo de confianza al 95 % (Clopper-Pearson) de la parte de sus marcas que es blanqueo llega a 10 veces la proporción de blanqueo de esos días, y si en ajuste tiene lift mayor que 1 y p después de Holm menor que 0,05. No pido lift en cada día, porque con tan pocas marcas un día puede no tener ninguna. Por ejemplo, con 5 marcas y 5 aciertos el límite inferior es del 48 %, unas 470 veces la proporción de blanqueo de HI-Small.
- R18 no se diseña, porque HI-Small dura 10 días y no tiene el mes de historia que necesita. Sus cuatro variantes van tal cual al examen de los Large, sin ajuste.

## Las hipótesis

Siguen a H1 a H6. Cada regla se juzga por separado: si una falla, lo cuento tal cual y las demás no cambian.

| | Qué digo | Cómo lo mido | La doy por buena si... |
| --- | --- | --- | --- |
| H7 | Las reglas nuevas que se quedan en ajuste encuentran más blanqueo que el azar en datos que no usé para diseñarlas | Lift y p frente a señuelos en el examen de LI-Medium, con Holm entre las nuevas que se quedan | Regla a regla, con lift mayor que 1 y p menor que 0,05 después de Holm. Digo cuántas lo cumplen de cuántas |
| H8 | Lo mismo, con casi seis veces más datos | Igual que H7, en HI-Large y en LI-Large por separado. R18 entra aquí, con sus cuatro variantes en el Holm | Lo mismo que H7, en cada uno |
| H9 | R10 v3 y R13 v2 quitan trabajo sin perder calidad | Frente a R10 v2 y R13, congeladas, en el mismo examen de LI-Medium | Los escalones de abajo |
| H10 | Las 8 reglas de "freeze-v1" siguen funcionando y en el mismo orden | Lift y p en los tres exámenes, con Holm entre las 8, y el Kendall entre su orden por lift en la prueba de HI-Small y en cada examen | Cada regla, con lift mayor que 1 y p menor que 0,05 después de Holm; el orden, con un Kendall de al menos 0,6 en cada examen |
| H11 | R13 sirve para ordenar la bandeja | En el examen de LI-Medium, con las alertas de todas las reglas examinadas menos R13 y R13 v2, comparo las que suben con las que no. Una alerta sube si su cuenta, la que envía la transferencia que la dispara, hizo saltar R01, R03 o R08 en las horas anteriores, con el plazo de la variante elegida de R13 v2. Una alerta acierta si alguna de sus marcas es blanqueo, como en H2 | Las que suben aciertan más, con un test de Fisher de una cola y p menor que 0,05. Doy la proporción de aciertos de cada grupo |

Para H9 pongo tres escalones en vez de aprobado o suspenso. Así cada resultado tiene su nombre fijado de antemano y no hay tentación de mover la meta al ver los números:

| | R10 v3 | R13 v2 |
| --- | --- | --- |
| Cumple | Menos de 20 transferencias marcadas por alerta, de media, y lift igual o mayor que R10 v2 | Marca menos del 1 % de las transferencias del examen, y lift de al menos 3 |
| Mejora clara | Menos de 50 por alerta, de media, y lift igual o mayor que R10 v2 | Marca menos de la mitad que R13 y tiene más lift que R13 |
| No mejora | Lo demás | Lo demás |

- Menos de 20 por alerta es volver a lo que R10 daba en diseño, con margen. Si revisar una transferencia lleva un minuto, una alerta de R10 v2 en HI-Medium eran unas 25 horas; con la meta, serían 20 minutos como mucho.
- Que R10 v3 encuentre menos blanqueo en total que R10 v2 es seguro, porque marca mucho menos. Lo que no puede empeorar es el lift, que es la calidad de cada revisión, y por eso lo piden los dos escalones.
- La media por alerta es el total de transferencias marcadas entre el número de alertas, como en la primera ronda. Sin meta, doy también la mediana por alerta, los aciertos, las revisadas por acierto y las alertas por día de las cuatro reglas.
- Si R10 v3 o R13 v2 no pasan el ajuste, H9 queda sin evaluar para esa regla y lo digo. Si R13 v2 no pasa, H11 usa las 24 h de R13.
- En HI-Large y LI-Large doy H9 y H11 otra vez, como réplica, sin escalón propio.

Los grupos de Holm: en ajuste, todas las versiones de esta ronda; en cada examen, por un lado las nuevas que se quedan (con R18 en los Large) y por otro las 8 antiguas. H11 es un solo test y no lleva Holm.

Además, sin criterio de éxito: las formas que toca cada regla y las dos rondas juntas, contadas con cotas como en HI-Small; el lift por semana en los Large, para ver si las reglas se gastan con el tiempo, y todo repetido con señuelos solo del mismo día. Si da tiempo, ya como visto después, miraré si las cuentas que vuelven a saltar después de un caso archivado tienen más blanqueo.

## Cómo se examina

- El paso 14 es el examen de la segunda ronda. Como el paso 12, primero corre cada regla en un proceso aparte y guarda lo que marca en "datos/marcas/", sin etiquetas, y solo después pide las etiquetas por la puerta. Si algo falla en la primera parte, todavía no se ha visto nada y se puede repetir.
- Los Large se procesan por semanas, cada una con la historia que necesita. Antes de congelar compruebo, sin etiquetas, que trocear da exactamente las mismas marcas que sin trocear en la réplica de HI-Medium, regla a regla, también R18 aunque allí tenga menos historia: lo que se comprueba es que trocear no cambia nada. Si una regla no sale idéntica, no se trocea y va a una máquina mayor, o queda fuera de los Large y lo digo.
- Antes de congelar paso, sin etiquetas, una semana de HI-Large. Si tarda más de una hora o se queda sin memoria, el examen se hace en GitHub Codespaces (8 núcleos y 32 GB) con el mismo código, comprobando antes que el ensayo sale idéntico y que los datos tienen la misma huella SHA-256, como dice el apartado 2 de "decisiones_replicas.md".
- "freeze-v2" es una etiqueta de git. Quedan fijos "src/", los pasos 8 y 14, los dos planes, "pyproject.toml" y "uv.lock", y "registro/reglas.csv" tiene que ser idéntico al de la etiqueta. El paso 14 comprueba todo eso antes de empezar y no se repite si ya hay resultado. La pantalla va en su propia carpeta, fuera de "src/", para poder seguir programándola después de congelar, y lo que necesite instalar se añade antes de congelar.
- Antes de abrir nada, el paso 14 hace un ensayo con el ajuste de HI-Small y las etiquetas barajadas: todo tiene que salir al nivel del azar.
- Los exámenes van en orden, LI-Medium, HI-Large y LI-Large, una vez cada uno, y subo cada resultado a GitHub antes de abrir el siguiente. Así queda constancia de que ninguno se tocó viendo el anterior.
- Si un examen se corta después de pedir las etiquetas, lo relanzo y lo apunto, como dice el apartado 3 de "decisiones_replicas.md".

## Límites que ya sé

- En LI-Medium la historia es de 4 días, así que las reglas que miran más atrás, como R16 o las fuentes de R13 v2, empiezan el examen con menos pasado. Ya pasó igual en las réplicas.
- La proporción de blanqueo de la tabla es la de todo el fichero, cola incluida. Los señuelos se calculan con la del periodo que se mide.
- R18 llega al examen sin diseño, así que su resultado dice si la idea funciona, no si sus números son los mejores.
- R10 v3 no ve el blanqueo de una cuenta que trata con más de 50 cuentas en el plazo. Lo acepto: una alerta de miles de transferencias no la revisa nadie entera, y en HI-Medium el 90 % de las alertas de R10 no pasaba de 14 contrapartes.

## Si falta tiempo

Recorto en este orden: R17; LI-Large; H11, que se queda en la pantalla sin cifra, y R16. No recorto nunca este plan, el examen de LI-Medium, el de HI-Large, la pantalla mínima ni la prueba con usuarios. Lo que se recorte lo cuento en la memoria como no hecho.

## Lo que ya está visto

- Toda la primera ronda: sus resultados están en "experimentos/prueba/".
- De LI-Medium, HI-Large y LI-Large solo conozco lo que imprime el paso 2 al prepararlos: 16.041 transferencias de blanqueo y 456 intentos con patrón en LI-Medium, 225.546 y 16.467 en HI-Large, y 100.604 y 2.218 en LI-Large, que cuadran con lo que publica IBM. También conozco el informe de calidad, que no mira etiquetas. "registro/accesos_etiquetas.csv" no tiene ninguna petición de estos tres conjuntos.
- Las pruebas automáticas ("pruebas/test_calidad.py") abren los ficheros de etiquetas y de patrones de los tres conjuntos solo para comprobar que están bien formados: que los id coinciden con los de las transferencias, que la etiqueta solo vale 0 o 1 y que cada fila de los patrones está en los datos. No enseñan ninguna cifra ni ninguna transferencia, igual que pasó con LI-Small y HI-Medium en la primera ronda.
- Una incidencia: la página del conjunto en Kaggle enseña por defecto el principio de "HI-Large_Patterns.txt", y al bajar los ficheros de patrones con el navegador se abrieron un momento en una pestaña. No los he leído ni los uso para diseñar. La variante de R02 v2 con hasta 8 saltos estaba escrita el 20/11, antes de bajar nada.
- El diagnóstico de R10 y R13 ("pasos/13_diagnosticar_r10_r13.py", con el resultado en "experimentos/diagnostico/hi_medium.json") usa las marcas ya guardadas de HI-Medium, sin etiquetas. R10 da 810 alertas: la mediana es de 40 marcas y 11 contrapartes, el 90 % no pasa de 61 marcas y 14 contrapartes, y la más grande da 217.288 marcas con 36.008 contrapartes. El problema son unas pocas cuentas gigantes, no la alerta típica, y de ahí sale el tope de 50 contrapartes de R10 v3. R13 marca 1.118.920 transferencias, el 4,9 % del tráfico: el 91,8 % viene de R04 y solo el 2,2 % de R01, R03 o R08, y si además se pide destino nuevo quedan 2.138, menos del 0,01 %. Eso confirma R13 v2 tal como estaba, así que no la cambio.
- Las decisiones de este plan las tomé el 21 de noviembre de 2026, antes de pedir ninguna etiqueta de la segunda ronda.

## Cambios desde el primer commit

El pre-registro es el commit 18c9a12. Cualquier cambio posterior va aquí, con su fecha y su motivo, y siempre antes de pedir etiquetas de la segunda ronda.

- 21/11/2026. R10 v3 no salta si en el plazo trata con más de 50 cuentas distintas. Motivo: el diagnóstico de R10, sin etiquetas, enseña que la media la disparan unas pocas cuentas gigantes; con una marca por cuenta, una sola alerta de 36.008 contrapartes haría fallar la meta de menos de 20 de media aunque el resto fuera bien. El 50 es el tope que ya usa R17 para los centros de pago y queda muy por encima de las 14 contrapartes que no pasa el 90 % de las alertas. Además doy la mediana por alerta, sin meta. No cambian la meta de H9 ni ninguna otra regla.
- 21/11/2026, después del ajuste. R14 solo calcula sus candidatas desde 30 h antes del periodo medido. Es un cambio hecho después de pedir las etiquetas de HI-Small de la segunda ronda, y solo es posible porque no cambia ninguna alerta: R14 mira 30 h atrás, lo que impide repetir una alerta también, y solo cuentan las alertas del periodo medido, así que una candidata anterior ni salta en él ni impide que salte nada. El motivo es el coste, medido sin etiquetas: sin el recorte, en la réplica de HI-Medium R14 tendría que guardar a la vez 3.434 millones de sumas, 17 veces más que en el diseño de HI-Small, y seguramente no cabría en el Mac, ni en el troceo ni en el examen de LI-Medium; con él son 80 millones. Casi todo venía del principio de cada conjunto, donde todas las parejas de cuentas parecen nuevas. Lo comprobé antes de congelar: las cuatro variantes del diseño y la elegida en el ajuste de HI-Small dan exactamente las mismas alertas con y sin el recorte, así que sus cifras no cambian, y una prueba con datos inventados lo comprueba en el límite de las 30 h. No cambia ninguna otra regla.
- 22/11/2026, antes de freeze-v2 y antes de abrir ningún examen. Los Large los examino en mi Mac y no en Codespaces. La regla que puse era que, si una semana de HI-Large tardaba más de una hora, el examen iría a Codespaces. La escala, hecha sin etiquetas, dio 60 minutos para la semana del 22 al 28/8 y unos 74 para la semana más cargada del examen, así que en teoría tocaba Codespaces. Pero al mirarlo bien no tiene sentido: ninguna regla se quedó sin memoria (la que más usó, 10,3 GB) y la máquina de Codespaces tiene 8 núcleos, los mismos que mi Mac (Intel Core i9-9880H, 16 GB), así que no iría más rápida; solo tiene más memoria, y no hace falta. Además, la parte gratuita da unas 15 horas al mes de esa máquina y cada Large tarda unas 11, así que no daría para los dos. Por eso los examino en el Mac, por la noche, con el mismo código y en el mismo orden, y subo cada resultado antes de abrir el siguiente. Este cambio, como el recorte de R14, llega después de haber pedido las etiquetas de HI-Small, pero solo decide dónde se ejecuta el examen, no qué se mide, y lo he decidido por tiempo y coste, sin mirar ninguna etiqueta.
- 22/11/2026, antes de freeze-v2 y antes de abrir ningún examen. Antes de congelar comprobé en la réplica de HI-Medium que examinar por semanas da lo mismo que de una vez ("experimentos/segunda/troceo_hi_medium.json"). Salieron idénticas 17 de las 20 reglas. Las otras tres, R14 v1, R18 importe x3 y R18 importe x5, salieron distintas por semanas. Como el plan dice que una regla que no sale idéntica no se trocea, antes de seguir miré qué cambiaba, también sin etiquetas, con el paso 15 ("experimentos/segunda/troceo_diagnostico.txt"). La comprobación del troceo comparaba cada alerta entera, con su frase incluida, letra a letra. El paso 15 separa lo que marca cada regla, sus alertas y sus frases, y lo que salió es esto: en las tres reglas, por semanas marcan exactamente las mismas transferencias y dan las mismas alertas que de una vez (1.098.983 alertas en R18 importe x3, 606.597 en R18 importe x5 y 1.169 en R14 v1). Lo único que cambia es un dólar en la frase de unas pocas alertas, por ejemplo 13.716 $ en vez de 13.715 $: 3 frases en R18 importe x3, 2 en R18 importe x5 y ninguna en R14 v1 esta vez. Y no lo provoca el troceo: calculando dos veces de una vez, sin trocear, también cambian 6 y 3 frases. La explicación es que estas son las únicas reglas que suman muchos importes con céntimos, y al sumar decimales el ordenador puede variar en la última cifra según el orden de la suma. Normalmente no se nota, pero si un importe acaba justo en 50 céntimos, al redondearlo a dólares para la frase puede salir uno arriba o abajo. Por eso unas veces pasa y otras no. El examen no usa la frase, solo qué transferencias marca cada alerta, y lo que pide este plan son las mismas marcas, así que trocear no cambia ninguna cifra del examen. Por eso estas tres reglas también se examinan por semanas, como las demás. No he cambiado ninguna regla ni el paso 14.
- 23/11/2026, después de freeze-v2, durante los exámenes de HI-Large y LI-Large. R14 v1 queda fuera de los dos Large porque no cabe en la memoria de mi Mac. En HI-Large se quedaba sin memoria una y otra vez. Para intentar que cupiera escribí el paso 16, que hace el mismo examen que el paso 14 sin tocar nada de lo congelado y solo cambia cómo se reparte el trabajo: menos tareas a la vez y trozos de un día en vez de una semana. Aun así no cupo. Para estos casos el plan preveía una máquina más grande en GitHub Codespaces, pero con mi cuenta la mayor tenía 16 GB, la misma memoria que mi Mac. Así que dejé R14 v1 fuera de HI-Large y, después de comprobar sin mirar etiquetas que en LI-Large le pasaba lo mismo, también de LI-Large. Los dos se examinaron con las otras 19 reglas. Con una regla menos, la corrección de Holm cambia un poco, así que la repetí como si R14 v1 hubiera estado y no hubiera pasado: ninguna otra regla cambia de resultado. R14 v1 conserva su examen de LI-Medium, donde pasó. Lo escribo aquí al terminar los exámenes, pero cada decisión la subí a GitHub antes de pedir las etiquetas del examen al que afectaba, y "documentacion/incidencias_examenes.md" lo cuenta con sus horas. No he cambiado ninguna regla, ni los datos, ni la forma de medir.

## Lo que espero

Lo dejo escrito para compararlo después. Si algo no sale así, lo contaré igual.

- **H10.** Las 8 antiguas pasarán en los tres. El riesgo está en LI-Large, con la mitad de blanqueo, y en R10 y R13, que ya iban justas (lift de 1,6 a 2,2). Espero R03 y R08 arriba y R13 abajo.
- **H9.** R10 v3 debería cumplir en trabajo, porque por cómo está hecha deja unas 10 marcas por alerta; lo que no sé es si mantendrá el lift. En R13 v2, el 1 % lo veo probable y el lift de 3, en el aire.
- **H7 y H8.** De las nuevas, confío más en R10 v3, R13 v2 y R09 v2. Las del abanico de entrada son las más dudosas, porque en la primera ronda nada funcionó ahí. R18 no la puedo prever, porque no se diseña.
- **H11.** Creo que se cumplirá, porque las fuentes son las reglas de más lift.
