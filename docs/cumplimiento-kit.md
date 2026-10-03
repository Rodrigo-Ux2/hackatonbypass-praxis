# Cumplimiento del kit

Revisión del 2026-10-03 en `feat/churn-e2e`. Esta matriz distingue requisitos del reto, referencias del kit y decisiones de diseño de la demo. El [reto original](<../Hackathon By Paseo.pptx.md>) y el kit local (`README.md`, `datos/metricas.yaml`, `datos/sql/03_capa_semantica.sql`, políticas PDF) son las fuentes; los diagramas anteriores no amplían el MVP obligatorio.

## Matriz de trazabilidad

| Clase y requisito | Fuente | Implementación | Prueba o evidencia | Pendiente / límite |
|---|---|---|---|---|
| Obligatorio: tres escenarios automáticos | Reto, MVP | Vigía churn, descuentos, margen y quiebre en evaluar/avanzar; Vigía SQL de cartera al avanzar | `test_retencion.py`, `test_descuentos.py`, `test_margen.py`, `test_quiebre.py`, `test_cumplimiento_kit.py`, `test_vigia_db.py` | Los cinco escenarios anunciados tienen detector |
| Referencia oficial: ≥10 pedidos no cancelados y ausencia >3 intervalos | `metricas.yaml`, `v_actividad_cliente` | `Snapshot.actividad`, comparación entera equivalente antes de redondear | Límites 30/31 días, pedidos del mismo día, historia insuficiente; [evaluación multisemilla](evaluacion-kit.json) | No confirma abandono |
| Referencia oficial: vencido >15 días, saldo >cupo o deterioro >50% | `metricas.yaml`, FIN-POL-004 | En vivo: Vigía SQL `vigia/mora.py` y `vigia/cartera.py` (tendencia, tramo, sobrecupo, concentración). Fuera de línea: `datos/mora.py`, `vigia/mora_snapshot.py`; OR entre reglas | Límites de mora e historia en `test_cumplimiento_kit.py`; Vigía y verificación de resultado en `test_vigia_db.py`; [replay del kit y semillas 7/17/29/123](escenarios/mora/evaluacion-kit.json): tendencia solo en el cliente sembrado y saldos idénticos a `v_cartera_cliente` | Promedio por pago observado; no incorpora impagos al promedio |
| Referencia oficial: descuentos y medidas por vendedor/semana | COM-POL-002 | Control determinista, beneficio contextual y recuperación vectorial del módulo descuentos | `test_descuentos.py`, `test_vectores_politicas.py` | Validación del índice real pgvector pendiente en este entorno |
| Referencia oficial: cobertura < mínimo por clase, crítico < 5 días con pedidos pendientes, orden retrasada | `metricas.yaml` (`cobertura_dias`), `v_cobertura_inventario`, OPE-POL-007 | `datos/quiebre.py`, `vigia/quiebre.py`, `agentes/quiebre.py`: proyección LightGBM, opciones de proveedor con riesgo-beneficio, JEV por opción | `test_quiebre.py`; [replay del kit](escenarios/quiebre/evaluacion-kit.json) | Costo de proveedor alterno estimado; probabilidades de JEV no calibradas |
| Referencia oficial: margen (caída >3 puntos o bajo el mínimo), revisión de precio por alza >5% en 10 días hábiles, no vender bajo costo | `metricas.yaml`, OPE-POL-007, COM-POL-002 | `datos/margen.py`, `vigia/margen.py`, `agentes/margen.py`: una alerta por causa, puente contable, precios propuestos con piso de margen | `test_margen.py`; [replay del kit](escenarios/margen/evaluacion-kit.json) y semilla 123 del generador | Puente contable no causal; recuperación a volumen constante con banda de elasticidad declarada |
| Obligatorio: investigación y evidencia | Reto | Consultas acotadas, anexo con entidad/corte, verificador de celda/unidad | Grafo, verificador y regresión de fechas serializables | Verificación numérica no acredita causalidad ni comprensión semántica completa |
| Obligatorio: propuestas y decisión humana | Reto | 1–3 alternativas; composición determinista; pausa humana | Grafo y plan combinado con aprobación y tareas | Sin resultados causales para estimar probabilidades o beneficios |
| Diseño: oferta concreta y autoridades separadas | Políticas + plan de la rama | Precio/costo al corte, SKU/cantidad, margen, descuento, stock, contado/crédito, autorizaciones explícitas | Oferta con excepción comercial, nueva versión y rechazo de aprobación obsoleta | Foto final de cupo; stock no reservado; venta bajo costo no habilitada |
| Diseño: editar implica nueva aprobación | Plan de la rama | Parámetros guardados, versión y actor; no acepta modificaciones dentro de aprobar | `test_retencion.py`, `test_cumplimiento_kit.py` | Identidad declarada, no autenticada |
| Diseño: ejecución sandbox, tareas y cierre | Plan de la rama | Artefactos idempotentes, dependencias, fecha/resultado por tarea; cierre con motivo/evidencia | Plan combinado, recurrencia mora, cierre por recompra | No hay conectores de escritura ERP/CRM |
| Diseño: seguimiento 7/30/60 días | Plan de la rama | Desde el primer contacto registrado; ventas, margen y recompra | Horizonte fuera del dataset devuelve `no_observable`, importes nulos | Una recompra cierra ausencia, no demuestra recuperación sostenida |
| Obligatorio: chat | Reto | `POST /chat` SSE, `/chat` en interfaz, contexto opcional y consultas adjuntas | Preguntas con fuente, fechas futuras, inyección y fuera de catálogo | Cada pregunta es independiente; modo local acotado cuando no hay modelo |
| Obligatorio: bitácora | Reto | Decisiones, modelos, consultas, ejecución y tareas en cadena de huellas | Tests de API/almacén/PostgreSQL | No equivale a auditoría certificada o inviolable ante administradores |
| Diseño: configuración mínima | Plan de la rama | `/config`: perfil oficial, reglas, responsables, autonomía `Propone` | API y build frontend | Umbrales oficiales no editables; experimentos separados |
| Diseño: persistencia y concurrencia | Plan de la rama | Cola con lease; checkpoints PostgreSQL; transacciones cortas alrededor de llamadas al modelo | `test_persistencia_flujo_db.py`: reinicio en pausa, decisión en cola, lease vencido, rollback, conservación de auditoría | Pruebas con instancias nuevas y conexiones reales; no certifican alta disponibilidad |
| Ampliación: cohortes, deterioro parcial y ML | Diseño del equipo | Digest exploratorio, pricing e inventario separados | Sus suites y evaluaciones propias | Calibración y precisión comercial pendientes |

