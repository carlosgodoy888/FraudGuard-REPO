# Plan de evaluación de las reglas de blanqueo

## Para qué sirve

Las reglas de blanqueo no las elige un algoritmo: las diseño yo. Y eso hace muy fácil engañarse sin querer. Puedo ajustar una regla hasta que salga bien con los mismos datos con los que luego la juzgo, o probar tantas que alguna parezca buena por pura suerte. Para evitarlo, aquí dejo escrito cómo se mide cada regla antes de construirla, igual que hice con el modelo de tarjetas. Este documento se congela junto con las reglas y no se toca después de abrir la prueba final.

## Los datos

| | HI-Small | LI-Small | HI-Medium |
| --- | --- | --- | --- |
| Para qué | Diseñar, elegir y prueba final | Repetir la prueba con la mitad de blanqueo | Repetir la prueba a más escala |
| Transferencias | 5,1 millones | 6,9 millones | 31,9 millones |
| Días simulados | 10, más una cola del 11 al 18 | 10, más una cola del 11 al 17 | 16, más una cola del 17 al 28 |
| Blanqueo, según IBM | 1 de cada 981 | 1 de cada 1.942 | 1 de cada 905 |

Con HI-Small basta para diseñar, pero no para comprobar. La primera hipótesis pide datos que no se hayan usado para diseñar, y la cuarta compara el orden de las reglas entre conjuntos. Para eso están LI-Small y HI-Medium, que solo he mirado sin etiquetas: cuántas transferencias hay cada día, las formas de pago y el tamaño de las cuentas. HI-Medium cabe en el portátil, pero tiene cuentas con más de un millón de transferencias, así que las reglas se escriben en DuckDB por ventanas de tiempo.

## Las trampas del simulador

Antes de diseñar nada miré, solo con los seis primeros días de HI-Small, qué rasgos sencillos delatan el blanqueo demasiado bien:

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

Hay tres cosas más que se ven sin etiquetas:

- **El arranque.** El primer día todas las parejas que se transfieren dinero son nuevas; el segundo, el 38 %, y a partir del quinto, solo el 4 %. Por eso los cuatro primeros días solo sirven de historia.
- **El ritmo de la semana.** El fin de semana el tráfico normal baja a menos de la mitad y el blanqueo no, así que el fin de semana parece sospechoso sin serlo. Los viernes pasa lo contrario: hay entre un tercio y la mitad más de transferencias. Y la prueba final de HI-Small cae justo en viernes y sábado, dos días de la semana que no salen ni en diseño ni en ajuste.
- **El orden del fichero.** Delataba el blanqueo. Ya está arreglado y lo cuento en "datos.md".

De ahí sale una norma para todas las reglas: solo pueden usar la estructura, es decir, quién envía a quién, cuándo y cuánto en relación con otras transferencias. No pueden usar la forma de pago, qué moneda es (sí si cambia de una transferencia a otra), el día de la semana ni la hora, ni franjas de importe elegidas mirando etiquetas. Sí pueden dejar fuera las autotransferencias, porque mover dinero entre tus propias cuentas no es blanqueo por sí solo.

## Qué es una regla y qué es una alerta

Una regla tiene un código (R01, R02...), un nombre, una versión, sus parámetros y los días de historia que necesita. También dice a qué patrón del simulador se parece y con qué indicador del catálogo oficial de riesgo se corresponde. Recibe transferencias y devuelve alertas, sin ver nunca las etiquetas.

Una alerta dice qué transferencia la dispara, cuándo, qué cuentas están implicadas, qué transferencias la justifican y una frase con los hechos, por ejemplo "A envió 9.800 $ a B el día 5 y B le devolvió 9.500 $ el día 6". Las reglas solo miran hacia atrás: una alerta solo usa transferencias anteriores o del mismo minuto. Ninguna usa el "id" ni el orden del fichero.

Se mide por transferencias, porque así vienen las etiquetas. Cuentan las que disparan una alerta y las que la justifican, cada una una vez. Las cuentas y los casos se dan como información extra.

## Cómo se mide una regla: los señuelos

