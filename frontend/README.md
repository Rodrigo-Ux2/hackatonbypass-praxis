# Centinela · frontend

Interfaz Next.js 16.3.8 (App Router) con React 19.2.8, Tailwind 4 y Recharts, según `package.json`. Contexto contrastado el 2026-10-03 con `main` (`908ef09`). Antes de editar código, lee [AGENTS.md](AGENTS.md); esta versión requiere consultar sus guías locales.

## Pantallas actuales

| Ruta | Función |
|---|---|
| `/` | Entrada que redirige a Dashboard |
| `/dashboard` | Clientes activos, margen bruto, stock y productos sin ventas; gráficos por día, semana, mes o trimestre y una métrica rápida por cada una de las seis áreas |
| `/churn` | Fuga de clientes: indicadores, búsqueda y filtros de expedientes activos e históricos |
| `/ventas-bajo-costo` | Pérdidas facturadas: informes por revisar e historial de revisiones |
| `/consumo-ia` | Llamadas, tokens de entrada/salida y costo estimado en USD por proveedor y modelo |
| `/bandeja` | Memorando del día, tres decisiones de mayor valor y lista de expedientes; pérdidas facturadas separadas de exposición |
| `/bandeja/[id]` | Evidencia, agentes, dictamen, ofertas/tareas; contactos de churn, resultados de churn/cartera e informe de bajo costo según tipo |
| `/bitacora` | Eventos e integridad de la cadena |
| `/cartera` | Decisiones financieras, tramos, cupo, concentración, tendencia y avisos rutinarios; requiere PostgreSQL |
| `/inventario` | Riesgo de quiebre al reloj y plan mensual con filtros/reajustes de OC; 20 combinaciones por página |
| `/descuentos` | Control semanal PASA/NO PASA por vendedor y enlace al expediente |
| `/margen` | Control de margen, revisión de precios, puente contable y simulador de pricing |
| `/chat` | Compatibilidad con enlaces anteriores: abre el asistente flotante y vuelve al dashboard o expediente |
| `/config` | Reglas de referencia, autoridades y autonomía Propone |

La navegación principal tiene ocho secciones: Dashboard, Fuga de clientes, Mora y cartera, Descuentos, Ventas bajo costo, Erosión del margen, Quiebre de stock y Consumo de IA. Bitácora y Configuración tienen accesos auxiliares en la cabecera. La ruta `/inventario` conserva el control de quiebre y la planificación de compras. Los expedientes siguen en `/bandeja/[id]` y resaltan el área a la que pertenecen.

El asistente y las notificaciones se despliegan desde dos botones fijos en la esquina inferior derecha. Solo un panel está abierto a la vez; se cierran con el botón, minimizar o Escape, incluso con el foco fuera del panel. El chat conserva conversación y borrador durante la navegación, al minimizarlo y al consultar los filtros de Descuentos e Inventario mediante `next/form`. El mensaje enviado aparece mientras llega la respuesta; si falla, conserva la pregunta para reintentar. El enlace del expediente permite elegir su contexto y cada respuesta identifica el contexto con el que se envió. Los avisos muestran las alertas pendientes y se refrescan por SSE; el contador indica las no leídas. Leer un aviso es una preferencia local del navegador y no cambia el estado del expediente ni sustituye el acuse de gerencia.

Los avisos rutinarios de cartera viven en Cartera; los que requieren decisión aparecen también en Bandeja. El expediente permite revisar versiones y ofertas comerciales, aprobar artefactos sandbox y registrar tareas. El cierre manual con evidencia está limitado a churn/mora creciente; las notificaciones de bajo costo tienen acuse de revisión. Pricing está integrado en Margen, sin ruta `/pricing` propia. El plan de inventario necesita artefacto; el control de quiebre puede recurrir al promedio histórico y lo declara.

### Dashboard gerencial

