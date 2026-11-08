# El modelo de tarjetas

## Qué es

Es la parte del proyecto que aprende de ejemplos. A cada compra le da una puntuación de sospecha entre 0 y 1. No decide si es fraude: ordena las compras para que un analista empiece por las más sospechosas. Además, con SHAP, cada puntuación se puede descomponer en lo que ha aportado cada variable, así que se puede explicar por qué una compra ha salido arriba.

Este documento lo escribo antes de entrenar nada en serio. Así queda claro que la forma de elegir y de medir estaba decidida antes de ver ningún resultado.

## Con qué datos

Uso los datos limpios de la ULB, con el reparto por tiempo que expliqué en `datos.md`:

| | Compras | Fraudes |
| --- | --- | --- |
| Diseño | 170.235 | 342 (2 de cada 1.000) |
| Ajuste | 56.745 | 57 (1 de cada 1.000) |
| Prueba final | 56.746 | sin mirar |

El fraude baja a la mitad en ajuste porque el diseño incluye dos madrugadas y el ajuste cae en la tarde del segundo día. Por eso una PR-AUC de un periodo no se compara con la de otro: cada una va con su suelo. Y como en ajuste solo hay 57 fraudes, la lista de candidatos tiene que ser corta, porque elegir entre muchas opciones con tan pocos casos sería elegir ruido.

El modelo ve 29 variables: de `V1` a `V28` y el importe. No ve el `id`, ni el periodo, ni `Time`. `Time` son segundos desde la primera compra, así que en la prueba tendría valores que nunca ha visto, y sacar de ahí la hora del día con solo dos días mezclaría la hora con el día. Quiero que el modelo mire cómo es la compra, no cuándo se hizo.

Hay una pega que no puedo arreglar: la ULB calculó las `V` con PCA usando todas las compras, también las de la prueba. Es una pequeña fuga de origen y la tendré en cuenta al contar los resultados.

## Los candidatos

La lista es cerrada y no la cambio después de ver resultados (una prueba automática comprueba que siguen siendo estos 13):

| Modelo | Qué pruebo |
| --- | --- |
| Suelo | Un modelo que no aprende y puntúa todo igual. Marca lo mínimo que hay que superar. |
| Regresión logística | C = 0,01, 0,1 o 1, compensando o no que haya tan poco fraude. 6 versiones. El importe va en logaritmo y todo se escala. |
| XGBoost | Profundidad 3 o 6, y el peso que se le da al fraude: 1, la raíz de normales entre fraudes (unos 22) o normales entre fraudes (unos 500). 6 versiones. Siempre 500 árboles, ritmo 0,05 y un 80 % de filas y columnas por árbol. |

Para que XGBoost no dependa de la suerte de una semilla, cada versión se entrena cinco veces con semillas distintas y se promedia su puntuación. Así se elige y así es también el modelo final.

Lo que he dejado fuera: SMOTE, porque inventa fraudes y los pesos consiguen lo mismo sin datos inventados; redes neuronales, porque con 29 variables y 342 fraudes no ganan nada y se explican peor; detección de anomalías, porque desperdiciaría las etiquetas que sí tengo; y Random Forest, porque es de la misma familia que XGBoost.

## Cómo elijo (paso 5)

Cada candidato se entrena solo con diseño y puntúa las compras de ajuste. Lo mido con la PR-AUC, que resume cuánta precisión mantiene la lista a medida que va encontrando fraudes. Con tan poco fraude la exactitud no sirve (decir siempre «no es fraude» acierta el 99,9 %) y la ROC-AUC sale casi perfecta en todos los modelos, así que la apunto solo para poder compararme con otros trabajos. También apunto cuántos fraudes hay entre las 100 compras más sospechosas, que es lo que revisaría un analista.

La regla de elección:

1. Gana el candidato con la PR-AUC más alta en ajuste.
2. Pero si uno más sencillo no es claramente peor, gana el sencillo. El orden de sencillez es: logística, XGBoost de profundidad 3 y XGBoost de profundidad 6.
3. «Claramente peor» quiere decir que, comparando los dos sobre los mismos 1.000 remuestreos del ajuste (cada uno con los mismos fraudes y normales que el original), el intervalo del 95 % de la diferencia no llega al cero.

El paso 5 deja en `experimentos/tarjetas/` la tabla con todos los candidatos (`ajuste.csv`), lo elegido y por qué (`eleccion.json`) y la curva de precisión y exhaustividad. Después congelo la elección con la etiqueta de git `tarjetas-v1`.

## Cómo abro la prueba (paso 6)

El paso 6 no carga nada si no se cumplen tres cosas: que exista la etiqueta `tarjetas-v1` y `eleccion.json` sea idéntico al de esa etiqueta, que el código del modelo (`src/`, el paso 5, `pyproject.toml` y `uv.lock`) no haya cambiado desde entonces, ni subido ni sin subir, y que la prueba no se haya abierto ya. Al abrirla escribe `prueba.json`, y si ese fichero existe no la vuelve a abrir.

Si todo está en orden, reentrena el candidato elegido con diseño y ajuste juntos (17 % más de fraudes), sin tocar nada más, lo pasa por la prueba y mide:

- la PR-AUC, con su intervalo del 95 % (1.000 remuestreos);
- de las 100 compras más sospechosas, cuántas son fraude y qué parte de todos los fraudes encuentran, también con intervalo;
- la ROC-AUC, como referencia;
- el suelo, para saber de dónde se parte.

Solo se mide el modelo elegido. Con unos 70 fraudes en la prueba los intervalos saldrán anchos, y lo diré tal cual.

## Cómo lo explico

Con SHAP. En XGBoost uso TreeExplainer, que en árboles es exacto, y promedio las cinco semillas; si gana la logística, uso su versión lineal. Las contribuciones suman exactamente la puntuación del modelo (una prueba lo comprueba). Saco:

- qué variables pesan más en toda la prueba y hacia dónde empujan;
- tres compras explicadas una a una: el fraude con la puntuación más alta, la compra normal más sospechosa y el fraude que menos sospecha levantó.

El límite está claro: como las `V` son anónimas, SHAP dice qué componente pesa, pero no qué significa. Solo el importe se entiende directamente. Es justo lo contrario que en las reglas de blanqueo, que se entienden por cómo están hechas.

## Cómo se ejecuta

```bash
uv run python pasos/05_elegir_modelo_tarjetas.py
git tag tarjetas-v1        # después de subir lo que deja el paso 5
uv run python pasos/06_probar_modelo_tarjetas.py
```

Los dos pasos tienen un modo `--ensayo` que baraja las etiquetas y deja todo en `experimentos/tarjetas/ensayo/`, que no se sube. Sirve para comprobar que todo funciona sin ver ningún resultado real. El ensayo del paso 6 no abre la prueba: entrena con diseño y mide en ajuste.

Los resultados los añadiré aquí cuando ejecute los pasos 5 y 6.