Que una regla encuentre blanqueo no demuestra nada; tiene que encontrar más que eligiendo al azar. Por eso cada transferencia que marca se compara con sus señuelos: transferencias del mismo día, del mismo tipo (autotransferencia o no) y de una cuenta igual de activa. Así una regla no parece buena solo por caer en un día concreto o en las cuentas de actividad media.

La actividad de una cuenta es cuántas transferencias envía en el periodo que se mide. Las cuentas se reparten en deciles; las que envían lo mismo van juntas, y el 1 % más activo va aparte, porque son pocas cuentas que mueven mucho (en diseño, unas 1.080 cuentas con más de 30 envíos mueven el 14 % de todo). Salen 9 grupos, con los mismos cortes en diseño y en ajuste.

Con eso se calcula:

- **El lift**: cuántas veces más blanqueo encuentra la regla que sus señuelos. En cada grupo, lo esperado al azar es lo que marca la regla por la proporción de blanqueo del grupo.
- **La p**: la probabilidad de encontrar lo mismo o más por pura suerte. Se calcula exacta, sin sortear nada: dentro de cada grupo, el blanqueo que cae al azar sigue una distribución hipergeométrica, y luego se juntan los grupos. Es lo que darían infinitos sorteos de señuelos.
- **La corrección de Holm**: cuantas más reglas se prueban, más alto se pone el listón de la p. En ajuste cuentan todas las versiones medidas, también las descartadas y R00. Lo que se prueba en diseño no cuenta, porque ahí no se decide nada. En la prueba final y en las réplicas cuentan las reglas congeladas.
- Y, como información: el lift de cada día, las alertas por día, cuántas transferencias hay que revisar por cada blanqueo encontrado, cuántas cuentas toca la regla y, en diseño y ajuste, cuántos intentos con patrón.

Dos avisos. Con tantos datos, la p sale minúscula casi siempre, así que lo que de verdad dice si una regla sirve es el lift. Y la p es algo optimista, porque el blanqueo va en grupos y no en transferencias sueltas. Por eso se pide lift en cada día de ajuste por separado y se repite todo en las réplicas.

Para H5, los grupos se forman con todas las transferencias y luego se mide solo dentro de ACH. Para H6, el blanqueo con patrón sale del cálculo. La comprobación de robustez usa señuelos solo del mismo día.

El paso 7 probó el método en diseño antes de medir ninguna regla. Con las etiquetas barajadas, todo salió al nivel del azar. Con las reales, lo que va por ACH siguió casi 3 veces por encima del azar con señuelos (sin ellos salía 7): los señuelos quitan la parte de la trampa que se debe a la actividad de las cuentas, pero no se comen una señal de verdad.

## Los periodos y cuándo se queda una regla

En HI-Small:

- **Días 1 a 4, calentamiento.** Solo sirven de historia; ahí no se mide.
- **Días 5 y 6, diseño.** Construyo las reglas y fijo sus parámetros mirando las etiquetas. Cada consulta queda apuntada.
- **Días 7 y 8, ajuste.** Cada versión se mide una sola vez. Se queda si tiene un lift mayor que 1, una p menor que 0,05 después de Holm y un lift mayor que 1 en cada uno de los dos días por separado. Si después la cambio, es una versión nueva y también cuenta para Holm.
- **Días 9 y 10, prueba final.** Sellada hasta la congelación.
- **La cola.** No se usa nunca.

LI-Small y HI-Medium se preparan con los pasos 2 y 4 sin mirar etiquetas y quedan sellados igual que la prueba final. Sus días 1 a 4 son historia, y se mide del 5 al 10 en LI-Small y del 5 al 16 en HI-Medium.

## Cómo se elige cada regla

1. En el código, antes de mirar, cada regla trae entre 2 y 6 variantes de sus parámetros.
2. El paso 8 las mide todas en diseño. Solo valen las que marcan al menos 20 transferencias cada día; si ninguna llega, la regla queda descartada en diseño y no pasa a ajuste. De las que valen elige la de más lift entre las que superan 1 cada día, lo mismo que se pide en ajuste. Si ninguna lo supera, pasa la de más lift y decide ajuste, para que R00 y las parejas de H2 se midan siempre.
3. La elegida se apunta en "registro/reglas.csv" como versión nueva y se mide una sola vez en ajuste, salga bien o mal.

Algunos detalles:

