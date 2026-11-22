# FraudGuard

Trabajo Fin de Grado de Ingeniería Informática (Universidad Europea, curso 2026-27).

FraudGuard busca fraude con tarjeta y blanqueo de capitales, y explica cada alerta para que una analista pueda revisarla y decidir qué hacer con ella.

## En qué punto está

Ahora mismo estoy examinando la segunda ronda de reglas de blanqueo, que ya está congelada. Lo siguiente es la pantalla de la analista, que irá en su propia carpeta para poder seguir con ella después de congelar.

- Fraude con tarjeta: terminado. El modelo, un XGBoost, llega a una PR-AUC de 0,79 en la prueba final, cuando al azar sería 0,0013.
- Blanqueo, primera ronda: probé 14 reglas y me quedé con 8 en el ajuste. El 16 de noviembre de 2026 las congelé con la etiqueta "freeze-v1" y abrí la prueba final de HI-Small, y el 18 pasé las réplicas de LI-Small y HI-Medium. Las 8 encuentran más blanqueo que el azar en los tres conjuntos: las mejores, R03 y R08, entre 36 y 120 veces más, y las más flojas, R10 y R13, entre 1,6 y 5 veces más. De las hipótesis, que están en "documentacion/plan_evaluacion.md", se cumplen H1, H3, H4, H5 y H6. H2 no se cumple en general: el contexto ayuda en el abanico de salida, pero no en el de entrada.
- Blanqueo, segunda ronda: congelada el 22 de noviembre de 2026 con la etiqueta "freeze-v2" y examinándose ahora. La cuento más abajo.

## Cómo evito hacerme trampas

Con reglas de blanqueo es muy fácil engañarse: si miras el resultado y retocas la regla, al final sale bien aunque no sirva. Por eso trabajo siempre igual.

- Antes de mirar nada, dejo escrito qué voy a probar, cómo lo voy a medir y qué cuenta como éxito. Si luego cambio algo, lo apunto en el mismo plan con su fecha y su motivo.
- Qué transferencias son blanqueo solo se puede pedir desde los pasos, por una sola puerta ("fraudguard.etiquetas"), y cada petición queda apuntada en "registro/accesos_etiquetas.csv". El código de las reglas no puede verlo, y eso lo vigila import-linter.
- Cada regla se diseña con unos días, se ajusta con otros y se examina con datos que no ha visto. El examen se hace una sola vez y después de congelar el código con una etiqueta de git; hasta entonces, los periodos de examen están sellados.
- Para saber si una regla sirve, comparo lo que marca con transferencias parecidas: del mismo día, del mismo tipo y de cuentas igual de activas. El lift dice cuántas veces más blanqueo encuentra que esas parecidas, y la p, si la diferencia puede ser casualidad.

## La segunda ronda

La primera ronda salió bien, pero dejó huecos:

- R10 y R13 daban demasiado trabajo. En HI-Medium, cada alerta de R10 traía unas 1.500 transferencias que revisar, y R13 marcaba entre el 5 y el 11 % de todo el tráfico.
- El abanico de entrada, muchas cuentas que envían dinero a una sola, no salía.
- Había formas de blanqueo que casi no tocaba ninguna regla, como el bipartito o la pila, y R02 y R09 marcaban tan poco que no pasaban el filtro, aunque R09 acertó 17 de 17 en el diseño.
- Casi el 40 % del blanqueo de la prueba de HI-Small no sigue ninguna de las formas conocidas.

Para ir a por esos huecos preparé nueve reglas nuevas o versiones nuevas: R14, R16, R17 y R18, y R02 v2, R06 v2, R09 v2, R10 v3 y R13 v2. Las 8 antiguas se vuelven a examinar tal cual. Todo esto lo decidí antes de pedir ninguna etiqueta de esta ronda, en "documentacion/plan_evaluacion_v2.md", donde también está qué cuenta como éxito (las hipótesis H7 a H11).

Las diseñé con los días 5 y 6 de HI-Small y las ajusté con los días 7 y 8. Se quedaron las 8 que tenían diseño; R18 no se diseña y va directa a los Large. En el ajuste, las que mejor salen son las que buscaban quitar trabajo: R13 v2 acierta 47 de sus 58 marcas y R10 v3, 27 de 66. R02 v2 y R09 v2 aciertan todo lo que marcan, aunque marcan muy poco (21 y 13 transferencias). R06 v2, R16 y R17 pasan por poco, entre 1,7 y 2,5 veces más que el azar, y R14 solo acierta 5 de 322. Pero esto es HI-Small, donde las diseñé. Lo que cuenta es el examen.

Antes de congelar comprobé tres cosas:

- La escala. Una semana de HI-Large tarda alrededor de una hora en mi Mac. El plan mandaba los Large a GitHub Codespaces si pasaban de la hora, pero allí tendría los mismos 8 núcleos y lo gratis no da para los dos exámenes, así que los hago en el Mac, de noche. El cambio está explicado y fechado en el plan.
- El troceo. Los Large son demasiado grandes para pasarlos de una vez, así que se examinan por semanas. En la réplica de HI-Medium, 17 de las 20 reglas salen idénticas por semanas. En las otras tres (R14 y las dos variantes de R18 por importe) las marcas son las mismas y solo cambia un dólar en la frase de alguna alerta, por cómo redondea el ordenador las sumas con céntimos, y eso pasa igual sin trocear (paso 15).
- El ensayo. Hice el examen entero con los días de ajuste de HI-Small y las etiquetas barajadas. Salió al nivel del azar, 732 aciertos con 763 esperados, y no pasó ninguna regla, que es justo lo que tenía que pasar. Como en la primera ronda, el ensayo no se sube porque no es un resultado; se puede repetir con --ensayo.

