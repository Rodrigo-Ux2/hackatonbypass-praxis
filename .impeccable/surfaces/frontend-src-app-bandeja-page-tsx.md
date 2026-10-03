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

La cabecera muestra marca, navegación, fecha de corte y avance de un día. La portada de Bandeja es un memorando con decisiones pendientes y las tres de mayor valor. Las pérdidas facturadas se separan de exposición futura. La cartera que pide decisión aparece en Bandeja; los avisos financieros rutinarios se resumen con enlace a Cartera. El detalle tiene evidencia, agentes, dictamen, tareas, contactos comerciales y monitor de resultados según el caso. Las ventas bajo costo usan informe y acuse de revisión. Los anexos permiten inspeccionar consultas.

Inventario tiene riesgo de quiebre y planificación mensual con los mismos tokens. Margen incluye control operativo y simulador de pricing. Cartera, Descuentos, Chat y Configuración también están implementados; su estructura responde a sus controles y consultas. Estado contrastado con `main` (`908ef09`).

## Constraints

Interfaz en español de Colombia. Severidad con palabra y color; foco visible, teclado y diseño adaptable como criterios de aceptación. Los ejemplos son sintéticos y deben distinguirse de detecciones al corte. Sin afirmar cumplimiento total de accesibilidad o validación visual que no se haya realizado.

La guía describe dirección y piezas existentes, no exige generar nuevos entregables de diseño en cada edición documental.
