# Plan de evaluación de las reglas de blanqueo

## Por qué lo escribo ahora

Las reglas de blanqueo no las elige un algoritmo: las diseño yo. Eso hace muy fácil engañarse sin querer, ajustando las reglas hasta que salen bien con los mismos datos con los que luego las juzgo, o probando tantas que alguna parece buena por pura suerte. Por eso dejo escrito cómo voy a medirlas antes de hacer ninguna, igual que hice con el modelo de tarjetas. Este documento se congela junto con las reglas y no se cambia después de ver la prueba final.

## Los datos y para qué sirve cada uno

| | HI-Small | LI-Small | HI-Medium |
| --- | --- | --- | --- |
| Para qué | Diseñar, elegir y prueba final | Réplica con la mitad de blanqueo | Réplica a más escala |
| Transferencias | 5,1 millones | 6,9 millones | 31,9 millones |
| Días simulados | 10 (cola del 11 al 18) | 10 (cola del 11 al 17) | 16 (cola del 17 al 28) |
| Blanqueo, según el artículo de IBM | 1 de cada 981 | 1 de cada 1.942 | 1 de cada 905 |

Con HI-Small basta para diseñar, pero no para comprobar: la primera hipótesis pide datos que no se hayan usado para diseñar, y la cuarta compara el orden de las reglas entre conjuntos. LI-Small y HI-Medium solo los he mirado sin etiquetas (cuántas transferencias hay cada día, formas de pago y tamaño de las cuentas). HI-Medium cabe en el portátil, pero obliga a escribir las reglas en DuckDB por ventanas de tiempo, porque hay cuentas con más de un millón de transferencias.

## Las trampas del simulador

Antes de diseñar nada revisé, solo con los seis primeros días de HI-Small (calentamiento y diseño), qué rasgos sencillos delatan el blanqueo demasiado bien:

| Rasgo | % del total | % del blanqueo | Veces la media |
| --- | --- | --- | --- |
| Forma de pago ACH | 11 % | 83 % | 7,4 |
| Wire o Reinvestment | 18 % | 0 % | 0 |
| Cambio de moneda dentro de la transferencia | 1,3 % | 0 % | 0 |
| Autotransferencia (a la misma cuenta) | 17 % | 0,2 % | casi 0 |
| Sábado o domingo | 13 % | 32 % | 2,5 |
| Pago en riyal saudí | 1,7 % | 6 % | 3,6 |
| Cuentas de actividad media (deciles 7 y 8) | 10 % | 37 % | 3,5 |
| Importe entre 1.000 y 100.000 $ | 42 % | 81 % | unas 2 |

A eso se suman tres cosas que se ven sin etiquetas:

- **El arranque.** El primer día todas las parejas que se transfieren dinero son nuevas, el segundo el 38 % y a partir del quinto solo el 4 %. Una regla que use "es la primera vez que se relacionan" no sirve de nada los primeros días.
- **El ritmo semanal.** El tráfico normal baja a menos de la mitad el fin de semana y el blanqueo no, así que el fin de semana parece sospechoso sin serlo. Los viernes pasa lo contrario: hay entre un tercio y la mitad más de transferencias. Y la prueba final de HI-Small cae justo en viernes y sábado, dos días de la semana que no salen ni en diseño ni en ajuste.
- **El orden del fichero**, que delataba el blanqueo y ya está arreglado (lo cuento en "datos.md").

La conclusión es una norma: las reglas solo pueden usar estructura, es decir, quién envía a quién, cuándo y con qué importe en relación con otros. No pueden usar la forma de pago, qué moneda concreta es (sí si cambia entre una transferencia y otra), el día o la hora, ni bandas de importe elegidas mirando etiquetas. Lo que sí pueden hacer es dejar fuera las autotransferencias, porque mover dinero entre tus propias cuentas no es blanqueo por sí solo.

## Qué es una regla y qué es una alerta

Cada regla tiene un código (R01, R02...), un nombre, una versión, el patrón del simulador al que se parece y el indicador del catálogo de indicadores de riesgo de 2024 para entidades de crédito con el que se corresponde (o "sin indicador" si el catálogo no recoge esa forma), sus parámetros y su memoria (cuántos días de historia necesita). Recibe transferencias y devuelve alertas, sin ver nunca las etiquetas.

Una alerta recoge la transferencia que la dispara, el momento, las cuentas implicadas, las transferencias que la justifican y una frase con los hechos, por ejemplo "A envió 9.800 $ a B el día 5 y B le devolvió 9.500 $ el día 6". Las reglas solo miran hacia atrás: una alerta en un momento dado solo usa transferencias hasta ese momento, y las del mismo minuto cuentan como simultáneas. Nada usa el "id" ni el orden del fichero.

