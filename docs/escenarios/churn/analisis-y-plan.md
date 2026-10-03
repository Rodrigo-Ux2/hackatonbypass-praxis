# Churn ampliado: análisis y plan aplicado

Inicio del análisis: 2026-10-02. Verificación: 2026-10-03. Fuente: `Kit_Equipos`, esquema, CSV, métricas y las tres políticas; implementación revisada desde `d4c6128`. [Volver a la guía del escenario](README.md).

## Diagnóstico

El kit contiene 500 clientes y doce meses (2025-10-01 a 2026-09-30). Churn no contractual no tiene una etiqueta de baja confirmada. El detector existente identifica ausencia superior a tres intervalos medios, con al menos diez días de compra; solo prioriza compradores regulares (CV < 0,5). Investiga cartera y disponibilidad después de detectar. Esto deja fuera deterioro con compras presentes y coincidencias colectivas. CSV y vistas omiten canal y proveedor aunque existen en las tablas.

La solicitud actual pide analizar, planear y aplicar; la frase «solo como plan» pertenece al antecedente citado. Esta ampliación conserva los contratos públicos y las aprobaciones del proyecto.

## Cobertura de datos y decisiones

| Fenómeno | Evidencia disponible y alcance | Implementación / límite |
|---|---|---|
| Interrupción total, latencia o frecuencia decreciente | Fechas de pedidos, intervalos, historial individual | Conservar cadencia; añadir caída persistente de frecuencia en ventanas comparables |
| Cliente zombi o actividad residual | Compras presentes, ventas muy inferiores a su base | Señal operativa, nunca etiqueta personal ni abandono confirmado |
| Ticket en descenso gradual | Neto por pedido en tres períodos | Calcular tendencia con mínimo de pedidos; distinguir cantidad, precios y mezcla |
| Churn parcial de valor | Caída sostenida de ventas aun con pedidos | Revisión exploratoria; exposición histórica no equivale a pérdida |
| Concentración / abandono de líneas | SKU y línea por pedido | Comparar participación, amplitud y desaparición de líneas habituales |
| Compra de productos más baratos | Precios, cantidades y SKU | Índice de precio de canasta a precios de referencia y precio pagado de SKU comunes; no inferir calidad ni comparar unidades heterogéneas como equivalentes |
| Migración de canal o vendedor | Ambos constan en cada pedido | Mostrar cambio de dominante; con volumen comercial estable es migración interna, no prueba de fuga de la empresa |
| Mora anterior al deterioro | Factura, vencimiento, pagos parciales y fechas | Reconstruir vencido al inicio de la ventana y al corte; precedencia temporal, nunca causa demostrada ni alerta comercial por mora aislada |
| Coincidencias por segmento, ciudad, canal, vendedor, línea o proveedor | Dimensiones del cliente y compras previas | Cohortes de exposición previa con denominador fijo, tasa actual y anterior; proveedor compartido no implica responsabilidad |
| Estacionalidad, calendario, compras irregulares | Un ciclo anual, días de compra y comparación con pares | Ventanas de 28 días equilibran días de semana; no se confirma estacionalidad anual ni se elimina una señal por una caída de pares |
| Precio, descuento, margen, costo de servir | Neto, costo, descuentos; sin costo logístico/comercial real | Incluir margen y precio como contexto; beneficio neto y CLV no estimables |
| Quiebre de stock, surtido y proveedor | Inventario por SKU/bodega, órdenes de compra fechadas | Disponibilidad actual ya investigada; atribución de bodega al cliente es una aproximación geográfica. Retrasos históricos y stock antes del deterioro requieren investigación adicional; no se atribuye causalidad |
| Cancelaciones / pedidos no atendidos | Estado final y facturas | No se conoce fecha/motivo de cancelación ni entrega; no reconstruir un evento histórico inventado |
| Cliente nuevo que no repite, único o reactivado | Alta, primer pedido, recompra | Mostrar insuficiencia de historia; no aplicar umbrales de compradores frecuentes a nuevos. Recompra no demuestra recuperación sostenida |
| Contracción general del mercado o de cohortes | Comparación interna | No hay mercado externo ni ventas de competidores; coincidencia no demuestra contagio ni pérdida de cuota de cartera |
| Reclamos, calidad, mala atención, salida del vendedor, cierre del negocio, competencia, fraude, cambio de identidad | No hay CRM, devoluciones, visitas, bajas laborales, motivos ni identidad unificada | Evidencia faltante: investigación humana. No emitir diagnósticos ni probabilidades sobre estos motivos |

