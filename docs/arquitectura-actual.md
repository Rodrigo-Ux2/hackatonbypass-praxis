# Arquitectura actual

Revisada el 2026-10-03 en `feat/churn-e2e`. Consulte [cumplimiento](cumplimiento-kit.md) para las validaciones realizadas. El sistema combina detección por reglas, investigación con agentes y dos servicios de Machine Learning. Los tres recorridos comparten FastAPI y los contratos Pydantic, pero no tienen el mismo ciclo de aprobación.

```mermaid
flowchart TD
    K[Kit sintético CSV o vistas PostgreSQL] --> C[Snapshot al corte]
    C --> V[Reglas de churn, mora, descuentos, margen y quiebre]
    V --> A[Bandeja o Digest]
    A --> E[Consultas registradas e investigación]
    E --> G[Analista, verificador y Estratega]
    G --> D[JEV o respaldo Claude]
    D --> H{Decisión humana}
    H --> X[Ejecutor sandbox]
    X --> B[Bitácora y seguimiento comercial]
    C --> P[CatBoost global de pricing]
    P --> O[Simulación de precios y margen]
    O --> R[Resultado API o CLI]
    K --> I[LightGBM global de inventario sobre CSV]
    I --> F[Plan mensual y reajustes de OC]
    F --> U[Pantalla Inventario, API o CLI]
```

Pricing e inventario se ejecutan a petición. No generan alertas por sí solos y no publican precios ni órdenes. El flujo de margen usa la simulación de pricing como anexo de su evidencia, y el de quiebre usa el pronóstico LightGBM vigente al corte para proyectar el stock y la cantidad a pedir. Pricing registra su simulación en evidencia/bitácora cuando se usa la API; inventario devuelve un plan sin persistir una decisión en el almacén.

## Componentes

| Capa | Código | Comportamiento actual |
|---|---|---|
| Datos comerciales | `backend/datos/clientes.py`, `churn.py`, `descuentos.py`, `margen.py`, `quiebre.py`, `calendario.py` | Carga CSV o vistas; Snapshot, huella, ventanas y cohortes al corte; control de margen, puente contable y días hábiles |
| Vigía | `backend/vigia/clientes.py`, `descuentos.py`, `mora.py` | Churn: episodios, deduplicación, separación Bandeja/Digest y cierre por recompra. Descuentos: control semanal COM-POL-002 por vendedor, una alerta por semana que no pasa. Margen: una alerta por causa (alza de costo con plazo hábil, precio bajo la lista); la caída de línea solo abre expediente si ninguna causa detectada la explica. Quiebre: una alerta por SKU y bodega mientras dure el episodio, con estado que escala de orden retrasada a crítico |
| Investigación | `backend/agentes/consultas.py`, `investigacion.py` | Mora con SQL fijo; churn con catálogo acotado de consultas y rondas de investigación |
| Agentes | `backend/agentes/grafo.py`, `roles.py`, `escenarios.py`, `descuentos.py`, `margen.py` | Registrados `cliente_en_fuga`, `mora_creciente`, `descuento_fuera_politica`, `margen_erosion`, `precio_fuera_lista` y `quiebre_stock`; en descuentos el Analista añade una evaluación de beneficio que no altera las medidas; en margen los precios propuestos nunca bajan del margen mínimo; en quiebre el escenario añade preguntas a JEV (peligro y éxito/riesgo por opción) que quedan en `evaluacion_opciones` del paquete |
| Políticas y cifras | `backend/conocimiento/`, `agentes/politicas.py`, `acciones.py`, `retencion.py`, `verificador.py` | Catálogo JSONL por módulo y vigencia, reglas de cobertura/margen, alternativas calculadas en Python, revisión de cifras del texto |
| Modelos de lenguaje | `modelos.py`, `jev.py` | Cliente Claude y adaptador TypeSafe JEV; respuesta estructurada, reintentos y registro de uso |
| Pricing | `backend/pricing/` | CatBoost global Poisson, validación temporal, curva y optimización con margen mínimo |
| Inventario | `backend/inventario/` | LightGBM global, validación temporal con exclusión de etiquetas futuras, planificación mensual |
| Plataforma | `backend/plataforma/` | API, reloj, estado, cola de trabajos, bitácora, SSE y seguimiento |
| Contratos | `backend/contratos/`, `backend/openapi.json` | Tipos de datos y API; frontend genera sus tipos desde OpenAPI |
| Interfaz | `frontend/src/app`, `frontend/src/componentes` | Bandeja, detalle, dictamen, ofertas, tareas, seguimiento, cierre, bitácora, inventario, descuentos, margen con simulador de precio, chat y configuración |
| Infraestructura | `docker-compose.yml`, `infra/db/` | Postgres 17 con extensión vector, roles separados, vistas y migraciones |