Ahora examino, una sola vez y por este orden, LI-Medium, HI-Large y LI-Large, y subo cada resultado antes de abrir el siguiente. Son unos 22, 128 y 126 millones de transferencias de las que todavía no he visto ninguna etiqueta.

## Resultados

| Qué | Dónde |
| --- | --- |
| El modelo de tarjetas en la prueba final | "experimentos/tarjetas/prueba.json" |
| La prueba final de blanqueo en HI-Small (reglas, H2, H3 y H6) | "experimentos/prueba/hi_small.json" |
| La réplica en LI-Small | "experimentos/prueba/li_small.json" |
| La réplica en HI-Medium, que cierra H1, H4 y H5 | "experimentos/prueba/hi_medium.json" |
| El diagnóstico de R10 y R13 en HI-Medium, sin etiquetas | "experimentos/diagnostico/hi_medium.json" |
| El diseño y el ajuste de la segunda ronda en HI-Small | "experimentos/reglas/segunda/diseño.csv" y "ajuste.csv" |
| La escala en HI-Large y el troceo en HI-Medium, sin etiquetas | "experimentos/segunda/escala_hi_large.json", "troceo_hi_medium.json" y "troceo_diagnostico.txt" |
| Los exámenes de la segunda ronda, según los vaya subiendo | "experimentos/segunda/li_medium.json", "hi_large.json" y "li_large.json" |
| Quién ha pedido las etiquetas, cuándo y para qué | "registro/accesos_etiquetas.csv" |

Junto a cada prueba de blanqueo y a cada examen hay un CSV con el detalle regla a regla.

## Documentación

- "documentacion/datos.md": qué datos uso y qué les he hecho.
- "documentacion/calidad_datos.md": las cifras de calidad de los datos, que genera el paso 3.
- "documentacion/modelo_tarjetas.md": cómo elegí y probé el modelo de tarjetas, y qué salió.
- "documentacion/plan_evaluacion.md": el plan de la primera ronda de blanqueo, escrito antes de hacer las reglas.
- "documentacion/decisiones_replicas.md": lo que decidí antes de abrir las réplicas, para los casos que el plan no preveía.
- "documentacion/plan_evaluacion_v2.md": el plan de la segunda ronda, con los cambios posteriores fechados y explicados.

## Instalación

Uso [uv](https://docs.astral.sh/uv/). Desde la carpeta del proyecto:

```bash
uv sync
source .venv/bin/activate
```

## Datos

No están en el repositorio porque pesan demasiado. Se descargan de Kaggle y van en "datos/originales/":

- "ulb/creditcard.csv": Credit Card Fraud Detection, de la ULB.
- "ibm_aml/": los seis conjuntos de IBM Transactions for Anti Money Laundering, versión 8: HI-Small, LI-Small, HI-Medium, LI-Medium, HI-Large y LI-Large. Los HI tienen más blanqueo que los LI.

Cada Large ocupa unos 17 GB. Para examinarlos conviene tener más de 100 GB libres, porque DuckDB escribe en disco lo que no le cabe en memoria. En "registro/datos.csv" está la huella SHA-256 de cada fichero, así que se puede comprobar que una descarga nueva es exactamente la misma.

## Cómo se reproduce

Con los datos en su sitio, se prepara todo así:

```bash
uv run python pasos/01_registrar_datos.py
uv run python pasos/02_pasar_a_parquet.py --todos
uv run python pasos/03_informe_calidad.py
uv run python pasos/04_limpiar_y_repartir.py
uv run pytest
uv run lint-imports
```

El paso 1 no reescribe el registro de los datos si ya existe: comprueba que los ficheros son los mismos y avisa si alguno ha cambiado.

Después, los pasos van en orden. Los que abren una prueba final o un examen solo se ejecutan una vez, y los que ya ejecuté no se pueden repetir.

- 5 y 6: eligen y prueban el modelo de tarjetas. El 6 ya está ejecutado.
- 7: comprueba con los días de diseño que la comparación con el azar funciona.
- 8: mide cada regla. En diseño se puede repetir y en ajuste, una sola vez por versión. Con --nueva mide las de la segunda ronda.
- 9: elige en el ajuste la configuración de cada opción de H3.
- 10: comprueba, sin etiquetas, que las reglas aguantan el tamaño de HI-Medium.
- 11: la prueba final de blanqueo en HI-Small, ya ejecutada. Con --ensayo hace todo el recorrido en ajuste con las etiquetas barajadas.
- 12: las réplicas en LI-Small y HI-Medium, ya ejecutadas. También tiene su ensayo.
- 13: el diagnóstico sin etiquetas de R10 y R13 que me llevó a revisar el plan de la segunda ronda.
- 14: el examen de la segunda ronda. Con --troceo comprueba en HI-Medium que examinar por semanas da lo mismo que de una vez, con --escala mide una semana de HI-Large, con --ensayo hace el examen entero con las etiquetas barajadas y con --conjunto examina LI-Medium, HI-Large y LI-Large, en ese orden, una vez cada uno y solo con "freeze-v2" puesta.
- 15: explica, sin etiquetas, por qué tres reglas no salieron idénticas en el troceo.

## Carpetas

- "src/fraudguard/": el código.
- "pasos/": los scripts, numerados en el orden en que se ejecutan.
- "pruebas/": las pruebas.
- "registro/": las huellas de los datos, el reparto en periodos, los tipos de cambio, el estado de cada regla y quién ha pedido las etiquetas y para qué.
- "cuadernos/": la exploración.
- "experimentos/": los resultados. La prueba final y las réplicas están en "experimentos/prueba/" y la segunda ronda, en "experimentos/segunda/".
- "documentacion/": la documentación. La memoria irá en "documentacion/memoria/".
