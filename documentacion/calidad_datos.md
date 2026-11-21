# Calidad de los datos

Generado por "pasos/03_informe_calidad.py" el 21/11/2026. No se edita a mano: si cambian los datos, se vuelve a generar.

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

## LI-Small: transferencias de IBM AMLworld

| Qué | Valor |
| --- | --- |
| Transferencias | 6.924.049 |
| Desde | 01/09/2022 00:00 |
| Hasta | 17/09/2022 15:28 |
| Importe pagado mínimo y máximo | 0,000001 y 3.644.853.662.747 |
| Filas repetidas exactas | 8 |
| De una cuenta a sí misma | 804.477, de ellas 650.458 marcadas como Reinvestment |
| Con cambio de moneda | 98.876 |
| Cuentas en el fichero de cuentas | 712.688 |
| Números de cuenta repetidos en bancos distintos | 4 |
| Valores vacíos | ninguno (comprobado en las pruebas) |

Una cuenta se identifica por la pareja banco y número: hay números que se repiten en bancos distintos.

### Transferencias por día

| Día | Transferencias |
| --- | --- |
| 01/09/2022 | 1.524.807 |
| 02/09/2022 | 1.027.758 |
| 03/09/2022 | 283.326 |
| 04/09/2022 | 282.476 |
| 05/09/2022 | 657.397 |
| 06/09/2022 | 657.170 |
| 07/09/2022 | 658.504 |
| 08/09/2022 | 657.938 |
| 09/09/2022 | 891.573 |
| 10/09/2022 | 282.877 |
| 11/09/2022 | 77 |
| 12/09/2022 | 48 |
| 13/09/2022 | 48 |
| 14/09/2022 | 31 |
| 15/09/2022 | 9 |
| 16/09/2022 | 7 |
| 17/09/2022 | 3 |

### Formato de pago

| Formato | Transferencias | % |
| --- | --- | --- |
| Cheque | 2.503.158 | 36,2 |
| Credit Card | 1.780.389 | 25,7 |
| ACH | 796.581 | 11,5 |
| Cash | 655.688 | 9,5 |
| Reinvestment | 650.458 | 9,4 |
| Bitcoin | 309.208 | 4,5 |
| Wire | 228.567 | 3,3 |

### Moneda en la que se paga

| Moneda | Transferencias |
| --- | --- |
| US Dollar | 2.553.887 |
| Euro | 1.595.859 |
| Yuan | 483.603 |
| Rupee | 340.641 |
| Bitcoin | 309.240 |
| Saudi Riyal | 257.948 |
| Australian Dollar | 211.155 |
| Yen | 210.125 |
| Brazil Real | 199.840 |
| Canadian Dollar | 176.069 |
| Shekel | 174.530 |
| Swiss Franc | 138.251 |
| UK Pound | 99.668 |
| Ruble | 88.492 |
| Mexican Peso | 84.741 |

## HI-Medium: transferencias de IBM AMLworld

| Qué | Valor |
| --- | --- |
| Transferencias | 31.898.238 |
| Desde | 01/09/2022 00:00 |
| Hasta | 28/09/2022 15:58 |
| Importe pagado mínimo y máximo | 0,000001 y 8.158.609.321.728 |
| Filas repetidas exactas | 20 |
| De una cuenta a sí misma | 2.561.860, de ellas 1.945.611 marcadas como Reinvestment |
| Con cambio de moneda | 485.144 |
| Cuentas en el fichero de cuentas | 2.087.786 |
| Números de cuenta repetidos en bancos distintos | 24 |
| Valores vacíos | ninguno (comprobado en las pruebas) |

Una cuenta se identifica por la pareja banco y número: hay números que se repiten en bancos distintos.

### Transferencias por día

| Día | Transferencias |
| --- | --- |
| 01/09/2022 | 4.465.985 |
| 02/09/2022 | 3.021.258 |
| 03/09/2022 | 828.958 |
| 04/09/2022 | 830.607 |
| 05/09/2022 | 1.928.599 |
| 06/09/2022 | 1.929.090 |
| 07/09/2022 | 1.931.015 |
| 08/09/2022 | 1.930.610 |
| 09/09/2022 | 2.621.004 |
| 10/09/2022 | 831.874 |
| 11/09/2022 | 830.143 |
| 12/09/2022 | 1.930.240 |
| 13/09/2022 | 1.928.626 |
| 14/09/2022 | 1.930.957 |
| 15/09/2022 | 1.930.419 |
| 16/09/2022 | 3.021.866 |
| 17/09/2022 | 2.020 |
| 18/09/2022 | 1.591 |
| 19/09/2022 | 1.195 |
| 20/09/2022 | 855 |
| 21/09/2022 | 586 |
| 22/09/2022 | 309 |
| 23/09/2022 | 134 |
| 24/09/2022 | 104 |
| 25/09/2022 | 102 |
| 26/09/2022 | 59 |
| 27/09/2022 | 25 |
| 28/09/2022 | 7 |

