# Calidad de los datos

Generado por `pasos/03_informe_calidad.py` el 08/11/2026. No se edita a mano: si cambian los datos, se vuelve a generar.

## ULB: compras con tarjeta

| Qué | Valor |
| --- | --- |
| Operaciones | 284.807 |
| Tiempo cubierto | 48,0 horas (Time va de 0 a 172.792 segundos) |
| Importe máximo | 25.691,16 |
| Compras de importe 0 | 1.825 |
| Filas repetidas exactas | 1.081 |
| Valores vacíos | ninguno (comprobado en las pruebas) |

Las filas repetidas se quitan antes de repartir los datos (paso 4), para que una copia no caiga en entrenamiento y otra en prueba.

## HI-Small: transferencias de IBM AMLworld

| Qué | Valor |
| --- | --- |
| Transferencias | 5.078.345 |
| Desde | 01/09/2022 00:00 |
| Hasta | 18/09/2022 16:18 |
| Importe pagado mínimo y máximo | 0,000001 y 1.046.302.363.293 |
| Filas repetidas exactas | 9 |
| De una cuenta a sí misma | 591.212, de ellas 481.056 marcadas como Reinvestment |
| Con cambio de moneda | 72.170 |
| Cuentas en el fichero de cuentas | 518.581 |
| Números de cuenta repetidos en bancos distintos | 8 |
| Valores vacíos | ninguno (comprobado en las pruebas) |

Una cuenta se identifica por la pareja banco y número: hay números que se repiten en bancos distintos.

### Transferencias por día

| Día | Transferencias |
| --- | --- |
| 01/09/2022 | 1.114.921 |
| 02/09/2022 | 754.449 |
| 03/09/2022 | 207.382 |
| 04/09/2022 | 207.430 |
| 05/09/2022 | 482.650 |
| 06/09/2022 | 482.089 |
| 07/09/2022 | 482.751 |
| 08/09/2022 | 482.773 |
| 09/09/2022 | 654.467 |
| 10/09/2022 | 208.325 |
| 11/09/2022 | 396 |
| 12/09/2022 | 281 |
| 13/09/2022 | 184 |
| 14/09/2022 | 121 |
| 15/09/2022 | 46 |
| 16/09/2022 | 46 |
| 17/09/2022 | 23 |
| 18/09/2022 | 11 |

### Formato de pago

| Formato | Transferencias | % |
| --- | --- | --- |
| Cheque | 1.864.331 | 36,7 |
| Credit Card | 1.323.324 | 26,1 |
| ACH | 600.797 | 11,8 |
| Cash | 490.891 | 9,7 |
| Reinvestment | 481.056 | 9,5 |
| Wire | 171.855 | 3,4 |
| Bitcoin | 146.091 | 2,9 |

### Moneda en la que se paga

| Moneda | Transferencias |
| --- | --- |
| US Dollar | 1.895.172 |
| Euro | 1.168.297 |
| Swiss Franc | 234.860 |
| Yuan | 213.752 |
| Shekel | 192.184 |
| Rupee | 190.202 |
| UK Pound | 180.738 |
| Yen | 155.209 |
| Ruble | 155.178 |
| Bitcoin | 146.066 |
| Canadian Dollar | 140.042 |
| Australian Dollar | 136.769 |
| Mexican Peso | 110.159 |
| Saudi Riyal | 89.014 |
| Brazil Real | 70.703 |