No es posible garantizar «todas las variables posibles»: se distingue lo observable, las hipótesis investigables y los fenómenos sin datos.

## Secuencia de aplicación

1. Preservar canal y proveedor en CSV y vistas PostgreSQL; versionar fórmulas y mantener filtros al corte.
2. Incorporar consultas registradas de ventanas, señales, mezcla/migración, precedencia de mora y cohortes. Python calcula cifras; el LLM solo interpreta.
3. Extender el Vigía con deterioro parcial en Digest, conservando la regla original para la Bandeja. Un expediente por cliente y episodio; no sumar riesgos de grupos que se superponen.
4. Entregar automáticamente las señales y coincidencias al Analista. Ante causa desconocida, recomendar investigación con responsable, datos faltantes y seguimiento. Conservar guardrails de crédito, margen y aprobación.
5. Probar tendencias, migración sin pérdida, historia corta, cohortes pequeñas, pagos parciales, datos futuros, duplicación de alertas y recuperación. Ejecutar replay sobre el kit y documentar resultados sin confundirlos con precisión validada.

## Reglas exploratorias (no políticas del kit ni probabilidades calibradas)

Tres ventanas completas y consecutivas de 28 días, ordenadas antigua, intermedia y reciente. Base económica = media de las dos anteriores. Se requieren al menos cinco pedidos en cada ventana base y detalle completo; para ticket/precio/mix también cinco recientes. Se conserva el requisito de diez días de compra históricos. Importes son ventas netas de pedidos no cancelados, no necesariamente facturación entregada.

- Actividad residual: compra reciente positiva y ventas recientes <= 25% de la base.
- Caída de ventas o frecuencia: ambas transiciones decrecientes, cada una <= 80% del período anterior.
- Ticket gradual: cada transición <= 85% del ticket anterior.
- Concentración: al menos tres líneas antes y una ahora, con compras recientes suficientes.
- Canasta de menor precio de referencia: índice ponderado por cantidades usando precio neto unitario observado en la base, restringido a SKU comunes; caída >= 20% y cobertura monetaria >= 80% en ambas ventanas. Es un proxy de composición, sin catálogo de gamas.
- Cambio de canal/vendedor dominante: dominante diferente, participación >= 60% en ambos períodos. Continuidad comercial exige pedidos y ventas recientes >= 80% de su base; migración aislada no dispara churn.
- Cohortes: pertenencia por exposición anterior (no por resultados actuales), mínimo diez clientes evaluables, al menos tres afectados, tasa >= 30% y aumento >= 15 puntos frente a 28 días antes, sobre los mismos miembros. Se contrasta con tasa del resto y se informa si el deterioro es generalizado. Son coincidencias en una ventana común, no prueba de simultaneidad exacta, significancia estadística o causalidad; evitar barrido libre de combinaciones.

La evaluación anterior usa exclusivamente datos disponibles entonces. Segmento, ciudad y proveedor del catálogo no tienen versiones históricas: esa limitación queda registrada. El tamaño mínimo reduce ruido pero no elimina múltiples comparaciones; las señales nuevas van a Digest hasta calibración temporal y revisión comercial.

## Qué, consecuencias, sugerencias y consecuencias de sugerir