Se mide por transferencias, porque así vienen las etiquetas: cuentan las que disparan una alerta y las que la justifican. Las cuentas y los casos se dan como información extra.

## Con qué se compara: los señuelos

Encontrar blanqueo no basta; hay que encontrar más que eligiendo al azar. Cada transferencia marcada se compara con sus señuelos: las transferencias del mismo día, del mismo tipo (autotransferencia o no) y de una cuenta igual de activa. La actividad es cuántas transferencias envía la cuenta en el periodo medido. Las cuentas se reparten en deciles, con los empates juntos y el 1 % más activo aparte, porque son pocas cuentas que mueven mucho: en diseño, unas 1.080 cuentas con más de 30 envíos mueven el 14 % de todo. Salen 9 grupos de actividad, con los mismos cortes en diseño y en ajuste.

Cuentan las transferencias que disparan una alerta y las que la justifican, una sola vez y solo si son del periodo medido.

- **Lift**: el blanqueo que encuentra la regla entre el que saldría al azar. En cada grupo, lo esperado es lo marcado por la proporción de blanqueo del grupo.
- **p**: la probabilidad de encontrar lo mismo o más por suerte. Se calcula exacta: en cada grupo, el blanqueo que cae al azar sigue una hipergeométrica, y se juntan los grupos. Es lo que darían infinitos sorteos de señuelos.
- **Holm**: en ajuste cuentan todas las versiones medidas allí, también las descartadas y R00. Lo que se prueba en diseño no cuenta, porque no decide nada. En la prueba final y en las réplicas cuentan las reglas congeladas.
- Además: el lift de cada día, las alertas por día, cuántas marcadas hay que revisar por cada blanqueo encontrado, cuántas cuentas toca la regla y, en diseño y ajuste, cuántos intentos con patrón.

Con tantos datos la p sale minúscula casi siempre, así que lo que dice si una regla sirve es el lift. Además sale algo optimista, porque el blanqueo va en grupos y no en transferencias sueltas. Por eso se pide lift en cada día de ajuste y se repite todo en las réplicas.

En H5 los grupos se forman con todo y se mide solo dentro de ACH. En H6 el blanqueo con patrón sale del cálculo. La comprobación de robustez usa señuelos solo del mismo día.

El paso 7 comprueba el método en diseño antes de medir ninguna regla: con las etiquetas barajadas todo tiene que salir al nivel del azar, y ACH, con las reales, tiene que seguir muy por encima.

## Cómo se usan los periodos

En HI-Small:

- **Días 1 a 4, calentamiento.** Sirven como historia para las reglas, pero ahí no se mide.
- **Días 5 y 6, diseño.** Creo las reglas, fijo sus parámetros y las mido con etiquetas. Cada acceso queda apuntado.
- **Días 7 y 8, ajuste.** Cada versión de regla se mide una sola vez y se queda si tiene un lift mayor que 1, una p menor que 0,05 después de Holm y un lift mayor que 1 en cada uno de los dos días de ajuste por separado. Si después cambio algo, es una versión nueva y cuenta para Holm.
- **Días 9 y 10, prueba final**, sellada hasta la congelación.
- **La cola** no se usa nunca.

LI-Small y HI-Medium se preparan con los pasos 2 y 4 sin mirar etiquetas y quedan sellados igual que la prueba. Los días 1 a 4 son historia, y se mide del 5 al 10 en LI-Small y del 5 al 16 en HI-Medium.

## Las reglas que voy a probar

Cada regla trae en el código de 2 a 6 variantes de parámetros, apuntadas antes de mirar. El paso 8 las mide en diseño y elige la de más lift entre las que marcan al menos 20 transferencias cada día. Esa queda en "registro/reglas.csv" como versión nueva y se mide una sola vez en ajuste, también si falla. Si ninguna variante llega a ese mínimo, la regla queda descartada en diseño y no pasa a ajuste. Los umbrales van relativos a la propia cuenta cuando tiene sentido, con un mínimo fijo, porque la prueba final cae en viernes y sábado. R00 tiene una sola variante: su corte es el percentil 90 del importe en diseño. R06 y R08 no tienen variantes propias: usan la versión que eligieron R05 y R07, así sus alertas son siempre una parte de las de la regla base y H2 compara lo mismo.