- Los umbrales van relativos a la propia cuenta cuando tiene sentido, con un mínimo fijo. Por ejemplo, un abanico pide un mínimo de cuentas distintas y, además, el doble que en el plazo anterior. Así una regla no salta de más un viernes.
- R00 tiene una sola variante: su corte es el percentil 90 del importe en diseño.
- R06 y R08 no tienen variantes propias: usan la versión que eligieron R05 y R07. Así sus alertas son siempre una parte de las de la regla base, y H2 compara lo mismo.
- R12 usa la franja de 8.000 a 9.999 $, justo por debajo del umbral de declaración de 10.000 $ de Estados Unidos, que no sale de mirar etiquetas.
- Al principio el paso 8 elegía solo por el lift total. Así R10 se quedó con una variante de 6 alertas y un día con lift 0, que en ajuste no acertó nada. Desde entonces pide también que el lift supere 1 cada día. Con eso solo cambia R10, que se mide otra vez como versión 2; la versión 1 sigue en el registro como descartada y cuenta para Holm.
- R13 parte de las reglas que en diseño pasaron el mínimo con lift de al menos 2 (R01, R03, R04, R07, R08, R10 y R11), cada una con su versión elegida. Coinciden con las que se quedaron en ajuste, pero las elijo por diseño para que el ajuste de R13 no salga mejor de lo que es. Señala la cuenta que envía la transferencia que hace saltar la alerta, no todas las que salen en ella, porque en los primeros días hay alertas con miles de cuentas de paso. Marca solo sus envíos posteriores dentro del plazo (24 o 72 h), y con alcance entidad también los de las otras cuentas de su entidad, que salen del fichero de cuentas. Las fuentes se calculan con los 9 días de historia que necesita R13, y con más historia algunas alertas dejan de contar como nuevas: R10 da 22 alertas en diseño en vez de 30.
- Las variantes de R02 y R09 las ajusté después de ver cómo son los ciclos y los repartos del simulador en calentamiento y diseño, sin mirar su lift. Está en el registro de accesos.

## Las reglas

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
| R13 | Contagio | Envíos de una cuenta, o de otra de su misma entidad, poco después de que hiciera saltar otra regla | Ninguno (va a por el blanqueo sin patrón) | No lo recoge (es revisar toda la actividad del cliente) |
| R00 | Referencia ingenua | El 10 % de transferencias más grandes | Ninguno | Solo para comparar |

Los indicadores son los del *Catálogo de indicadores de riesgo 2024: entidades de crédito*, de la Comisión de Prevención del Blanqueo de Capitales e Infracciones Monetarias. El catálogo no los numera, así que en la tabla les pongo un nombre corto. Esto es lo que dice cada uno:

- **Cuenta que solo recibe de terceros** (apartado "En la operativa con cuentas y depósitos"): "Cuentas que registran como única actividad la recepción de transferencias de fondos procedentes de terceros".
- **Muchos ordenantes, un beneficiario** y **un ordenante, muchos beneficiarios** (mismo apartado): cuentas que canalizan los fondos de un ordenante "hacia múltiples beneficiarios" o que los reciben "desde múltiples ordenantes hacia un mismo beneficiario".
- **Fraccionamiento** (apartado "De fraccionamiento de las operaciones"): "La realización por un mismo cliente, o por varios que actúan de forma coordinada, de varias operaciones del mismo tipo".

Del salto de moneda, el catálogo solo recoge los cambios de moneda en efectivo, no en transferencias. Varias reglas no tienen un indicador explícito (los ciclos, la ida y vuelta, el salto de moneda o las cadenas), y eso también es un dato: dice qué formas de blanqueo se quedan fuera del catálogo. El patrón bipartite del simulador no tiene regla propia; lo cubren en parte R09 y R10.

Espero que R12 falle, porque el troceo no está entre los patrones del simulador, y si falla, también es un resultado. R13 es la apuesta nueva. En el simulador, cada organización criminal controla todas las cuentas de sus patrones, y su blanqueo "sin patrón" son sus otros pagos. Revisar toda la actividad de un cliente que ya ha saltado es lo que hace un banco de verdad, y es la única forma razonable de llegar al casi 40 % de blanqueo que ninguna regla de patrones ve. La cuenta dormida que se despierta, que el catálogo sí recoge ("Cuentas que permanecen inactivas durante un tiempo" y que de pronto empiezan a moverse), la dejo fuera, porque con 10 días no se puede decir en serio que una cuenta esté dormida.

