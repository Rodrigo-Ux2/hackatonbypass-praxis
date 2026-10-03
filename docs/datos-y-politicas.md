# Datos, políticas y significado de las cifras

Fuentes consultadas: adaptadores de `backend/`, inicialización SQL e informes del kit versionados. Revisión: 2026-10-03 contra `main` (`908ef09`); el kit externo no está instalado en este checkout. El dataset de referencia representa una distribuidora ficticia con **500 clientes, 200 SKU, 25 vendedores, 40 proveedores y 2 bodegas**, entre 2025-10-01 y 2026-09-30. Los importes están en COP y son sintéticos.

## Fuentes disponibles

| Grupo | Tablas | Uso actual |
|---|---|---|
| Comercial | clientes, pedidos, pedidos_detalle, vendedores | Cadencia, ventanas, segmento, canal, vendedor, precio efectivo y ventas |
| Catálogo/precio | productos, lista_precios, costos_proveedor | Línea, ABC, proveedor, vigencias, precio y costo |
| Cartera | facturas, pagos | Saldo abierto, vencido y precedencia de mora |
| Abastecimiento | inventario_diario, ordenes_compra, proveedores, bodegas | Existencias, demanda atendida, suministro y planificación |
| Referencias | ref_topes_descuento, ref_margen_minimo_linea | Topes comerciales y margen mínimo |

El kit contiene 20.013 pedidos, 60.103 líneas y 146.000 registros de inventario diario. Los archivos originales, su diccionario y políticas se conservan en el kit excluido de Git. Los nombres personales se eliminan de la evidencia enviada a los modelos; no hay datos de clientes reales.

## Diferencias entre escenarios

| Escenario | Fuente y objetivo | Tratamiento de inventario/cancelaciones |
|---|---|---|
| Churn | Snapshot CSV o vistas: interrupción y deterioro de compras | Contexto de stock actual; pedidos cancelados excluidos según foto final |
| Mora/cartera | SQL en vivo; snapshot como evidencia de respaldo/evaluación fuera de línea | Saldos descuentan pagos parciales; tendencia, riesgo ML y monitor financiero presuponen pagos completos del kit |
| Descuentos y margen | Snapshot CSV o vistas, listas/costos y política vigente | Excluyen cancelaciones según foto final; puente contable y cumplimiento no demuestran causalidad |
| Ventas bajo costo | Líneas facturadas del día y aporte del vendedor en 30 días | Neto frente al costo registrado en cada línea; excluye pendientes y cancelados |
| Quiebre | Snapshot más CSV de inventario y modelo compatible o promedio histórico | Cobertura retrospectiva y proyección de suministro son medidas distintas; la OC vencida no se cuenta como llegada confiable |
| Pricing | Ocho tablas CSV o vistas; unidades diarias de pedidos no cancelados | Días con stock inicial/final no positivo o desconocido se censuran. Ceros con stock permanecen como observaciones |
| Inventario | Seis CSV; por defecto unidades solicitadas brutas | Incluye pedidos luego cancelados porque no se conoce fecha de cancelación. Alternativa `salidas` mide demanda atendida |

Estos objetivos **no son intercambiables**. La demanda de inventario no se utiliza automáticamente como curva de pricing, y una baja de venta observada no identifica por sí sola churn.

## Tiempo y calidad

- El corte filtra hechos fechados: pedidos, facturas, pagos, precios y costos según el adaptador. Las features y etiquetas de entrenamiento tienen sus propios cortes temporales documentados.
- Cliente, segmento, cupo, proveedor y estados finales carecen de historial completo. Filtrar fechas no permite reconstruir versiones inexistentes.
- La ABC original usa información del año completo. Inventario reconstruye ABC histórica para features y replay previo a la foto; pricing usa la clase del catálogo y conserva esta limitación.
- Los pedidos del kit no traen bodega; se infiere por ciudad según el mapa del generador. Una bodega inferida no confirma el lugar real de despacho.
- Las órdenes pendientes de inventario se reconstruyen por creación, entrega esperada y recepción, no por su estado final. El kit no aporta recepciones parciales fechadas.
- La media mensual de días de pago solo usa pagos observados y puede sesgar los meses recientes. El detector SQL usa en cambio mediana de facturas maduras, incluyendo abiertas sin pago como cota inferior; ambos cálculos responden preguntas distintas.
- Un año permite analizar calendario y tendencias, pero no confirmar estacionalidad anual recurrente.
- Las vistas originales del kit no filtran todas sus fechas con `fecha_corte()`. Las consultas propias usan parámetros explícitos; no reutilices una vista como prueba de un corte histórico sin auditarla.

Los módulos rechazan varias clases de datos incompletos o incompatibles. No existe un validador universal ni un pipeline de calidad para cualquier ERP.

## Políticas

La fuente son los tres JSONL individuales de `knowledge/Vectorizable`, con 43 fragmentos, validados por `backend/conocimiento/catalogo.py`. [politicas.py](../backend/agentes/politicas.py) los adapta a los agentes, conservando ID y huella. Se selecciona la última versión documental vigente por módulo y fecha. `/politicas` permite consultarlos; la recuperación opcional usa embeddings locales y pgvector, conservando las reglas obligatorias. Consulta la [guía de consumo y exportación](../knowledge/README.md).