El frontend usa Next.js 16, React 19, Tailwind 4 y Recharts; no tiene shadcn/ui como dependencia. El backend incluye CatBoost y LightGBM. Las versiones resueltas se consultan en los lockfiles. Las [políticas JSONL](../knowledge/README.md) se validan y consultan por módulo/fecha mediante Python y `/politicas`; el CLI exporta texto preparado para embeddings. Hay generación de embeddings locales e indexación/búsqueda con pgvector; el grafo conserva todas las reglas obligatorias. Langfuse sigue pendiente.

## Reloj y modos de datos

La fecha de simulación vive en `Almacen`; el intervalo permitido es 2025-10-01 a 2026-09-30. Los adaptadores reciben el corte explícitamente. `avanzar` barre cada día y `evaluar` procesa el día actual; ambos pueden programar análisis de nuevas alertas de Bandeja si existe orquestador.

Sin fuente, el almacén nuevo carga siete alertas y un paquete de ejemplo al corte final. Con `CENTINELA_DATOS=csv` y `KIT_DIR`, o con `DATABASE_URL`, comienza vacío en el primer día. Si hay estado persistido se restaura ese estado. Configurar una fuente **no carga automáticamente el expediente de muestra A-0001**.

Pricing exige que el corte de la petición coincida con el reloj y elige un artefacto entrenado hasta esa fecha. Inventario recibe su propio `corte`; la pantalla usa el reloj solo como valor inicial del formulario. Su modelo tampoco admite pronosticar desde una fecha anterior al entrenamiento.

La función `centinela.fecha_corte()` del kit no es el reloj de la aplicación: la inicialización corrige sus permisos, pero no la convierte en una lectura de `centinela_app.estado`. Los adaptadores propios aplican filtros de fecha. Las vistas originales y los atributos que son foto final requieren las cautelas de [datos y políticas](datos-y-politicas.md).

## Grafo y aprobación

La evidencia inicial llega a los agentes sin nombres personales. Churn permite seleccionar consultas adicionales dentro de un catálogo; no hay SQL libre. Analista y Estratega usan el modelo definido en `MODELO_RAZONAR`. El verificador comprueba cifras contra la evidencia, con un intento de corrección antes de declarar insuficiencia. Esa comprobación numérica no demuestra causalidad.

JEV evalúa la propuesta y extractos de política; si no está disponible, se intenta el respaldo Claude definido en `MODELO_RAPIDO`. Los nombres y estimaciones de costo son constantes del código, no descubrimiento dinámico ni certificación de precios vigentes del proveedor. Las puntuaciones no sustituyen los guardrails ni la decisión humana.

El grafo se pausa antes de ejecutar. En los tres escenarios con fuente, la aprobación verifica versión del paquete, fecha, huella de datos, parámetros y rol declarado. Editar una propuesta comercial cambia su versión y requiere aprobarla después. El Ejecutor genera tareas/borradores con idempotencia por alerta, acción y versión para planes con pasos. Un rechazo se conserva como contexto para otros análisis; no reentrena un modelo.

## Persistencia y límites operativos

- Sin `APP_DATABASE_URL`: estado y checkpoints en memoria; tareas con `BackgroundTasks`. Reiniciar el proceso pierde ese estado.
- Con `APP_DATABASE_URL`: estado de aplicación, trabajos y auditoría en `centinela_app`; checkpoints LangGraph en Postgres. Un hilo de la API procesa trabajos con reintentos y reserva temporal.
- Reiniciar la simulación archiva el estado previo y conserva auditoría en modo persistente. No equivale a borrar el volumen de Postgres.
- `centinela_ro` solo lee vistas analíticas; `centinela_app` escribe el estado de aplicación. Las migraciones usan otra conexión.
- La bitácora encadena huellas y permite verificar integridad; no es garantía de inmutabilidad frente a un administrador de la base. SSE usa suscriptores del proceso y no proporciona un bus entre réplicas.
- Los roles y usuarios llegan en la petición. No hay autenticación empresarial que certifique esa identidad; el despliegue actual es de demostración.

La memoria de rechazos, el seguimiento de churn y las simulaciones ML son mecanismos diferentes. El seguimiento observa recompra, venta y margen a 7/30/60 días, con horizontes fuera del dataset no observables y sin atribuir causalidad. [Estado y pendientes](estado-y-pendientes.md) detalla las piezas restantes.