## Regla de churn y alternativa futura

El intervalo oficial es `(última fecha − primera fecha) / (número de pedidos − 1)`. Los pedidos distintos del mismo día cuentan como pedidos, incluidos sus intervalos cero. Con menos de diez pedidos o todas las compras en un solo día no existe historia suficiente. La comparación se implementa como `ausencia × (n−1) > 3 × duración`, evitando redondeo y errores de coma flotante en la frontera. Regularidad y exposición priorizan: ningún incumplimiento oficial se elimina por CV alto o ausente.

La variante por días distintos reduce sensibilidad a pedidos fraccionados, pero **no es la regla oficial**. Se conserva como métrica descriptiva. Adoptarla requiere contrastar ambas definiciones en varios cortes, segmentos y semillas; revisar pedidos legítimos del mismo día, medir alertas añadidas/omitidas y validarlas con responsables comerciales antes de cambiar el perfil evaluado. Deterioro parcial y cohortes son señales exploratorias separadas.

## Validación ejecutada

- Suite sin inventario: **197 aprobadas, 12 omitidas**. Las omisiones corresponden a integraciones optativas; no se cuentan como éxitos.
- PostgreSQL 18 local aislado: **4 pruebas de consultas** con el kit y rol de lectura; **2 pruebas de persistencia** con bases desechables y checkpointer real.
- Frontend: generación de tipos, `typecheck`, `lint` y `build` aprobados.
- Navegador Edge automatizado: configuración, edición, versión nueva, aprobación, artefactos, resultado de tarea y chat SSE con rechazo de instrucciones de escritura. Vista móvil de 390 px verificada sin desbordamiento; el dato de prueba y los modelos eran simulados.
- [Evaluación](evaluacion-kit.json): cortes 2026-06-30, 2026-08-31 y 2026-09-30; kit oficial y semillas 17/29 en directorios temporales aislados. Las etiquetas del generador se leen después de la detección para medir por separado hallazgo del escenario sembrado. Su sección de mora mide el detector de snapshot, que ya no corre en la API; la del Vigía SQL está en el [replay de mora](escenarios/mora/evaluacion-kit.json).
- No se midió precisión comercial: faltan etiquetas revisadas de clientes reales y resultados de intervención. No se informa un porcentaje de avance ni de recuperación estimada.

La suite completa se intentó y quedó bloqueada al importar LightGBM: Windows Application Control rechazó su DLL (`WinError 4551`). No se cambió la política del equipo. Las pruebas de inventario quedan pendientes en un entorno compatible. No había claves `ANTHROPIC_API_KEY` ni `TYPESAFE_API_KEY` configuradas: la validación identificada con proveedores reales queda pendiente; los dobles no la sustituyen. Docker Desktop no estaba disponible; se usó PostgreSQL local y no se certificó Compose de extremo a extremo.

## Reproducción y demo

Desde `backend`:

```powershell
uv run pytest -q
uv run python -m herramientas.evaluar_kit --kit ../data/Kit_Equipos --semillas 17 29 --salida ../docs/evaluacion-kit.json
# Solo en una instancia de pruebas que permita crear bases desechables:
$env:TEST_APP_ADMIN_URL = 'postgresql://usuario@localhost:5432/postgres'
uv run pytest tests/test_persistencia_flujo_db.py -q
```

Si Windows bloquea la DLL, ejecute el resto con `--ignore=tests/test_inventario.py`; indique expresamente la exclusión en el resultado. Para evitar colisiones con directorios temporales ajenos, puede usar `--basetemp=.pytest-local-revision` (pytest limpia esa carpeta: debe ser exclusiva de pruebas).

La [demo de cinco minutos](demo-cinco-minutos.md) y la [matriz de autoridad](autoridad-y-planes-demo.md) completan la explicación para el jurado. Producción requiere validar con la organización delegaciones, excepciones, separación de funciones, responsables, integraciones y criterios económicos. La memoria de rechazos y los resultados observados son registros/contexto, no reentrenamiento ni aprendizaje causal.