| Observación | Consecuencia posible, no confirmada | Sugerencia basada en evidencia | Costo / riesgo y comprobación |
|---|---|---|---|
| Menor actividad o valor | Menor venta y margen si persiste | Contacto diagnóstico y comparación con el histórico | Contactos innecesarios si es calendario; registrar motivo y observar recompra, venta y margen |
| Canasta concentrada/barata | Menor amplitud comercial o margen | Verificar necesidades y surtido antes de cotizar | Incentivo puede destruir margen o subsidiar compras existentes; simular políticas, nunca prometer recuperación |
| Migración interna | Pérdida aparente para un canal/vendedor, continuidad para empresa | Conciliar propiedad y atención del cliente | Doble contacto o atribución errónea; verificar continuidad total |
| Mora previa | Restricción de compra y tensión de caja posibles | Coordinar con expediente de Cartera | Ofrecer crédito puede aumentar exposición; aprobación comercial no autoriza excepciones financieras |
| Varios clientes deteriorándose | Problema común que podría extenderse | Investigar clientes afectados y comparables no afectados, cronología, suministro, precios y atención | Culpar al proveedor/vendedor sin evidencia genera decisiones equivocadas; dejar causa desconocida y seguimiento del patrón |
| Falta de causa observable | Persistencia o expansión del patrón posible | Solicitar evidencia faltante, asignar responsable y fecha | Investigar consume capacidad; priorizar exposición histórica sin sumarla entre cohortes |

No hay resultados de intervenciones ni contrafactual: recuperación, ROI y probabilidad de abandono permanecen no cuantificados. El seguimiento a 7/30/60 días informa observaciones, no atribución causal. Un pedido aislado no resuelve deterioro parcial; sus episodios no se cierran automáticamente por recompra.

## Validación y operación

Las nuevas consultas utilizan el contrato genérico existente; los anexos del frontend las muestran sin cambios de esquema. Las coincidencias se registran una sola vez por snapshot y se referencian desde cada cliente afectado, sin dinero adicional por cohorte. Los expedientes individuales conservan aprobación y seguimiento independientes.

Para bases existentes, ejecutar con el rol de migración `infra/db/06_churn_dimensiones.sql`; la tarea de migraciones de Compose también lo aplica. Nuevas bases lo ejecutan por orden de inicialización. El rol de agentes continúa teniendo solo lectura de vistas.

Pendiente de validación comercial antes de subir nuevas señales a Bandeja: precisión por ventana, alertas por vendedor, revisión de falsos positivos, semillas alternativas y resultados de contactos. No usar los ID del generador como reglas. Límites no implementados como detectores (p. ej., insatisfacción, estacionalidad anual, churn por retraso logístico) quedan explícitos arriba.

## Resultado del replay y verificación

Verificación terminada el 2026-10-03. El archivo [`evaluacion-kit.json`](evaluacion-kit.json) conserva versión de fórmulas, huella de datos y detalle de las revisiones. Al corte 2026-09-30, sobre 500 clientes y 20.013 pedidos:

- 27 señales por la cadencia existente; C0061 sigue siendo el único caso en Bandeja. Las otras 26 requieren revisión en Digest.
- 8 revisiones adicionales en Digest: C0153, C0425 y C0485 por ticket gradual; C0318 y C0382 por ventas y frecuencia; C0324, C0459 y C0472 por ventas. Son candidatos a investigación, no ocho abandonos confirmados.
- Una señal de actividad residual coincide con un cliente ya detectado por cadencia; no se crea otro expediente por esa señal.
- Ninguna cohorte supera conjuntamente muestra mínima, afectados, tasa y aumento temporal. No hay evidencia suficiente bajo estas reglas para afirmar un patrón colectivo; esto tampoco prueba su ausencia.
- No hay señales de canasta barata o concentración que superen los requisitos en este corte. Ambas rutas se verificaron con casos controlados.

Comando desde `backend`:

```powershell
.venv/Scripts/python -m herramientas.evaluar_churn --kit ../Kit_Equipos-20261002T150609Z-1-001/Kit_Equipos --corte 2026-09-30 --salida ../docs/escenarios/churn/evaluacion-kit.json
.venv/Scripts/python -m pytest -q
```

Resultado: **107 pruebas pasan; 4 pruebas de PostgreSQL omitidas** porque el servicio no está disponible. El kit oficial sí se ejecutó (se corrigió la búsqueda de su directorio en la prueba que antes se omitía). Se verificaron casos con LLM simulado y el flujo existente de aprobación; no se hizo una llamada a un LLM externo. La migración PostgreSQL queda preparada e integrada con Compose, pendiente de ejecutarse en una base disponible. No se modificaron los CSV ni los documentos originales del kit.
