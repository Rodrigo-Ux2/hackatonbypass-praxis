# Documentación de Centinela

Esta es la entrada para entender el proyecto tal como está implementado. Centinela usa datos sintéticos de una distribuidora para presentar alertas con evidencia, proponer acciones y esperar una decisión humana antes de generar borradores en el sandbox.

## Por dónde empezar

| Si necesitas… | Lee… |
|---|---|
| Entender componentes, flujo, estado real y límites | [Arquitectura actual](arquitectura-actual.md) |
| Preparar datos, ejecutar y verificar | [Operación y validación](operacion-y-validacion.md) |
| Conocer el caso comercial de churn | [Escenario churn](escenarios/churn/README.md) |
| Conocer el caso financiero de mora creciente | [Escenario mora](escenarios/mora/README.md) |
| Simular el precio ante un alza de costo del proveedor | [Escenario pricing](escenarios/pricing/README.md) |
| Entrenar demanda mensual y planificar compras por SKU/bodega | [Inventario y forecasting](escenarios/inventario/README.md) |
| Agregar un caso al registro de agentes | [Guía para agregar un escenario](guia-agregar-escenario.md) |

## Documentos de referencia

- [Plan de implementación del MVP](plan-implementacion.md): diseño, contratos y metas del hackatón. Incluye componentes previstos que aún no están construidos; úsalo como plan, no como inventario de funciones disponibles.
- [Diseño de orquestación](superpowers/specs/2026-10-02-orquestacion-design.md) y [plan de ejecución](superpowers/plans/2026-10-02-orquestacion.md): decisiones y secuencia de desarrollo históricas.
- [Guía de arquitectura extendida](guide/guia_arquitectura_centinela.md): propuesta conceptual más amplia que el MVP actual.
- [`../README.md`](../README.md): requisitos y arranque rápido. [`../PRODUCT.md`](../PRODUCT.md): contexto de producto. [`../diagrama_mvp.mmd`](../diagrama_mvp.mmd): diagrama de referencia.

## Regla de lectura

Cada escenario distingue **hecho medido**, **hipótesis** y **causa desconocida**. Los importes en riesgo no equivalen a pérdidas confirmadas ni a beneficios atribuibles a la acción. Las políticas del kit gobiernan las alternativas; el Analista y el Estratega no calculan cifras. El reloj de simulación corta consultas e impide usar hechos futuros.