| Código | Regla | Qué busca | Patrón del simulador | Indicador del catálogo |
| --- | --- | --- | --- | --- |
| R01 | Ida y vuelta | A envía a B y B le devuelve un importe parecido en pocos días | Ciclo (de dos cuentas) | No lo recoge |
| R02 | Ciclo en orden | A→B→…→A, de 3 a 5 saltos, cada uno después del anterior | Ciclo | No lo recoge |
| R03 | Salto de moneda | Una cuenta recibe en una moneda y reenvía en otra en menos de un día | Ninguno concreto | No lo recoge |
| R04 | Paso rápido | Una cuenta recibe y reenvía casi todo en menos de un día | Random y stack | Cuenta que solo recibe de terceros |
| R05 | Abanico de entrada | Muchos orígenes distintos en pocos días | Fan-in | Muchos ordenantes, un beneficiario |
| R06 | Abanico de entrada con contexto | R05, pero con relaciones nuevas y moneda no habitual en la cuenta | Fan-in | El mismo que R05 |
| R07 | Abanico de salida | Muchos destinos distintos en pocos días | Fan-out | Un ordenante, muchos beneficiarios |
| R08 | Abanico de salida con contexto | R07, pero con destinos nuevos | Fan-out | El mismo que R07 |
| R09 | Reparto y reunión | A reparte entre varias cuentas que vuelven a juntarlo en C | Scatter-gather | Combina los dos anteriores |
| R10 | Reunión y reparto | Varias cuentas juntan dinero en B, que lo reparte entre otras | Gather-scatter | Combina los dos anteriores |
| R11 | Cadena | A→B→C→D con importes parecidos y cada paso rápido | Stack y random | Como R04, en cada eslabón |
| R12 | Troceo | Varias transferencias al mismo destino justo por debajo de un umbral | Ninguno (el simulador no trocea) | Fraccionamiento |
| R13 | Contagio | Transferencias de cuentas, o de cuentas de su misma entidad, que ya saltaron antes en otra regla | Ninguno (va a por el blanqueo sin patrón) | No lo recoge (es revisar toda la actividad del cliente) |
| R00 | Referencia ingenua | El 10 % de transferencias más grandes | Ninguno | Solo para comparar |

Los indicadores son los del *Catálogo de indicadores de riesgo 2024: entidades de crédito* de la Comisión de Prevención del Blanqueo de Capitales e Infracciones Monetarias. El catálogo no los numera, así que en la tabla les pongo un nombre corto y aquí va lo que dice cada uno:

- **Cuenta que solo recibe de terceros** (apartado "En la operativa con cuentas y depósitos"): "Cuentas que registran como única actividad la recepción de transferencias de fondos procedentes de terceros".
- **Muchos ordenantes, un beneficiario** y **un ordenante, muchos beneficiarios** (mismo apartado): cuentas que canalizan los fondos de un ordenante "hacia múltiples beneficiarios" o que los reciben "desde múltiples ordenantes hacia un mismo beneficiario".
- **Fraccionamiento** (apartado "De fraccionamiento de las operaciones"): "La realización por un mismo cliente, o por varios que actúan de forma coordinada, de varias operaciones del mismo tipo".

Del salto de moneda, el catálogo solo recoge los cambios de moneda en efectivo, no en transferencias. Varias reglas no tienen indicador explícito (los ciclos, la ida y vuelta, el salto de moneda o las cadenas), y lo diré tal cual: también es un dato saber qué formas del blanqueo se quedan fuera del catálogo. El patrón bipartite del simulador no tiene regla propia; lo cubren en parte R09 y R10.

R12 espero que falle, porque el troceo no está entre los patrones del simulador; si falla, también es un resultado. R13 es la apuesta nueva: en el simulador, cada organización criminal controla todas las cuentas de sus patrones, y su blanqueo "sin patrón" son sus otros pagos. Revisar toda la actividad de un cliente que ya ha saltado es lo que hace un banco de verdad, y es la única forma razonable de llegar al casi 40 % de blanqueo que ninguna regla de patrones ve. La cuenta dormida que se despierta (el catálogo sí la recoge: "Cuentas que permanecen inactivas durante un tiempo" y que de pronto empiezan a moverse) la dejo fuera, porque con 10 días no se puede definir "dormida" en serio.

## Las hipótesis

Las cinco del anteproyecto se mantienen; aquí concreto cómo se miden. La sexta la añado ahora, antes de ver ningún resultado.

