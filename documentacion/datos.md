# Los datos del proyecto

## Con qué datos trabajo

En FraudGuard hay dos problemas distintos y cada uno tiene sus propios datos.

El primero es el fraude con tarjeta. Aquí sí hay casos resueltos: cuando un cliente reclama un cargo que no reconoce, esa compra queda marcada como fraude. Con esos ejemplos se puede entrenar un modelo, y para eso uso el conjunto de la ULB.

El segundo es el blanqueo en transferencias, y aquí la cosa cambia. No hay datos reales públicos, porque lo que los bancos comunican al SEPBLAC es confidencial y además son sospechas, no casos probados. Por eso trabajo con datos simulados, los de IBM AMLworld, y en vez de un modelo uso reglas que buscan formas típicas de mover dinero sucio. Las etiquetas del simulador las dejo para el final, solo para medir si las reglas aciertan.

## Las tarjetas

El conjunto de la ULB (Universidad Libre de Bruselas) recoge compras con tarjeta de clientes europeos durante dos días de septiembre de 2013. Lo descargué de [Kaggle](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud) (versión 3) y tiene licencia abierta. Son 284.807 compras y solo 492 son fraude, menos del 0,2 %.

Tiene pocas columnas. "Time" son los segundos desde la primera compra del fichero, no la hora del día. De "V1" a "V28" está lo que el banco sabía de cada compra, pero transformado con PCA para anonimizarlo, así que no se sabe qué es cada una. "Amount" es el importe y "Class" dice si es fraude (1) o no (0). En mis ficheros la he llamado "es_fraude".

Al revisarlo encontré 1.081 compras repetidas, 1.825 compras de 0 euros y ningún valor vacío. Lo que no tiene es un identificador de tarjeta o de cliente, así que no se puede seguir el historial de nadie. Y hay una pega de origen: la ULB calculó el PCA con todas las compras, también las que yo dejo para la prueba final. Es una pequeña fuga que no se puede arreglar y que cuento en "modelo_tarjetas.md".

## Las transferencias

