# Product

<!-- impeccable:product-schema 1 -->

Revisado el 2026-10-03 contra `main` (`908ef09`). Contexto de producto para diseño; el detalle técnico está en [docs](docs/README.md).

## Platform

web

## Stack

Next.js 16, React 19, Tailwind 4 y Recharts. Backend Python con FastAPI, Pydantic y LangGraph; PostgreSQL con extensión pgvector disponible. Pricing usa CatBoost, inventario LightGBM y cartera una regresión logística como evidencia de riesgo. Las políticas se consumen desde un catálogo JSONL por módulo y vigencia; hay recuperación opcional con embeddings locales y pgvector; no se usa shadcn/ui.

## Users

- Gerencia: CFO simulado que revisa, edita, aprueba o rechaza planes sandbox; no concede excepciones implícitas.
- Comercial: investiga interrupción/deterioro de compras, decide tareas y registra seguimiento.
- Cartera: revisa saldo, antigüedad y alternativas financieras de un expediente.
- Compras: consulta demanda mensual, cobertura y reajustes propuestos por SKU/bodega.
- Jurado: evalúa escenarios con el reloj simulado y contrasta cifras con evidencia.

## Product Purpose

Centinela convierte datos de la distribuidora en evidencia revisable y propuestas de decisión. El flujo de alertas exige aprobación antes de generar borradores sandbox. Los servicios de pricing e inventario permiten explorar escenarios y planes sin cambiar precios u órdenes.

## Positioning

La Bandeja presenta un memorando del día y expedientes de comité: problema, hechos, hipótesis, exposición y propuesta. Cartera separa decisiones financieras de avisos rutinarios. Inventario ofrece riesgo de quiebre y planificación mensual. Margen incluye el simulador de pricing, disponible también por API y CLI. Las pérdidas facturadas se muestran separadas de la exposición en riesgo. Las muestras y las simulaciones deben conservar su procedencia y sus supuestos.

## Operating Context

Datos sintéticos de 2025-10-01 a 2026-09-30, en COP. La API con fuente empieza sin alertas en el primer día; el modo de ejemplos muestra expedientes al cierre del kit. El estado persistido puede recuperar otro corte.

Recorrido implementado: Bandeja/Digest o Cartera → Detalle → análisis y evidencia → decisión → Bitácora. Churn y cartera verifican resultados a 7/30/60 días desde la ejecución; churn también registra contactos y observaciones. Inventario tiene filtros de fecha, horizonte, SKU y bodega. Chat consulta evidencia por streaming y Configuración muestra reglas de referencia y autonomía Propone. El detalle permite ofertas comerciales versionadas, tareas y cierre con evidencia para churn/mora creciente. Ventas bajo costo se acusa como revisada. El reto original plantea demo de cinco minutos y pitch de tres; no son prestaciones verificadas del software.

## Capabilities and Constraints

| Función | Estado |
|---|---|
| Churn | Detector automático de cadencia/deterioro, cohortes, agentes y seguimiento |
| Cartera | Vigía SQL al avanzar: tendencia, vencido, sobrecupo y concentración; pantalla, agentes y verificación de resultados. Evidencia de respaldo CSV sin detección financiera en vivo |
| Descuentos | Control semanal por vendedor, medidas de COM-POL-002 y evaluación de beneficio contextual |
| Ventas bajo costo | Pérdida facturada, informe al gerente y revisión; sin aprobación de medidas ni recuperación automática |
| Margen | Alzas de costo, precio bajo lista, puente contable y propuestas aprobables |
| Quiebre | Cobertura, órdenes retrasadas, proyección de stock y opciones de proveedor en sandbox |
| Pricing | Simulación de precios con margen mínimo, demanda y confianza en Margen/API/CLI; sin aprobación propia |
| Inventario | Forecasting y compras/reajustes sugeridos; sin emitir órdenes |
| Ejecución | Solo tareas/borradores sandbox del flujo de alertas |
| Datos | Evidencia al corte con limitaciones de atributos que son foto final |
| Identidad | Usuario y rol declarados, sin autenticación empresarial |

Las cifras del grafo enlazan a consultas; los modelos ML entregan supuestos, versión y validación. Exposición, saldo, ganancia esperada y ahorro no son intercambiables. Confianza heurística no significa probabilidad de éxito.

## Brand Commitments

Nombre: Centinela. Dirección visual: espacio de monitoreo con ocho secciones, barra lateral azul petróleo, superficies claras, verde para acciones y colores suaves por área. Rechazo en rojo, siempre con texto. Tipografías Source Sans 3 y Space Grotesk. Tokens en `frontend/src/app/globals.css`; chat y notificaciones permanecen disponibles como paneles flotantes.

No se afirma que exista una auditoría completa de accesibilidad o un sistema de marca externo aprobado.

## Evidence on Hand

Kit sintético, consultas registradas, [replay de churn](docs/escenarios/churn/evaluacion-kit.json), informes de [pricing](docs/escenarios/pricing/README.md), validación de inventario guardada al entrenar y pruebas del repositorio. No hay testimonios, clientes reales, ROI comercial observado ni efecto causal demostrado de una intervención.

## Product Principles

1. Mostrar datos insuficientes y causas desconocidas cuando corresponda.
2. Permitir distinguir hechos, hipótesis, supuestos y consecuencias posibles.
3. Explicar qué cambia la acción y qué riesgo introduce.
4. Conservar aprobación humana y trazabilidad del flujo de alertas.
5. Evitar sumar exposiciones repetidas o confundir una recompra con recuperación atribuible.

## Accessibility & Inclusion

Interfaz en español de Colombia, fechas claras y pesos con separador de miles. Severidad con texto, foco visible, navegación por teclado y diseño adaptable son criterios de diseño. El código incluye foco y salto a contenido; el cumplimiento completo de WCAG requiere una revisión específica.
