# Consultas, política y trazabilidad de mora

Revisión del 2026-10-03. Véase también [datos y políticas generales](../../datos-y-politicas.md).

## Fuente de verdad

El kit aporta `facturas`, `pagos` y `clientes`. `infra/db/02_vistas_agentes.sql` publica `v_facturas`, `v_pagos` y `v_clientes_credito` sin nombres personales. `backend/agentes/consultas.py` ejecuta SQL fijo y parametrizado con `cliente_id` y `corte`; el modelo no construye SQL. Las reglas financieras vigentes desde 2026-01-01 se extraen de `Kit_Equipos/politicas/Politica_Credito_y_Cartera.pdf` y se representan en `backend/agentes/politicas.py` como FIN-POL-004.

| Consulta | Cómo calcula y para qué sirve | Precaución |
|---|---|---|
| `tendencia_dias_pago` | Media por mes de factura de días entre factura y pagos observados hasta el corte, con conteo de facturas pagadas | `JOIN` con pagos; facturas aún abiertas no entran y varios pagos de una factura pueden generar varias filas. No es un modelo de predicción. |
| `antiguedad_cartera` | Resta pagos acumulados por factura al corte, conserva saldos positivos y agrupa en al día, 1–15, 16–30, 31–60 y más de 60 días | Un saldo pertenece a un tramo según su vencimiento al corte, no según una fecha futura. |
| `exposicion_cliente` | Suma saldo abierto y vencido, compara con cupo, calcula días de la factura abierta más atrasada y porcentaje del vencido total | El porcentaje usa el vencido total de la cartera visible al corte. El cupo es atributo del catálogo, sin historial de revisiones. |

FIN-POL-004 sección 5 describe alerta temprana por aumento superior a 50% frente al histórico **o** concentración superior a 10% del vencido; sus extractos están en `backend/agentes/politicas.py`. La alerta `A-0001` es un ejemplo precargado con esos umbrales. No existe todavía una función que aplique sistemáticamente esas reglas a todos los clientes y cree alertas nuevas: no se debe presentar ese umbral como Vigía operativo de mora.

## Acciones permitidas

`backend/agentes/acciones.py` selecciona el tramo más alto con saldo, puede agregar revisión de cupo cuando el abierto lo supera y ofrece como máximo tres alternativas. FIN-POL-004 define:

| Antigüedad / condición | Acción | Responsable |
|---|---|---|
| 1–15 días vencido | Recordatorio por escrito con copia al vendedor | Analista de cartera |
| 16–30 días | Llamada y acuerdo de pago registrado; avisar al vendedor | Analista de cartera y vendedor |
| 31–60 días | Pedidos nuevos solo de contado | Jefe de cartera |
| Más de 60 días | Bloqueo de despachos y escalamiento | Dirección Financiera |
| Saldo abierto sobre cupo | Revisar cupo; ningún pedido debe rebasarlo sin aprobación financiera | Dirección Financiera |

El `impacto_esperado.monto_cop` que produce el catálogo representa el **saldo del tramo** o el **exceso de cupo**. Es importe expuesto, no estimación de cuánto cobrará la acción. La aprobación humana crea artefactos de sandbox; una revisión de cupo no otorga por sí misma una excepción.

## Ejemplo verificable: C0496

Al corte 2026-09-30, `backend/tests/test_consultas_db.py` fija los siguientes valores de referencia. Requiere Postgres con el kit cargado para ejecutarse; el mismo expediente precargado se encuentra en `backend/plataforma/datos_ejemplo.json`.

| Medida | Valor |
|---|---:|
| Días de pago del mes de octubre 2025 | 29,9 |
| Días de pago del mes de julio 2026 | 65,9 |
| Saldo vencido | $48.647.744 COP |
| Porcentaje del vencido total | 14,1% |
| Saldo abierto | $89.461.493 COP |
| Cupo | $79.000.000 COP |
| Saldo abierto en tramo 31–60 días | $13.929.947 COP |
| Días de atraso máximo en factura abierta | 34 |

La referencia SQL de octubre es 29,9 días; el JSON de muestra conserva 29,8. La documentación no corrige esa diferencia en los datos: falta conciliarlos o regenerar la muestra contra la misma consulta. Una prueba omitida por falta de conexión tampoco verifica el valor en esa ejecución.

En el paquete de ejemplo se propone pasar nuevos pedidos a contado, junto con alternativas de gestión. El hecho medido es el deterioro del pago y su saldo; los motivos del cliente permanecen desconocidos. Si el mismo cliente figura en churn, cada expediente conserva su propio estado, responsables y aprobación.

## Cómo probar

```powershell
cd backend
uv run pytest tests/test_consultas.py tests/test_consultas_db.py tests/test_acciones.py tests/test_grafo.py
```

Las pruebas `db` se omiten si falta `DATABASE_URL` o la conexión a Postgres. El script `herramientas/probar_analisis.py` consume tokens y presupone A-0001 en su almacén. Configurar la base y `ANTHROPIC_API_KEY` no basta: con fuente configurada la API no carga ejemplos. No hay sembrador de mora ni endpoint para crear ese expediente; el recorrido actual exige un almacén de prueba preparado o una alerta existente. Consulta [operación](../../operacion-y-validacion.md) para distinguir los modos. El verificador impide que las cifras escritas por el modelo se aparten de las consultas; si no obtiene evidencia suficiente, el flujo termina con ese estado en lugar de inventar una cifra.
