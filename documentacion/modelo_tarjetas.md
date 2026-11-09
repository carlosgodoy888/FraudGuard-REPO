# El modelo de tarjetas

## Qué es

Es la parte del proyecto que aprende de ejemplos. A cada compra le da una puntuación de sospecha entre 0 y 1. No decide si es fraude: ordena las compras para que un analista empiece por las más sospechosas. Con SHAP, cada puntuación se reparte entre las variables, así que se puede explicar por qué una compra sale arriba.

Las reglas del juego (qué candidatos, cómo elegir y cómo medir) las dejé escritas y subidas antes de entrenar nada en serio. Después elegí, congelé la elección y solo entonces abrí la prueba final, una sola vez.

## Con qué datos

Uso los datos limpios de la ULB con el reparto por tiempo que expliqué en "datos.md":

| | Compras | Fraudes |
| --- | --- | --- |
| Diseño | 170.235 | 342 (2 de cada 1.000) |
| Ajuste | 56.745 | 57 (1 de cada 1.000) |
| Prueba final | 56.746 | 74 (1 de cada 1.000) |

En ajuste y prueba hay la mitad de fraude que en diseño, seguramente porque el diseño incluye dos madrugadas y el resto cae en la tarde del segundo día. Por eso cada resultado se compara con su suelo y no con el de otro periodo. Y con solo 57 fraudes en ajuste, la lista de candidatos tenía que ser corta: elegir entre muchas opciones con tan pocos casos es elegir ruido.

El modelo ve las 28 componentes ("V1" a "V28") y el importe. No ve el "id", ni el periodo, ni "Time": son segundos desde la primera compra, así que en la prueba tendría valores nunca vistos, y la hora del día, con solo dos días, se mezcla con el día. Quiero que mire cómo es la compra, no cuándo se hizo.

Hay una pega que no puedo arreglar: la ULB calculó las "V" con PCA usando todas las compras, también las de la prueba. Es una pequeña fuga de origen y hay que tenerla en cuenta al leer los resultados.

## Los candidatos

| Modelo | Qué pruebo |
| --- | --- |
| Suelo | Puntúa todo igual. Marca lo mínimo que hay que superar. |
| Regresión logística | C = 0,01, 0,1 o 1, compensando o no que haya tan poco fraude. 6 versiones. |
| XGBoost | Profundidad 3 o 6 y el peso del fraude: 1, unos 22 o unos 500. 6 versiones, siempre con 500 árboles. |

Cada XGBoost se entrena con cinco semillas y se promedia, para no depender de la suerte de una. Dejé fuera SMOTE (inventa fraudes, y los pesos hacen lo mismo), las redes neuronales (no ganan nada aquí y se explican peor), la detección de anomalías (tira las etiquetas que sí tengo) y Random Forest (es de la misma familia que XGBoost).

## Cómo elegí

Mido con la PR-AUC, que resume cuánta precisión mantiene la lista a medida que va encontrando fraudes. La exactitud no sirve, porque decir siempre "no es fraude" acierta más del 99,8 %. Y la ROC-AUC sale casi perfecta en todos, así que la apunto solo como referencia.

La regla era: gana la PR-AUC más alta en ajuste, salvo que uno más sencillo no sea claramente peor. "Claramente peor" quiere decir que, comparándolos sobre los mismos 1.000 remuestreos, el intervalo del 95 % de la diferencia no toca el cero. El orden de sencillez es logística, XGBoost de profundidad 3 y XGBoost de profundidad 6.

Lo que salió en ajuste (todo en "experimentos/tarjetas/ajuste.csv"):

- El mejor fue XGBoost de profundidad 6 con todo el peso al fraude, con 0,79.
- La mejor logística se quedó en 0,75. Le saca 0,04 y el intervalo va de 0,01 a 0,07, así que sí es claramente peor.
- XGBoost de profundidad 3 sin peso extra sacó 0,78. Le saca solo 0,01 y el intervalo va de −0,005 a 0,03, así que no es claramente peor. **Este es el elegido.**

Vi tres cosas más. Todos, salvo el suelo, sacan entre 0,97 y 0,98 de ROC-AUC, lo que confirma que aquí esa métrica no distingue nada. Compensar el desequilibrio ayuda mucho a la logística y casi nada a XGBoost. Y la semilla mueve XGBoost hasta dos centésimas, casi lo mismo que separa a unas versiones de otras, así que promediar y preferir lo sencillo era lo prudente.

La elección quedó congelada en la etiqueta de git "tarjetas-v1".

## La prueba final

El paso 6 no carga nada si no existe la etiqueta, si la elección o el código del modelo han cambiado desde entonces o si la prueba ya se abrió. Pasó las comprobaciones, reentrenó el modelo elegido con diseño y ajuste juntos (399 fraudes) y lo pasó por las 56.746 compras de la prueba:

| | Resultado | Intervalo del 95 % |
| --- | --- | --- |
| PR-AUC | 0,79 | 0,70 a 0,87 |
| Fraudes entre las 100 más sospechosas | 59 | 52 a 65 |
| Parte de todos los fraudes que hay en esas 100 | 80 % (59 de 74) | 70 % a 88 % |
| ROC-AUC (referencia) | 0,987 | 0,975 a 0,995 |
| Suelo | 0,0013 | |

Sale lo mismo que en ajuste (0,78), así que el modelo no se viene abajo fuera de los datos con los que se eligió. Las 31 primeras alertas son todas fraude: la primera falsa alarma aparece en el puesto 32. A partir de ahí, cuando ya ha encontrado unos 8 de cada 10 fraudes, la precisión cae en picado, porque los fraudes que quedan se parecen mucho a compras normales.

## Lo que explica SHAP

- En toda la prueba pesan sobre todo "V14", "V4", "V12" y "V10". Un "V14", "V12" o "V10" muy bajo y un "V4" alto empujan hacia fraude, como suele salir en otros trabajos con estos datos. Un importe alto también sube algo la sospecha.
- **El acierto** (puesto 1): casi toda la puntuación viene de un "V14" muy bajo, con "V10", "V12" y "V4" empujando en el mismo sentido.
- **La primera falsa alarma** (puesto 32): tiene el mismo perfil que un fraude ("V14", "V10" y "V4" en la zona de fraude). Que el modelo la marque tiene lógica; para descartarla haría falta información que el conjunto no tiene.
- **El fallo** (puesto 15.538 de 56.746): salvo un "V14" algo bajo, todo apunta a compra normal. Con estas variables no hay forma de verlo.

El límite está claro: como las "V" son anónimas, SHAP dice qué componente pesa pero no qué significa. Solo el importe se entiende directamente. Es lo contrario que en las reglas de blanqueo, que se entienden por cómo están hechas.

Las figuras están en "experimentos/tarjetas/figuras/" y los números en "prueba.json".

## Cómo se ejecuta

```bash
uv run python pasos/05_elegir_modelo_tarjetas.py
git tag tarjetas-v1
uv run python pasos/06_probar_modelo_tarjetas.py
```

Los dos pasos tienen un modo "--ensayo" que baraja las etiquetas y deja todo en "experimentos/tarjetas/ensayo/", que no se sube. Sirve para comprobar que todo funciona sin ver ningún resultado real. El paso 6 ya no se puede volver a ejecutar en serio: la prueba está abierta.
