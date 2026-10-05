# Rediseño de la interfaz de Centinela

Fecha: 2026-10-03. Estado: aprobado por Rodrigo.

## Objetivo

Rediseñar toda la interfaz tomando como referencia `image.png` (raíz del repositorio): más visual, más interactiva y con cada caso siempre completo. Todo expediente debe mostrar qué está pasando, la consecuencia de no actuar, las acciones sugeridas y la consecuencia de cada acción.

## Restricciones

- No se modifican contratos ni backend. Toda la información sale de los campos que ya publica la API (`frontend/src/lib/api-tipos.ts`).
- Sin dependencias nuevas: Next 16, React 19, Tailwind 4 y Recharts.
- Se mantienen las rutas actuales y la lógica de decisión de `frontend/src/componentes/dictamen.tsx` y `frontend/src/app/acciones.ts`.
- Una cifra nula se muestra como "no cuantificado", nunca como cero ni como proyección inventada.

## Origen de cada bloque del caso

| Bloque | Fuente |
|---|---|
| Qué está pasando | `Alerta.titulo`, `Alerta.metricas` contra `linea_base`, `DecisionPackage.que_paso`, `causa`, `afirmaciones`, `politica_aplicable` |
| Si no actúas | `Alerta.impacto` (monto, tipo, horizonte, supuestos), métricas fuera de umbral; en quiebre, la métrica `dias_sin_stock_sin_accion`; probabilidad de peligro de `evaluacion_opciones` cuando existe |
| Acciones sugeridas | `DecisionPackage.alternativas` y `recomendacion.estratega_accion_id` |
| Si apruebas | De la alternativa elegida: `impacto_esperado`, `pasos`, `riesgos`, `restricciones`, `consecuencias`; probabilidad de éxito y riesgo de `evaluacion_opciones` |
| Evidencia | `consultas` y anexos existentes |

Sin paquete de agentes, "Si no actúas" se muestra igual y el bloque de opciones ofrece analizar con agentes.

## Sistema visual

- Paleta: marino (sidebar y botón primario), ámbar (solo dinero en juego y elemento seleccionado; el texto sobre ámbar va en marino), rojo (severidad alta, caídas, inacción), verde (confianza alta, resultados favorables). Fondo gris azulado claro, superficies blancas con borde de 1 px.
- Un solo radio de 8 px. Sombras casi nulas.
- Tipografía: Space Grotesk para titulares y cifras grandes; Source Sans 3 para texto a 16 px; cifras tabulares. Se retiran Courier, el estilo papel/kraft y el sello animado; la decisión se muestra como banner de estado con actor y hora.
- Transiciones de 150 a 200 ms con salida suave; se respeta `prefers-reduced-motion`. Foco visible marino de 2 px. Contraste AA.

## Shell

Sidebar fija de 240 px con logo, navegación con íconos SVG en línea e insignia de datos sintéticos. Barra superior por página con título, subtítulo, estado de agentes y píldora de fecha simulada con el botón de avanzar. En móvil, barra superior con menú desplegable y una sola columna; las tablas desplazan dentro de su contenedor.

## Pantallas

1. Bandeja: franja de cuatro indicadores (pendientes y críticas, impacto en juego, en seguimiento, aprobadas hoy), lista a la izquierda con tarjetas por caso (severidad, ícono por tipo, titular, monto, antigüedad; activa con borde ámbar; orden por urgencia o monto; pestaña Digest) y expediente a la derecha en cuatro bloques numerados: qué está pasando, elige una opción, consecuencias en comparador lado a lado, evidencia plegable. Barra de decisión fija al pie.
2. Cartera, Margen, Descuentos e Inventario: indicadores arriba, lista o tabla, y panel con situación, sin actuar y acción.
3. Bitácora como línea de tiempo con íconos por tipo; Chat con burbujas y evidencia citada; Configuración en tarjetas.

## Fases y verificación

Fase 1 sistema visual y shell; fase 2 Bandeja y expediente; fase 3 pantallas de control; fase 4 Bitácora, Chat y Configuración. Cada fase termina con `pnpm build`, `pnpm typecheck`, revisión en navegador y un commit local.