| Política | Uso |
|---|---|
| FIN-POL-004 | Plazos, cupo, tramos de mora, comunicación y escalamiento |
| COM-POL-002 | Descuentos por segmento, aprobación especial, venta bajo costo y revisión comercial |
| OPE-POL-007 | Cobertura ABC, OC retrasadas, revisión de precios y mínimos por línea |

Las políticas disponibles tienen vigencia desde 2026-01-01. Pricing e inventario rechazan cortes anteriores cuando no hay una regla numérica vigente. Inventario carga las coberturas ABC desde los metadatos del JSONL.

El Vigía SQL de cartera tiene umbrales en `UmbralesMora`/`UmbralesCartera` y no aplica ese filtro de vigencia; el replay registra disparadores desde 2025. Es una limitación pendiente, no evidencia de una versión de FIN-POL-004 anterior a la disponible. Su monto material de 5 millones es calibración del equipo. La recuperación vectorial tampoco mapea todavía los tres tipos financieros distintos de `mora_creciente`.

El margen de pricing se calcula sobre venta: `(precio - costo) / precio`, no sobre costo. El piso es `nuevo_costo / (1 - margen_minimo)`, redondeado hacia arriba. Se aplica el mayor mínimo entre `ref_margen_minimo_linea` y OPE-POL-007 vigente; una diferencia se informa en las advertencias.

Inventario aplica cobertura A=10, B=7 y C=5 días a su demanda diaria pronosticada para calcular seguridad. Esa fórmula de planificación difiere de la cobertura retrospectiva del kit, que usa salidas de los últimos 30 días.

## Trazabilidad y resultados

Una consulta registrada conserva nombre, parámetros, corte, filas, columnas y huella. En SQL, `sql_hash` identifica el texto de consulta; en cálculos Python, el adaptador registra su evidencia y versión. Los artefactos ML agregan huellas de datos/modelo, esquema y validación.

- **Churn:** exposición de ventas históricas; no pérdida confirmada ni recuperación estimada por una campaña.
- **Mora:** saldo del tramo o exceso sobre cupo; no cobro garantizado.
- **Pricing:** ganancia bruta condicional al precio, costo y demanda simulada. La base histórica está normalizada al precio/costo vigentes y ritmo con stock; no es la suma contable de facturas.
- **Inventario:** unidades de demanda y suministro recomendado; no ahorro financiero ni promesa de disponibilidad diaria.
- **Ventas bajo costo:** pérdida bruta facturada de líneas deficitarias; no se suma al total de exposición futura ni equivale a utilidad neta del vendedor.
- **Confianza:** las puntuaciones heurísticas o del decisor no son probabilidades calibradas de éxito.

Los ID conocidos del kit son ejemplos de evaluación, nunca reglas del detector. Hay informes multisemilla de churn/snapshot y del Vigía SQL de cartera; margen documenta un contraste con semilla 123. Esto no certifica generalización a datos reales ni implica que todos los servicios ML tengan una evaluación multisemilla equivalente.

## Expedientes de ejemplo conservados

`backend/plataforma/datos_ejemplo.json` contiene siete casos al 2026-09-30, preparados por `backend/herramientas/generar_datos_ejemplo.py`. Permiten recorrer la interfaz sin fuente configurada; no son la salida de siete detectores activos.

| ID de muestra | Caso / entidad | Interpretación |
|---|---|---|
| A-0001 | Mora, C0496 | Ejemplo de tendencia y saldo; con fuente, el Vigía SQL crea un expediente nuevo al avanzar |
| A-0002 | Margen de Hogar, proveedor PR08 | Alza de costo en cuatro SKU; con fuente configurada, el [control de margen](escenarios/margen/README.md) crea el expediente real el día del alza |
| A-0003 | Stock, P0119 en BOD-MDE | Cobertura y retraso de OC-003421; no es un resultado del nuevo plan mensual |
| A-0004 | Descuentos, V03 | Líneas sobre tope sin aprobación; con fuente configurada, el [control de descuentos](escenarios/descuentos/README.md) crea expedientes semanales reales |
| A-0005 | Churn, C0061 | Muestra separada del episodio que produce el detector en un replay |
| A-0006 | Precio fuera de lista, P0097 | Anomalía de precio de ejemplo. El control de descuentos la detecta como descuento efectivo sobre el tope en los cuatro vendedores de Occidente y la marca como patrón común de precio |
| A-0007 | Cartera vencida, C0063 | Ejemplo de saldo/atraso; `cartera_vencida` sí está registrado junto con los otros tres tipos financieros |

El ejemplo de mora y la prueba SQL coinciden en 29,9 días para octubre de 2025. Conserva la procedencia de cada cifra; no presentes el JSON de muestra como resultado recién consultado. Los valores y ventanas originales de los planes retirados no sustituyen los cálculos vigentes.