El esquema de referencia es el original de `Kit_Equipos/datos/sql`. El adaptador del dashboard consulta directamente sus tablas `pedidos`, `pedidos_detalle`, `clientes`, `costos_proveedor`, `productos` e `inventario_diario` dentro de transacciones de solo lectura. No requiere crear vistas, conceder permisos ni ejecutar migraciones en la base del kit. Si la conexión no dispone de lectura, se informa el error; el dashboard no cambia permisos automáticamente.

La pantalla abre con lo que pide decisión (dinero en juego, su reparto por área y las propuestas por atender), sigue con las seis tarjetas de módulo y termina con la vista comercial; los accesos del encabezado saltan a cada bloque.

La vista comercial consulta `GET /dashboard` con `start`, `end` e `inactive_months`. Su barra de filtros, fija al desplazarse en escritorio, aplica al hacer clic los últimos 30 días, 3, 6 o 12 meses; el rango personalizado, dentro del historial y hasta el corte, se confirma con «Aplicar rango». Los filtros quedan en la URL. Si no se elige una agrupación, la vista usa días hasta 45 días de rango, semanas hasta 200 días y meses por encima; al elegirla queda fija en la URL. La agrupación global cambia los cinco gráficos (ventas netas, clientes, margen, stock y productos sin movimiento); cada gráfico puede usar una agrupación independiente por día, semana (lunes a domingo), mes o trimestre.

Cada cifra muestra su tendencia y la variación del último intervalo completo frente al anterior, nombrando ambos («sept vs. ago»); el margen varía en puntos y el resto en porcentaje. Los extremos del rango pueden producir intervalos parciales: en ventas, clientes y margen no entran en la comparación, se dibujan en tono claro o punteado y se señalan en el detalle y en la tabla accesible de cada gráfico.

Los clientes activos son compradores únicos de ventas **facturadas** con unidades positivas. El margen bruto divide la utilidad bruta agregada por las ventas netas agregadas, sin promediar porcentajes diarios. El stock cuenta SKU distintos entre bodegas y muestra el saldo al cierre del intervalo, nunca la suma de saldos diarios. Los períodos sin ventas tienen margen no disponible; un cierre de inventario ausente tampoco se representa como cero.

La ventana sin ventas (1 a 12 meses) es independiente del rango visible y termina en cada cierre. Incluye el catálogo actual completo, también los productos que nunca se vendieron y los que no tienen stock. Requiere historia suficiente para cubrir toda la ventana; el catálogo no permite reconstruir altas históricas de productos. La tabla permite buscar, paginar y mostrar solo productos con existencias; el capital inmovilizado usa el costo vigente al cierre y queda sin cuantificar si falta algún costo o saldo.

Las seis tarjetas indican sus alertas pendientes (o «Al día») y resumen clientes en riesgo de fuga, cartera vencida, vendedores fuera de política, pérdida facturada bajo costo, líneas bajo el margen mínimo y SKU en riesgo de quiebre. Los controles conservan sus ventanas de política y las indican en cada tarjeta; la pérdida facturada sigue el período comercial seleccionado. Las alertas y decisiones conservan el corte vigente. Esta pantalla requiere desplegar el backend actualizado; no genera cifras ficticias si la consulta falla.

### Consumo de IA

`GET /consumo-ia` agrega eventos `consumo_ia` registrados una vez por respuesta de los clientes Claude y JEV. Incluye chat, informes y el grafo; también respuestas rechazadas o incompletas cuando el proveedor informa uso. No suma nuevamente trazas de paquetes ni informes. Los datos previos a la instrumentación y fallos sin uso informado no se reconstruyen. Con PostgreSQL, el registro comparte la persistencia de la bitácora; sin base se pierde al reiniciar API o simulación.

Los importes son estimaciones con las tarifas configuradas en el backend. Los modelos desconocidos y el uso de caché de Claude sin tarifa definida conservan sus tokens y se señalan como costo pendiente. Cuando ninguna llamada tiene tarifa, el total y la tarjeta del proveedor muestran «Por calcular»; cuando solo parte tiene tarifa, muestran el costo parcial. Se preservan decimales suficientes para mostrar importes pequeños de JEV. Las fechas son reales, independientes del reloj del kit. El frontend requiere desplegar también el backend actualizado.

