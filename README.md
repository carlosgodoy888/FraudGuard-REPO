# FraudGuard

Trabajo Fin de Grado de Ingeniería Informática (Universidad Europea, curso 2026-27).

FraudGuard detecta fraude con tarjeta y blanqueo de capitales, y explica cada alerta para que una analista pueda revisarla.

## Estado

En desarrollo. Los datos ya están preparados y explicados en `documentacion/datos.md`. El modelo de fraude con tarjeta está hecho y probado (`documentacion/modelo_tarjetas.md`). El plan para evaluar las reglas de blanqueo está escrito (`documentacion/plan_evaluacion.md`). Ahora: la memoria v0.

## Instalación

Con [uv](https://docs.astral.sh/uv/), desde la carpeta del proyecto:

```bash
uv sync
source .venv/bin/activate
```

## Datos

No están en el repositorio. Se descargan de Kaggle y se guardan en `datos/originales/`:

- `ulb/creditcard.csv`: Credit Card Fraud Detection (ULB).
- `ibm_aml/`: HI-Small, LI-Small y HI-Medium de IBM Transactions for Anti Money Laundering (versión 8).

## Carpetas

- `src/fraudguard/`: el código.
- `pasos/`: los scripts, en orden.
- `pruebas/`: las pruebas.
- `registro/`: la ficha de los datos.
- `cuadernos/`: la exploración.
- `experimentos/`: los resultados.
- `documentacion/`: la documentación y la memoria.
