# Incidencias de los exámenes de la segunda ronda

En este fichero cuento lo que pasó durante los exámenes de HI-Large y LI-Large y lo que decidí en cada momento. Cada decisión la subí a GitHub antes de pedir ninguna etiqueta del examen al que afectaba, y las horas de esos commits lo prueban.

## R14 no cabía en la memoria de mi Mac

Al marcar R14 en HI-Large, el Mac se quedaba sin memoria. Probé todo lo que tenía a mano: trozos de una semana y de un día, y 16, 8, 4 y 2 hilos. Siempre acababa igual. Las otras 19 reglas se marcaron sin problema.

Para entender qué pasaba, hice un diagnóstico que no usa etiquetas. Todo el problema estaba en la primera semana de la réplica, del 29 de agosto al 4 de septiembre, y en dos cuentas enormes del mismo banco. Al principio del periodo solo hay seis días de historia, así que casi todas las relaciones de esas dos cuentas parecían nuevas, y R14 tenía que guardar a la vez unos 1.870 millones de sumas. El resto de semanas apenas le daban trabajo.

Cambiar R14 para evitarlo no era una opción: estaba congelada, y tocarla después de abrir los exámenes habría invalidado su resultado.

## Lo que decidí, y cuándo

Todo fue el 23 de noviembre:
- 13:21. El pre-registro dice que lo que no cabe en memoria se examina en GitHub Codespaces, en una máquina mayor y con el mismo código. Decidí hacerlo así, con un límite: si a las 17:00 R14 no estaba marcada, quedaría fuera de los Large.
- 14:10. Al crear la máquina, GitHub solo me ofrecía dos, de 8 y de 16 GB de memoria; como mucho, lo mismo que mi Mac. Codespaces no me servía, así que R14 quedó fuera del examen de HI-Large. Para LI-Large decidí mirar antes, sin etiquetas, si le pasaba lo mismo.
- 18:58. Le pasaba lo mismo: unos 1.870 millones de sumas en su primera semana, el 95 % por dos cuentas del mismo banco. R14 quedó también fuera de LI-Large.

Ninguna de estas decisiones cambió una regla, los datos o la forma de medir.

## Cómo terminó

HI-Large y LI-Large se examinaron ese mismo día, a las 19:03 y a las 19:07, con las 19 reglas restantes. Al dejar fuera R14, la corrección de Holm se hace con una regla menos. La repetí como si R14 estuviera y no hubiera pasado, y ninguna otra regla cambia de resultado.

En resumen, los dos exámenes confirman lo principal:
- Las 8 reglas de la primera ronda vuelven a encontrar más blanqueo que el azar en los dos Large. Su orden se mantiene en HI-Large, pero no del todo en LI-Large, el conjunto con menos blanqueo.
- De las reglas nuevas pasan 8 de 11 en HI-Large y 7 de 11 en LI-Large. R10 v3 y R13 v2 pasan en los dos y siguen dando alertas que se pueden revisar.
- R09 v2 no marcó nada en ninguno de los dos, y R17 volvió a quedar por debajo del azar.

R14 conserva su examen de LI-Medium, donde pasó con un lift de 2,9. Los resultados completos están en "experimentos/segunda/".
