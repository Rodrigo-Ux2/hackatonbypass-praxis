---
version: 1
slug: "frontend-src-app-bandeja-page-tsx"
primary_target: "frontend/src/app/bandeja/page.tsx"
related_targets: ["frontend/src/app/bandeja/[id]/page.tsx", "frontend/src/app/bitacora/page.tsx"]
---

## Scope and mode

Bandeja, detalle y bitácora de Centinela. Modo de operación: revisar evidencia y decidir. Contexto revisado el 2026-10-03; [producto](../../PRODUCT.md) y [frontend](../../frontend/README.md) describen las capacidades presentes.

## Direction contract

Cada alerta se presenta como un expediente de comité: título, exposición, hechos/hipótesis, anexos y dictamen. El total de exposición se interpreta según la API; no equivale a pérdidas confirmadas.

Papel blanco sobre escritorio gris #EEF0F2, tinta #1A1A1A, kraft #D8C39A para pestañas, violeta #5B2A86 para acciones/sello, rechazo #A4161A y gráficos #6E44A5. Source Sans 3 para lectura y cifras; Courier Prime para identificadores. Radio de 2 px y líneas finas, según `frontend/src/app/globals.css`.

La cabecera muestra marca, navegación, fecha de corte y avance de un día. El detalle tiene evidencia, pasos de agentes, dictamen y seguimiento comercial cuando corresponde. El sello usa una animación breve al decidir; los anexos permiten inspeccionar consultas.

Inventario tiene su propia pantalla de planificación y comparte tokens. No se fuerza una metáfora de expediente a sus filtros, periodos y reajustes. Pricing aún no tiene pantalla; Chat y Configuración permanecen pendientes.

## Constraints

Interfaz en español de Colombia. Severidad con palabra y color; foco visible, teclado y diseño adaptable como criterios de aceptación. Los ejemplos son sintéticos y deben distinguirse de detecciones al corte. Sin afirmar cumplimiento total de accesibilidad o validación visual que no se haya realizado.

La guía describe dirección y piezas existentes, no exige generar nuevos entregables de diseño en cada edición documental.