### Formato de pago

| Formato | Transferencias | % |
| --- | --- | --- |
| Cheque | 12.280.058 | 38,5 |
| Credit Card | 8.777.816 | 27,5 |
| ACH | 3.868.410 | 12,1 |
| Cash | 3.217.531 | 10,1 |
| Reinvestment | 1.945.611 | 6,1 |
| Wire | 1.119.774 | 3,5 |
| Bitcoin | 689.038 | 2,2 |

### Moneda en la que se paga

| Moneda | Transferencias |
| --- | --- |
| US Dollar | 11.688.249 |
| Euro | 7.315.958 |
| Yuan | 2.330.638 |
| Shekel | 1.408.707 |
| Canadian Dollar | 1.078.358 |
| UK Pound | 1.018.575 |
| Ruble | 975.525 |
| Australian Dollar | 918.569 |
| Yen | 856.132 |
| Swiss Franc | 844.623 |
| Mexican Peso | 841.257 |
| Rupee | 738.718 |
| Bitcoin | 688.914 |
| Brazil Real | 629.510 |
| Saudi Riyal | 564.505 |

## LI-Medium: transferencias de IBM AMLworld

| Qué | Valor |
| --- | --- |
| Transferencias | 31.251.483 |
| Desde | 01/09/2022 00:00 |
| Hasta | 27/09/2022 14:58 |
| Importe pagado mínimo y máximo | 0,000001 y 2.020.628.026.922 |
| Filas repetidas exactas | 14 |
| De una cuenta a sí misma | 2.499.351, de ellas 1.905.360 marcadas como Reinvestment |
| Con cambio de moneda | 467.879 |
| Cuentas en el fichero de cuentas | 2.040.823 |
| Números de cuenta repetidos en bancos distintos | 34 |
| Valores vacíos | ninguno (comprobado en las pruebas) |

Una cuenta se identifica por la pareja banco y número: hay números que se repiten en bancos distintos.

### Transferencias por día

| Día | Transferencias |
| --- | --- |
| 01/09/2022 | 4.376.934 |
| 02/09/2022 | 2.960.694 |
| 03/09/2022 | 814.486 |
| 04/09/2022 | 813.978 |
| 05/09/2022 | 1.893.375 |
| 06/09/2022 | 1.891.023 |
| 07/09/2022 | 1.890.776 |
| 08/09/2022 | 1.890.504 |
| 09/09/2022 | 2.568.602 |
| 10/09/2022 | 814.076 |
| 11/09/2022 | 813.639 |
| 12/09/2022 | 1.892.586 |
| 13/09/2022 | 1.890.575 |
| 14/09/2022 | 1.891.265 |
| 15/09/2022 | 1.891.498 |
| 16/09/2022 | 2.956.102 |
| 17/09/2022 | 380 |
| 18/09/2022 | 353 |
| 19/09/2022 | 244 |
| 20/09/2022 | 211 |
| 21/09/2022 | 73 |
| 22/09/2022 | 65 |
| 23/09/2022 | 16 |
| 24/09/2022 | 11 |
| 25/09/2022 | 12 |
| 26/09/2022 | 1 |
| 27/09/2022 | 4 |

### Formato de pago

| Formato | Transferencias | % |
| --- | --- | --- |
| Cheque | 12.066.205 | 38,6 |
| Credit Card | 8.613.616 | 27,6 |
| ACH | 3.773.469 | 12,1 |
| Cash | 3.152.974 | 10,1 |
| Reinvestment | 1.905.360 | 6,1 |
| Wire | 1.107.973 | 3,5 |
| Bitcoin | 631.886 | 2,0 |

### Moneda en la que se paga

| Moneda | Transferencias |
| --- | --- |
| US Dollar | 11.839.293 |
| Euro | 7.369.593 |
| Yuan | 1.696.290 |
| Rupee | 1.228.509 |
| Canadian Dollar | 1.004.247 |
| Swiss Franc | 983.191 |
| Australian Dollar | 962.066 |
| UK Pound | 949.328 |
| Yen | 900.247 |
| Brazil Real | 870.826 |
| Ruble | 813.885 |
| Mexican Peso | 722.982 |
| Saudi Riyal | 646.832 |
| Shekel | 632.547 |
| Bitcoin | 631.647 |
