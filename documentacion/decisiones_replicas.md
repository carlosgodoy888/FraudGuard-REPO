# Decisiones antes de abrir las réplicas

El plan de evaluación ("plan_evaluacion.md") lo escribí antes de construir las reglas y quedó congelado con la etiqueta "freeze-v1", así que no lo toco. Al abrir la prueba final de HI-Small (paso 11, el 16 de noviembre de 2026) apareció un caso que el plan no resuelve, el veredicto de H2, y al preparar las réplicas vi otros que conviene dejar decididos antes. Los dejo escritos aquí antes de pasar LI-Small y HI-Medium (paso 12), para que ninguna decisión dependa de lo que salga en ellas. La fecha que cuenta es la del commit que añade este fichero.

Los resultados de la prueba final de HI-Small ya los conozco y están en "experimentos/prueba/hi_small.json". De LI-Small y HI-Medium no he mirado ninguna etiqueta: "registro/accesos_etiquetas.csv" no tiene ninguna petición de esos dos conjuntos. Tampoco los usé en el prototipo del curso pasado, que solo trabajaba con HI-Small: de LI-Small y HI-Medium solo listaba los nombres de los ficheros.

Nada de lo que hay aquí cambia los criterios del plan. Solo dice qué haré en los casos que el plan no prevé y deja escrito lo que espero antes de ver nada.

## 1. El veredicto de H2

H2 dice que el contexto mejora las reglas y se mide con dos parejas. El plan explica cómo se juzga cada una, pero no qué conclusión general sacar si una cumple y la otra no, que es lo que pasó en la prueba final:

| Pareja | Aciertan las alertas que el contexto conserva | Aciertan las que descarta | p después de Holm | Lift sin contexto y con él |
| --- | --- | --- | --- | --- |
| Abanico de salida (R07-R08) | 12 de 178 (6,7 %) | 6 de 357 (1,7 %) | 0,007 | 17,7 y 53,3 |
| Abanico de entrada (R05-R06) | 31 de 869 (3,6 %) | 25 de 834 (3,0 %) | 0,30 | 2,53 y 1,59 |

Lo escribiré así: **H2 no se cumple como afirmación general; se cumple para el abanico de salida y no para el de entrada.**

- Elijo la lectura más exigente porque este resultado ya lo conocía al decidirlo.
- El resultado del abanico de salida vale por sí solo, porque Holm se aplicó entre las dos parejas.
- No es mala suerte de dos días: en ajuste el abanico de entrada ya salió flojo (lift 1,20 en R05, sin llegar a p < 0,05 después de Holm, y 0,63 en R06).

Una explicación posible es que R06 aplica dos filtros (relación nueva y moneda poco habitual en la cuenta) y R08 solo uno (destino nuevo). No la he comprobado y se me ocurrió después de ver el resultado, así que no la doy como conclusión: queda como trabajo futuro, que sería probar el abanico de entrada con un solo filtro de contexto en datos que no se hayan usado.

## 2. Si una regla no cabe en memoria con HI-Medium

En la comprobación de escala (paso 10, "experimentos/escala/hi_medium.csv"), R13 llegó a 6.856 MB de memoria, casi 7 GB, leyendo solo el calentamiento de HI-Medium, que son 9,1 millones de transferencias. En la réplica leerá unos 31,9 millones, porque necesita 9 días de historia. Si la memoria creciera en proporción, no cabría en los 16 GB del portátil, aunque DuckDB puede pasar a disco parte del trabajo. El plan dice que, si una regla se queda sin memoria, se vuelve a lanzar y solo corren las que faltan, sin haber pedido ninguna etiqueta; lo que no dice es qué hacer si nunca cabe. Lo decido así, y solo paso a un escalón si falla el anterior:

1. Reinicio el portátil, no abro nada más y vuelvo a lanzar el mismo comando.
2. Libero más espacio en disco y lo vuelvo a lanzar, porque lo que no cabe en memoria se escribe en disco.
3. Paso el mismo código, el de "freeze-v1", en un ordenador en la nube con al menos 32 GB de memoria.
4. Si tengo a mano otro equipo con al menos 32 GB, lo paso en ese.
5. Si nada de eso es posible, hago una congelación nueva, "freeze-v2", que solo cambie cómo procesa la regla (por trozos) y no qué marca. Antes de usarla compruebo, sin mirar etiquetas, que marca exactamente las mismas transferencias que la versión congelada en todos los días de HI-Small y en el calentamiento de HI-Medium, y lo cuento en la memoria.
6. Si tampoco es posible, HI-Medium no se pasa: H1, H4 y H5 quedan sin cerrar y LI-Small se presenta como resultado parcial.

En los escalones 3 y 4, antes de abrir nada, paso en ese equipo el ensayo del paso 12 ("--ensayo"), que usa el ajuste de HI-Small con las etiquetas barajadas. Sus resultados ya están en "experimentos/prueba/ensayo/", así que los números tienen que salir idénticos; solo pueden cambiar la fecha y los segundos. Los datos los copio tal cual y compruebo con su huella SHA-256 que son los mismos. Así queda demostrado que el otro equipo da lo mismo que el portátil.

Lo que no haré en ningún caso es quitar una regla, cambiar sus parámetros o pasar HI-Medium con menos reglas: sería cambiar el experimento después de haber visto LI-Small.

