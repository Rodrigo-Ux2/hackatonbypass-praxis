# Arquitectura y estado actual

Actualizado el 2026-10-03 a partir de `backend/`, `frontend/` e `infra/db/`. El [plan original](plan-implementacion.md) describe la meta; aquí se describe lo presente en este repositorio.

## Recorrido de una alerta

```mermaid
flowchart LR
    K[Kit CSV / vistas PostgreSQL] --> R[Reloj simulado y consultas al corte]
    R --> V[Vigía de churn]
    R --> E[Consultas con nombre]
    V --> A[Alerta en Bandeja o Digest]
    A --> E
    E --> N[Analista]
    N --> Q[Verificador de cifras]
    Q --> S[Estratega y acciones permitidas]
    S --> D[Decisor y paquete]
    D --> H{Decisión humana}
    H --> X[Ejecutor sandbox]
    X --> B[Bitácora y seguimiento]
```

El Vigía genera alertas de **churn** al evaluar un corte. **Mora** recorre las consultas, el grafo y la decisión desde la alerta de ejemplo `A-0001`; todavía no hay un detector de mora conectado al barrido. Los demás casos del plan aparecen como datos de ejemplo o tipos de contrato, sin flujo completo propio.

## Componentes y responsabilidades

| Capa | Implementación | Qué garantiza / límite |
|---|---|---|
| Datos | `Kit_Equipos/datos` y vistas `v_*` en `infra/db/` | CSV sintético de 2025-10 a 2026-09. El adaptador CSV permite replay; Postgres expone vistas al rol `centinela_ro`. Hay atributos que solo son foto final. |
| Reloj y API | `backend/plataforma/app.py` | Avanza o evalúa una fecha; lista, detalla y permite analizar/decidir. `POST /simulacion/evaluar` vuelve a barrer el día actual. |
| Detección | `backend/vigia/clientes.py` y `backend/datos/churn.py` | Cadencia y deterioro comercial determinísticos. Los umbrales nuevos son exploratorios y van a Digest. |
| Evidencia | `backend/datos/clientes.py`, `backend/agentes/consultas.py`, `backend/agentes/investigacion.py` | Consultas con nombre, corte, parámetros, columnas, filas y huella. Churn usa Snapshot; mora usa SQL parametrizado sobre vistas. |
| Orquestación | `backend/agentes/grafo.py`, `escenarios.py`, `roles.py` | Analista, verificador, Estratega, decisor y pausa. Solo están registrados churn y mora. La generación con modelo necesita credenciales. |
| Decisión y ejecución | `backend/agentes/ejecutor.py`, `backend/plataforma/almacen.py` | Validación de acción y parámetros, aprobación humana, artefactos en sandbox y bitácora encadenada. |
| Persistencia | `backend/plataforma/persistencia.py`, `trabajos.py`, `infra/db/04_plataforma.sql` | Con `APP_DATABASE_URL` guarda estado y trabajos en Postgres; sin él, usa memoria. El checkpointer de LangGraph usa Postgres cuando está configurado. |
| Interfaz | `frontend/src/app`, `frontend/src/componentes` | Bandeja, detalle con evidencia y dictamen, seguimiento comercial y bitácora. Las vistas de Chat y Configuración no están implementadas. |

## Contratos y estados

`backend/contratos/` define `Alerta`, `ConsultaRegistrada`, `DecisionPackage` y la API. `backend/openapi.json` alimenta los tipos de `frontend/src/lib/api-tipos.ts`. Una alerta pasa por nueva → en análisis → propuesta → aprobada/rechazada → ejecutada, o por evidencia insuficiente/error. El detalle reúne las consultas usadas en detección y propuesta. El seguimiento comercial registra observaciones a 7/30/60 días; no atribuye una recompra a la intervención.

La Bandeja reserva el caso comercial de cadencia regular y alto interés; el deterioro parcial se envía a Digest. Un mismo cliente puede tener un expediente de mora y otro de churn. La coincidencia entre ellos es contexto, no causalidad ni permiso para saltar restricciones financieras.

## Lo que ya funciona y lo que falta

| Tema | Estado verificable |
|---|---|
| Forecasting y planificación de inventario | LightGBM global, backtest temporal, compras y reajustes de OC, API `/inventario` y pantalla propia. Lee CSV; independiente del Vigía de quiebres y del análisis JEV de proveedores. [Detalle](escenarios/inventario/README.md). |
| Churn | Detector, evidencia individual y colectiva, consultas adicionales, alternativas diagnósticas y seguimiento implementados. [Detalle](escenarios/churn/README.md). |
| Mora | Alerta y paquete de ejemplo, consultas SQL reales, alternativas por tramo y flujo de agentes implementados. Falta Vigía automático propio. [Detalle](escenarios/mora/README.md). |
| Pricing por alza de costo | Modelo global CatBoost de demanda, optimizador con margen mínimo y `POST /pricing/simular`. Es una simulación sin alerta ni agentes; su confianza es baja por la poca variación histórica de precios. [Detalle](escenarios/pricing/README.md). |
| Otros escenarios del reto | Hay tipos y alertas de ejemplo; faltan detectores y agentes registrados para ellos. |
| Modelos | Grafo y cliente Claude implementados. Pruebas automáticas usan modelos simulados; el recorrido real necesita clave y base. |
| Chat, configuración y evaluación sistemática multisemilla | Propuestos en el plan, pendientes. |
| Integraciones reales | Fuera del MVP; las acciones generan artefactos en sandbox. |

Los títulos y montos deben leerse con su `query_id` o `formula_id`. La confianza declarada para reglas exploratorias no es una probabilidad calibrada. Un resultado «causa desconocida» es válido cuando faltan CRM, motivos de baja o evidencia de intervención.