| | Qué digo | Cómo lo mido | La doy por buena si... |
| --- | --- | --- | --- |
| H1 | Al menos una regla encuentra más blanqueo que el azar en datos que no usé para diseñarla | Lift y p frente a señuelos en LI-Small y HI-Medium | Al menos una regla congelada tiene p < 0,05 después de Holm en los dos |
| H2 | El contexto mejora las reglas | Parejas R05-R06 y R07-R08. Dentro de las alertas de la versión base, comparo las que el contexto conserva con las que descarta (test de Fisher) | En la prueba final, las conservadas tienen más blanqueo con p < 0,05 después de Holm y la versión con contexto tiene más lift. Cuento también cuánto blanqueo se pierde |
| H3 | Un modelo supervisado que usa las reglas funciona mejor que las reglas solas | Cuatro opciones en las mismas condiciones: (a) cuántas reglas saltan a la vez, (b) Isolation Forest, (c) XGBoost y (d) XGBoost con las reglas como variables. PR-AUC en la prueba final con su intervalo | El intervalo de la diferencia entre (d) y (a) no toca el cero. La diferencia entre (d) y (c) dice cuánto aportan las reglas |
| H4 | El orden de las reglas, de mejor a peor, se mantiene al cambiar de conjunto | Coeficiente de Kendall entre el orden por lift de la prueba de HI-Small y el de cada réplica | Llega a 0,6 en las dos. Con menos de 5 reglas congeladas lo doy solo como descriptivo |
| H5 | Las reglas siguen funcionando solo con ACH | H1 repetida con alertas y señuelos solo dentro de ACH | Cada regla que pasa H1 sigue pasando dentro de ACH. La que no, se apoyaba en la manía del simulador y lo digo |
| H6 | Las reglas también encuentran blanqueo que no sigue ningún patrón conocido | H1 repetida quitando del cálculo el blanqueo que sí está en los patrones | Al menos una regla supera al azar con p < 0,05 después de Holm. Espero que solo lo consiga R13 |

En H3, las cuatro opciones usan las mismas variables, calculadas solo con el pasado de cada cuenta: importe en dólares, si es autotransferencia, cuánto ha movido la cuenta antes, con cuántas cuentas distintas, si la relación es nueva y cuánto hace de su última transferencia. Nunca la forma de pago, la moneda concreta ni el "id". Se eligen en ajuste con la misma regla que el modelo de tarjetas: gana la PR-AUC más alta, salvo que una opción más sencilla no sea claramente peor.

Además doy tres análisis sin criterio de éxito: qué tipologías cubre cada regla, si los resultados aguantan con señuelos más simples (solo del mismo día) y cuánto saca la referencia ingenua.

## La congelación

Igual que con el modelo de tarjetas, la congelación es una etiqueta de git, "freeze-v1". Con ella quedan fijos el código de las reglas, los señuelos y la puntuación, "registro/reglas.csv" con el estado final de cada versión, las opciones de H3 y este plan. Después, una sola vez y en este orden:

1. Se abre la prueba final de HI-Small y se miden H2, H3, H5 y H6, además del lift de cada regla.
2. Se pasa LI-Small.
3. Se pasa HI-Medium. Con las dos réplicas se cierran H1 y H4.

Cada paso comprueba antes que la etiqueta existe y que no ha cambiado nada congelado, escribe su fichero de resultados y no se puede repetir. La fecha de la congelación la cierro con el director: el anteproyecto la ponía el 13 de noviembre y se retrasa unos días, sin salirse de la convocatoria de diciembre.

## Lo que ya está visto

Para que nada cuente como prueba a ciegas sin serlo:

- Las cifras generales del simulador (cuánto blanqueo hay, qué parte va por ACH, cuánto cubren los patrones) se han mirado en todo HI-Small, pero no dicen nada de ninguna regla.
- Las pistas del anteproyecto (que el contexto ayuda, el salto de moneda, la ida y vuelta) salieron de explorar HI-Small sin abrir los días de prueba. Aun así, por eso la comprobación de verdad de H1 son LI-Small y HI-Medium.
- La revisión de trampas de este documento y la de la fuga del orden se hicieron solo con los seis primeros días. Están apuntadas en "registro/accesos_etiquetas.csv".
- De LI-Small y HI-Medium solo se conoce el total de transferencias de blanqueo y de intentos con patrón, que el paso 2 imprime al prepararlos (3.565 y 117 en LI-Small, 35.230 y 2.756 en HI-Medium) y que cuadra con la proporción de blanqueo que publica IBM para cada conjunto. No se ha mirado ninguna etiqueta concreta ni ningún patrón.