## 3. Si el paso 12 se corta después de pedir las etiquetas

El paso 12 trabaja en dos fases. En la primera pasa cada regla sin etiquetas y guarda lo que marca; en pantalla sale una línea por regla, de R01 a R13. Si se corta ahí, no se ha visto nada y basta con volver a lanzarlo. En la segunda pide las etiquetas, lo que queda apuntado en "registro/accesos_etiquetas.csv", compara con los señuelos y guarda el resultado, y no enseña nada en pantalla hasta haberlo guardado.

Si se corta en la segunda fase (por memoria, porque se llena el disco o porque el portátil se duerme), en el registro quedará una petición de etiquetas sin resultado. En ese caso vuelvo a lanzar el mismo comando y apunto al final de este fichero la fecha, el error y que lo relancé. Es honesto por dos motivos: del intento cortado no se ve nada, y el cálculo es exacto y no tiene azar, así que el segundo intento da justo lo que habría dado el primero. Si vuelve a cortarse por memoria, sigo los escalones del apartado 2.

## 4. Espacio en disco antes de HI-Medium

El 18 de noviembre el disco del portátil tenía 23 GB libres de 932 (el 98 % ocupado). Lo que no cabe en memoria lo escriben en disco DuckDB (en "datos/temporal/") y el propio sistema, y con HI-Medium pueden pasar las dos cosas a la vez. Si el disco se llena en la primera fase no pasa nada; en la segunda, sería el caso del apartado 3. LI-Small es más pequeño y no lo necesita. Antes de HI-Medium, en este orden:

1. Libero espacio, borrando o sacando cosas del portátil, hasta tener al menos 60 GB libres, y lo compruebo con "df -h ." justo antes de lanzarlo. Los 60 GB son una estimación con margen, no una cifra medida.
2. Si no llego, llevo "datos/temporal/" a un disco externo con un enlace, sin tocar el código ("datos/" no está congelado ni se sube a GitHub).
3. Si tampoco, lo paso en la nube, como en el apartado 2.
4. Si nada de eso es posible, lo lanzo con el espacio que haya, sabiendo que si se corta se aplica el apartado 3.

## 5. H5 si no se cumpliera H1

H5 toma las reglas que pasan H1 en las dos réplicas y mira si cada una sigue pasando, en la prueba de HI-Small, solo dentro de ACH. Si ninguna regla pasara H1, no habría ninguna que comprobar. El paso 12 escribiría que H5 no se cumple, pero lo correcto es decir que no se puede evaluar, y así lo escribiré. Como dato, en la prueba de HI-Small las 8 reglas congeladas siguen pasando solo dentro de ACH, con lifts de 4,8 a 101,9.

## 6. Lo que espero antes de abrir las réplicas

Lo dejo escrito para compararlo después. Si algo no sale como espero, lo contaré igual.

- **H1.** Creo que se cumplirá. Las reglas más estables entre ajuste y prueba son R03 (salto de moneda, lift 116,6 y 119,6) y R04 (paso rápido, 8,7 y 8,4). El riesgo está en LI-Small: tiene la mitad de blanqueo y solo 117 intentos con patrón en todo el conjunto, frente a 370 en HI-Small, así que las reglas de patrones tendrán pocos aciertos.
- **H4.** Está en riesgo. Entre el ajuste y la prueba de HI-Small, que son el mismo conjunto, el Kendall del orden por lift ya fue de 0,29 (10 de las 28 parejas de reglas cambiaron de orden), y el plan pide al menos 0,6 en cada réplica. El motivo es que varios lifts salen de muy pocos aciertos esperados (entre 0,1 y 0,6) y cambian mucho con unos pocos casos. Espero que se mantengan los extremos, R03 arriba y R13 abajo, y que se muevan las del medio.
- **H5.** Se cumplirá si se cumple H1, por lo que digo en el apartado 5.
- **R13.** Espero que vuelva a ser la de lift más bajo, aunque supere al azar por la cantidad de transferencias que marca.
- **Los viernes.** En la prueba de HI-Small, el viernes dio un lift más bajo que el sábado en 7 de las 8 reglas (todas menos R01), y creo que puede deberse a que los viernes hay más tráfico. Las réplicas también tienen viernes (el día 9 en LI-Small, y el 9 y el 16 en HI-Medium), así que miraré si se repite.

## 7. Dos análisis más, sin criterio de éxito

También los decido antes de abrir nada. No cambian ningún criterio del plan: sirven para entender los resultados y salen de los ficheros que guarda el paso 12, sin volver a pedir etiquetas.

- El Kendall de H4 calculado también con los lifts de los señuelos del mismo día, que el paso 12 ya guarda.
- El lift de cada regla en cada día de las réplicas, para ver si los viernes vuelven a salir más bajos.

## 8. Orden y registro

Paso LI-Small, subo su resultado a GitHub y solo después abro HI-Medium, para que quede constancia de que una réplica no se tocó viendo la otra. Cualquier incidencia de las réplicas la apunto aquí debajo, con su fecha.

## Incidencias

Ninguna. LI-Small se pasó el 18 de noviembre a las 03:13 y HI-Medium terminó ese mismo día a las 03:59, los dos a la primera y con 111 GB libres en el disco, así que no hizo falta aplicar los apartados 2, 3 ni 4.
