# FraudGuard

Trabajo Fin de Grado de Ingeniería Informática (Universidad Europea, curso 2026-27).

FraudGuard detecta fraude con tarjeta y blanqueo de capitales, y explica cada alerta para que una analista pueda revisarla.

## Estado

En desarrollo. Los datos están preparados y el modelo de fraude con tarjeta está hecho y probado (PR-AUC de 0,79 en la prueba final). De las reglas de blanqueo se quedaron 8 de 14 en ajuste. El 16 de noviembre de 2026 se congeló todo con la etiqueta "freeze-v1" y se abrió la prueba final de HI-Small. Faltan las réplicas en LI-Small y HI-Medium.

## Documentación

- "documentacion/datos.md": qué datos uso y qué les he hecho.
- "documentacion/calidad_datos.md": las cifras de calidad, generadas por el paso 3.
- "documentacion/modelo_tarjetas.md": cómo elegí y probé el modelo de tarjetas, y qué salió.
- "documentacion/plan_evaluacion.md": cómo voy a medir las reglas de blanqueo, decidido antes de hacerlas.
- "documentacion/decisiones_replicas.md": lo que decidí antes de abrir las réplicas para los casos que el plan no prevé, y lo que espero que salga.

## Instalación

Con [uv](https://docs.astral.sh/uv/), desde la carpeta del proyecto:

```bash
uv sync
source .venv/bin/activate
```

## Datos

No están en el repositorio. Se descargan de Kaggle y se guardan en "datos/originales/":

- "ulb/creditcard.csv": Credit Card Fraud Detection (ULB).
- "ibm_aml/": HI-Small, LI-Small y HI-Medium de IBM Transactions for Anti Money Laundering (versión 8).

## Cómo se reproduce

Con los datos ya en "datos/originales/", los pasos van en orden:

```bash
uv run python pasos/01_registrar_datos.py
uv run python pasos/02_pasar_a_parquet.py --todos
uv run python pasos/03_informe_calidad.py
uv run python pasos/04_limpiar_y_repartir.py
uv run pytest
uv run lint-imports
```

Si el registro de los datos ya existe, el paso 1 no lo reescribe: comprueba que los ficheros son los mismos y avisa si alguno ha cambiado.

Los pasos 5 y 6 eligen y prueban el modelo de tarjetas. El 6 ya se ejecutó y no se puede repetir: la prueba final solo se abre una vez.

El paso 7 comprueba con los días de diseño que la comparación con el azar funciona. El paso 8 mide cada regla: en diseño se puede repetir y en ajuste, una sola vez por versión. El paso 9 elige en ajuste la configuración de cada opción de H3. El paso 10 comprueba, sin etiquetas, que las reglas aguantan el tamaño de HI-Medium. El paso 11 abre la prueba final de blanqueo de HI-Small, una sola vez y después de congelar (ya se ejecutó y no se puede repetir); con --ensayo hace todo el recorrido en ajuste, con las etiquetas barajadas. El paso 12 pasa después las réplicas, primero LI-Small y luego HI-Medium, y también tiene su ensayo.

## Carpetas

- "src/fraudguard/": el código.
- "pasos/": los scripts, en orden.
- "pruebas/": las pruebas.
- "registro/": las huellas de los datos, el reparto, los tipos de cambio, quién ha pedido las etiquetas y para qué, y el estado de cada regla.
- "cuadernos/": la exploración.
- "experimentos/": los resultados del modelo de tarjetas, de la comparación con el azar, de las reglas y del modelo de blanqueo.
- "documentacion/": la documentación y la memoria.