## Las hipótesis

Las cinco del anteproyecto se mantienen; aquí concreto cómo se miden. La sexta la añadí al escribir este plan, antes de ver ningún resultado.

| | Qué digo | Cómo lo mido | La doy por buena si... |
| --- | --- | --- | --- |
| H1 | Al menos una regla encuentra más blanqueo que el azar en datos que no usé para diseñarla | Lift y p frente a señuelos en LI-Small y HI-Medium | Al menos una regla congelada tiene p < 0,05 después de Holm en los dos |
| H2 | El contexto mejora las reglas | Parejas R05-R06 y R07-R08. Dentro de las alertas de la versión base, comparo las que el contexto conserva con las que descarta (test de Fisher) | En la prueba final, las conservadas tienen más blanqueo con p < 0,05 después de Holm y la versión con contexto tiene más lift. Cuento también cuánto blanqueo se pierde |
| H3 | Un modelo supervisado que usa las reglas funciona mejor que las reglas solas | Cuatro opciones en las mismas condiciones: (a) cuántas reglas saltan a la vez, (b) Isolation Forest, (c) XGBoost y (d) XGBoost con las reglas como variables. PR-AUC en la prueba final con su intervalo | El intervalo de la diferencia entre (d) y (a) no toca el cero. La diferencia entre (d) y (c) dice cuánto aportan las reglas |
| H4 | El orden de las reglas, de mejor a peor, se mantiene al cambiar de conjunto | Coeficiente de Kendall entre el orden por lift de la prueba de HI-Small y el de cada réplica | Llega a 0,6 en las dos. Con menos de 5 reglas congeladas lo doy solo como descriptivo |
| H5 | Las reglas siguen funcionando solo con ACH | H1 repetida con alertas y señuelos solo dentro de ACH | Cada regla que pasa H1 sigue pasando dentro de ACH. La que no, se apoyaba en la manía del simulador y lo digo |
| H6 | Las reglas también encuentran blanqueo que no sigue ningún patrón conocido | H1 repetida quitando del cálculo el blanqueo que sí está en los patrones | Al menos una regla supera al azar con p < 0,05 después de Holm. Espero que solo lo consiga R13 |

En H3, las cuatro opciones usan las mismas variables, calculadas con las 72 h anteriores de la cuenta que envía, sin contar su mismo minuto: el importe en dólares, si es autotransferencia, cuánto ha enviado la cuenta, a cuántas cuentas distintas, si la relación es nueva (no le había enviado nada en ese plazo) y cuántas horas hace de su último envío (72 si no hay ninguno). Nunca la forma de pago, la moneda concreta ni el "id". La opción (a) cuenta cuántas de las reglas que se quedaron en ajuste marcan cada transferencia, y (d) lleva una columna por cada una de esas reglas.

Los candidatos están cerrados: dos Isolation Forest (200 árboles, con 256 o 4.096 muestras) y, para (c) y (d), XGBoost de profundidad 3 o 6 con el blanqueo pesando 1 o la raíz del desbalance. Cada uno se entrena con 5 semillas y se promedia. Se entrenan con diseño y, dentro de cada opción, se eligen en ajuste con la misma regla que el modelo de tarjetas: gana la PR-AUC más alta, salvo que uno más sencillo (profundidad 3) no sea claramente peor. Lo hace el paso 9 y la elección queda en "experimentos/blanqueo/eleccion.json". Las reglas se eligieron mirando diseño, así que ahí parecen algo mejores de lo que son y (d) aprende a fiarse de ellas de más. Eso juega en su contra en la prueba final, no a favor.

Además doy tres análisis sin criterio de éxito: qué tipologías cubre cada regla, si los resultados aguantan con señuelos más simples (solo del mismo día) y cuánto saca la referencia ingenua.

## La congelación

Igual que con el modelo de tarjetas, la congelación es una etiqueta de git, "freeze-v1". Con ella quedan fijos el código de las reglas, los señuelos y la puntuación, "registro/reglas.csv" con el estado final de cada versión, las opciones de H3 y este plan. Después, una sola vez y en este orden:

1. El paso 11 abre la prueba final de HI-Small y mide H2, H3, H5 y H6, además del lift de cada regla.
2. El paso 12 pasa LI-Small.
3. El paso 12 pasa HI-Medium. Con las dos réplicas se cierran H1 y H4.

Cada paso comprueba antes que la etiqueta existe y que no ha cambiado nada congelado, escribe su fichero de resultados y no se puede repetir. Lo congelado es todo el código, los pasos 8, 9, 11 y 12, la elección de H3, este plan, "pyproject.toml" y "uv.lock", y el registro de reglas tiene que ser idéntico al de la etiqueta. Antes de pedir ninguna etiqueta, cada paso saca las alertas de todas sus reglas: si algo falla ahí, todavía no se ha visto nada y se puede repetir con el mismo código.

En la prueba de HI-Small:

- Holm se aplica entre las reglas congeladas. R00 se mide como referencia, y R05 y R06 solo para H2, sin entrar en Holm.
- En H2, una alerta acierta si alguna de las transferencias que la justifican es blanqueo. El test de Fisher es de una cola: si las alertas que conserva el contexto aciertan más que las que descarta. Holm, entre las dos parejas.
- En H3, las opciones elegidas se reentrenan con diseño y ajuste juntos, como el modelo de tarjetas. Los intervalos salen de 1.000 remuestreos, los mismos para todas las opciones. Además, sin criterio de éxito, cuánto pesa cada variable en (c) y en (d): la media del valor SHAP sin signo.
- En las tipologías, cuento cuántos intentos de cada una toca cada regla con al menos una transferencia marcada.

En las réplicas:

- Van en orden: el paso 12 no pasa LI-Small sin la prueba de HI-Small, ni HI-Medium sin LI-Small.
- Cada regla corre en un proceso aparte y guarda lo que marca en "datos/marcas/". Si una se queda sin memoria, se vuelve a lanzar y solo corren las que faltan, sin haber pedido ninguna etiqueta.
- Holm, entre las reglas congeladas. Una regla pasa si su lift es mayor que 1 y su p, después de Holm, menor que 0,05. También se mide con señuelos solo del mismo día.
- H1 se cumple si alguna regla pasa en las dos réplicas.
- H4 es el Kendall entre el orden de las reglas por lift en la prueba de HI-Small y en cada réplica.
- H5 toma las reglas que pasan H1 y mira si cada una sigue pasando, en la prueba de HI-Small, solo dentro de ACH.
- HI-Medium, que va la última, deja escritas H1, H4 y H5. La congelación se hizo el 16 de noviembre de 2026, después de revisar el diseño con el director en la reunión de seguimiento del 13, sin cambios. El anteproyecto la ponía el 13 de noviembre.

## Lo que ya está visto

Para que nada cuente como prueba a ciegas sin serlo:

- Las cifras generales del simulador (cuánto blanqueo hay, qué parte va por ACH, cuánto cubren los patrones) se han mirado en todo HI-Small, pero no dicen nada de ninguna regla.
- Las pistas del anteproyecto (que el contexto ayuda, el salto de moneda, la ida y vuelta) salieron de explorar HI-Small sin abrir los días de prueba. Aun así, por eso la comprobación de verdad de H1 son LI-Small y HI-Medium.
- La revisión de las trampas y la de la fuga del orden se hicieron solo con los seis primeros días.
- Para R13 conté en calentamiento y diseño, sin etiquetas, cuántas cuentas señalaba cada fuente y cuántas alertas salían. Así vi lo de las alertas con miles de cuentas.
- Para ajustar las variantes de R02 y R09 miré cómo son los ciclos y los repartos del simulador en calentamiento y diseño, sin mirar su lift.
- De LI-Small y HI-Medium solo se conoce el total de transferencias de blanqueo y de intentos con patrón, que el paso 2 imprime al prepararlos (3.565 y 117 en LI-Small, 35.230 y 2.756 en HI-Medium) y que cuadra con la proporción de blanqueo que publica IBM para cada conjunto. No se ha mirado ninguna etiqueta concreta ni ningún patrón.

Todas estas consultas a las etiquetas están apuntadas, con su motivo, en "registro/accesos_etiquetas.csv".