## Ejecutar y verificar

Usa Node 22 o un runtime compatible con las dependencias fijadas; `package.json` declara pnpm 11.23.0. Desde esta carpeta:

```powershell
corepack pnpm install --frozen-lockfile
corepack pnpm dev
corepack pnpm typecheck
corepack pnpm lint
corepack pnpm build
```

El servidor de desarrollo se abre en `http://localhost:3000`. La API debe estar levantada para cargar datos. El build usa `next/font/google` para Source Sans 3 y Space Grotesk y puede requerir red.

Las pruebas de interfaz usan Playwright en escritorio y móvil con una API local determinista, sin credenciales ni llamadas a proveedores de IA. Con el servidor de desarrollo detenido, ejecuta:

```powershell
corepack pnpm exec playwright install chromium
corepack pnpm test:e2e
```

El comando levanta la API de prueba en `127.0.0.1:8011` y Next en `127.0.0.1:3100`. Comprueba las ocho secciones, el chat persistente al navegar y filtrar, notificaciones y SSE, enlaces anteriores, costos pequeños de JEV, tarifas pendientes y estados de error. Las capturas quedan en `test-results/`. Los datos de control de estas pruebas no sustituyen una validación de las consultas PostgreSQL ni de los modelos de inventario.

## Conexión y contratos

- `API_URL`: peticiones desde el servidor Next; por defecto `http://localhost:8000`.
- El navegador usa `/api/chat` y `/api/eventos` en el mismo origen. Next retransmite ambos flujos a `API_URL`; no necesita CORS ni una URL de backend accesible desde el dispositivo del usuario.
- Compose configura `API_URL=http://api:8000`. La variable anterior `NEXT_PUBLIC_API_URL` ya no se utiliza en el frontend.
- `corepack pnpm gen:api` genera `src/lib/api-tipos.ts` desde `../backend/openapi.json`. No editar ese archivo manualmente.

Las mutaciones del flujo de alertas pasan por acciones de servidor en `src/app/acciones.ts`; SSE actualiza pasos/estado y avisos de bajo costo. Inventario usa un formulario GET con su propio corte, inicializado desde el reloj. Su sección de riesgo usa siempre el reloj. El simulador de Margen también exige el corte del reloj.

«Seguimiento comercial» guarda contactos y observaciones. «Qué pasó después» muestra `DetalleAlerta.verificaciones` desde la ejecución, a 7/30/60 días; los horizontes fuera del kit se rotulan no observables sin inventar un resultado de API.

## Diseño y contexto

La paleta se define en `:root` de `src/app/globals.css`: azul `#005A8D` para acciones, cian `#00A6C8` para acentos y oscuro `#1B2B3A` para navegación. Las superficies usan blanco y `#F2F2F2`, con texto `#222222` y `#666666`. El cian tiene una variante más oscura para texto sobre fondos claros. Los estados de advertencia, error y éxito conservan ámbar, rojo y verde; la selección usa azul y cian. Los alias existentes y los gráficos se derivan de los mismos tokens.

[PRODUCT.md](../PRODUCT.md) describe usuarios y límites actuales. Los tokens están en `src/app/globals.css`; el contrato visual de la Bandeja vive en [la guía de superficie](../.impeccable/surfaces/frontend-src-app-bandeja-page-tsx.md). El diseño de expediente aplica a alertas; inventario conserva sus tokens con una estructura de planificación.

Consulta [cumplimiento](../docs/cumplimiento-kit.md) para los informes históricos y [operación](../docs/operacion-y-validacion.md) para reproducir la validación del backend. La suite de interfaz verifica escritorio y móvil, teclado, conservación del chat y eventos. No sustituye una auditoría completa de accesibilidad.