Los datos de IBM AMLworld ([Altman y otros, 2023](https://arxiv.org/abs/2306.16424)) son transferencias inventadas por un simulador entre bancos, personas y empresas. El propio simulador mete el blanqueo, así que sabe exactamente qué transferencias lo son. Están en [Kaggle](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml) (versión 8) con licencia abierta.

Hay varios conjuntos. Los HI tienen más blanqueo y los LI menos. Yo uso tres:

| Conjunto | Transferencias | Para qué lo uso |
| --- | --- | --- |
| HI-Small | 5.078.345 | Diseñar las reglas |
| LI-Small | 6.924.049 | Repetir la prueba con menos blanqueo |
| HI-Medium | 31.898.238 | Repetir la prueba a más escala |

LI-Small y HI-Medium no se usan para diseñar nada. Los he preparado igual que HI-Small, sin abrir la columna de blanqueo ni los patrones, y quedan sellados hasta congelar las reglas, para no diseñarlas pensando en ellos sin darme cuenta. LI-Small dura 10 días, como HI-Small, y HI-Medium 16, los dos con su cola.

Cada conjunto trae tres ficheros: las transferencias, las cuentas con la entidad a la que pertenecen y unos patrones con intentos de blanqueo conocidos. A las columnas les he puesto nombres en castellano, como "fecha_hora", "banco_origen", "importe_pagado", "moneda_pago", "formato_pago" o "es_blanqueo".

En HI-Small hay 5.177 transferencias de blanqueo, más o menos un 0,1 %. Hay 15 monedas, bitcoin incluido, y siete formas de pago. Una cuenta se identifica por el banco y el número juntos, porque hay 8 números que se repiten en bancos distintos. Además, el banco lleva ceros delante en las transferencias y en el fichero de cuentas no, así que hay que tenerlo en cuenta al cruzarlos.

La simulación va del 1 al 10 de septiembre de 2022. Del 11 al 18 solo quedan 1.108 transferencias sueltas, que son la cola del simulador. Los patrones recogen 370 intentos de 8 tipos con 3.209 transferencias, o sea que casi cuatro de cada diez transferencias de blanqueo no siguen ningún patrón conocido.

Lo que más me llamó la atención es lo de ACH: más del 80 % del blanqueo va por ACH, cuando en el total solo es un 12 %. Es una manía del simulador y no algo que pase en la realidad. Por eso ninguna regla usa la forma de pago, y los resultados los miraré también solo dentro de ACH.

Revisándolo me encontré con otro detalle, este bastante más escondido. Como la hora solo llega al minuto, en cada minuto hay cientos de transferencias empatadas, y el orden en el que vienen en el fichero no es casual: el simulador escribe el blanqueo al principio de cada minuto. En los seis primeros días, la primera transferencia de cada minuto es blanqueo unas 38 veces de cada 1.000 y la segunda unas 77, cuando a partir de la sexta no llega a 1. Si una regla se fiara de ese orden estaría viendo la etiqueta sin saberlo, así que el "id" ya no lo sigue (lo explico más abajo). En las tarjetas esto no pasa: el fichero va en orden de tiempo y el fraude sale igual en cualquier posición.

## Privacidad

Ninguno de los dos conjuntos tiene datos personales. Las compras de la ULB ya vienen anonimizadas y las transferencias de IBM son inventadas, bancos incluidos.

## Qué he hecho con ellos

Todo está en scripts numerados dentro de "pasos/" y se puede repetir desde cero.

1. Primero registro cada fichero original en "registro/datos.csv" con su tamaño, sus filas y su huella SHA-256. Así cualquiera puede comprobar que tiene exactamente los mismos datos. Si el registro ya existe, el paso 1 no lo reescribe: vuelve a calcular las huellas y avisa si algún fichero ha cambiado, falta o sobra.
2. Después los paso a Parquet y separo las etiquetas. Cada operación lleva un "id" que va por orden de tiempo y, cuando hay empate, por una huella del contenido de la fila, nunca por el orden del fichero. Comprobé que así el blanqueo sale repartido igual en cualquier posición del minuto. Los datos van a "datos/preparados/" y la etiqueta, sola, a "datos/etiquetas/", para que nada la use por descuido. Los patrones de IBM también van con las etiquetas, porque dicen qué es blanqueo.
3. Luego compruebo la calidad con pruebas automáticas ("pruebas/test_calidad.py") y saco un informe con las cifras en "documentacion/calidad_datos.md".
4. Por último limpio y reparto por tiempo. En la ULB quito las compras repetidas mirando solo los datos, sin la etiqueta, y quedan 283.726. Hay una pareja idéntica con etiquetas distintas: me quedo con la primera sin mirar cuál es. En IBM no quito nada: las 9 transferencias repetidas son microtransferencias en bitcoin que no cambian nada, y los días de cola los marco para no usarlos. También paso todos los importes a dólares con un tipo de cambio que saco de los propios datos, con la mediana y solo de los seis primeros días de cada conjunto. En los tres conjuntos sale prácticamente el mismo (la mayor diferencia, en el bitcoin, no llega al 0,003 %), señal de que el simulador usa cambios fijos. Queda apuntado en "registro/tipos_de_cambio.csv".

El reparto queda así, siempre por orden de tiempo:

| | Calentamiento | Diseño | Ajuste | Prueba final |
| --- | --- | --- | --- | --- |
| ULB | | 170.235 (60 %) | 56.745 (20 %) | 56.746 (20 %) |
| HI-Small | 2.284.182 (días 1 a 4) | 964.739 (días 5 y 6) | 965.524 (días 7 y 8) | 862.792 (días 9 y 10) |

El calentamiento solo sirve de historia para las reglas, porque al principio de la simulación todas las relaciones entre cuentas son nuevas. Con el diseño creo las reglas y entreno el modelo, con el ajuste elijo entre opciones y la prueba final está sellada hasta que lo congele todo. La cola de HI-Small (1.108 transferencias sueltas a partir del día 11) no se usa.

Las réplicas se reparten igual, pero sin diseño ni ajuste, porque solo sirven para repetir la prueba con las reglas ya congeladas:

| | Calentamiento | Réplica (sellada) | Cola |
| --- | --- | --- | --- |
| LI-Small | 3.118.367 (días 1 a 4) | 3.805.459 (días 5 a 10) | 223 |
| HI-Medium | 9.146.808 (días 1 a 4) | 22.744.443 (días 5 a 16) | 6.987 |

La función "cargar" no entrega ni la prueba final ni las réplicas si no se le pide expresamente. Los cortes están en "registro/particiones.csv".

## Las etiquetas, bajo llave

Lo que más puede estropear el trabajo es que una regla acierte porque, de alguna manera, ha visto la etiqueta. Para que no pase, las etiquetas solo se pueden pedir a través de "src/fraudguard/etiquetas/", y ningún otro módulo del código puede usarlo, ni directamente ni a través de otro: solo los pasos, y diciendo para qué. Esto lo vigila import-linter ("uv run lint-imports") y lo repiten las pruebas de "pruebas/test_candado.py", que además comprueban que ningún otro fichero nombra la carpeta de etiquetas, que los datos preparados no llevan ninguna columna de etiqueta y que el "id" no arrastra el orden del fichero.

Cada vez que se piden etiquetas hay que decir para qué, y queda apuntado en "registro/accesos_etiquetas.csv". La prueba final sigue sellada igual que en los datos. Y cada regla tiene sus propias pruebas en "pruebas/test_reglas.py": tiene que dar exactamente las mismas alertas aunque se cambien los "id", se desordene el fichero o falte la carpeta de etiquetas.

## Herramientas

Trabajo con Python 3.12 y uv, que me deja el entorno ("entornoFDTFG") con las versiones exactas de cada librería. Para leer y preparar los datos uso DuckDB, que va por trozos sin cargarlo todo en memoria, y lo guardo en Parquet. Para las tablas uso pandas, para las pruebas pytest, import-linter para vigilar que las reglas no vean las etiquetas, y Git con GitHub para las versiones. Para el modelo de tarjetas uso scikit-learn, XGBoost y SHAP, matplotlib para las gráficas y scipy para comparar las reglas con el azar.

## Dónde está cada cosa

En GitHub está el código ("src/fraudguard/"), los scripts ("pasos/"), las pruebas ("pruebas/"), el registro ("registro/"), los resultados ("experimentos/") y la documentación ("documentacion/"). La carpeta "datos/" no se sube porque pesa varios gigas, pero se puede regenerar entera: basta con descargar los ficheros de Kaggle en "datos/originales/" y ejecutar los pasos del 1 al 4.
