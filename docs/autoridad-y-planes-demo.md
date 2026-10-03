# Autoridad y planes de demostración

`gerencia` representa al **CFO simulado**. La interfaz firma como `cfo.demo`. Usuario y rol llegan declarados en la solicitud: no constituyen autenticación empresarial. No se ha validado una estructura organizacional real ni límites monetarios adicionales.

## Matriz de permisos

| Personaje o autoridad | Alcance en esta demo | Límite |
|---|---|---|
| CFO simulado (`gerencia`) | Aprobar, editar o rechazar planes; registrar resultados y cierre | Solo sandbox; no concede excepciones implícitas |
| Comercial (`comercial`) | Planes de churn y cierre comercial; tareas de su ámbito | No modifica crédito ni levanta mora |
| Cartera (`cartera`) | Planes y cierre de mora; tareas de su ámbito | No concede un cupo nuevo al aprobar el plan |
| Compras (`compras`) | Registrar tareas asignadas a Compras | No aprueba planes comerciales o financieros |
| Gerencia Comercial (`gerencia_comercial`) | Autorización simulada explícita de descuento dentro del máximo especial de COM-POL-002 | Registro separado con usuario y motivo; sigue exigiendo margen y stock |
| Dirección Financiera (`direccion_financiera`) | Autorización simulada expresa cuando saldo + oferta con IVA excede cupo | No levanta bloqueos por mora ni sustituye las condiciones de contado |
| Gerencia General | Conserva la atribución específica de ventas bajo costo indicada por política | Esa excepción no está implementada; se bloquea la oferta |

Las atribuciones de las últimas tres autoridades provienen de las políticas del kit. La agrupación de decisiones rutinarias bajo un CFO simulado y los nombres de usuarios son decisiones de diseño de la demo. No prueban delegaciones reales. No hay mensajes enviados a clientes, reservas de stock, cambios de crédito ni pedidos reales.

## Ejemplos de planes combinados

El Estratega selecciona entre una y tres alternativas. Cada una puede contener varias acciones del catálogo, con pasos y dependencias controlados por código. Los importes los calcula Python/SQL; el modelo no inventa herramientas ni permisos.

1. **Ausencia sin causa conocida:** contacto diagnóstico → registrar motivo/evidencia faltante → confirmar productos, cantidades y condiciones → simular oferta. Margen y caja sin beneficio cuantificado; requiere tiempo comercial.
2. **Ausencia con mora:** diagnóstico → coordinación con Cartera → contacto sujeto a sus restricciones → revisión comercial. El expediente de mora conserva su propia decisión; no se desbloquea crédito desde churn.
3. **Ausencia con baja cobertura:** diagnóstico → revisión con Compras → confirmar disponibilidad → preparar una oferta concreta, si existen SKU, cantidades y condiciones. El stock observado no garantiza entrega y no se reserva.

Una oferta usa precios y costos vigentes observados, calcula venta neta, margen e importe con IVA y valida descuento, margen mínimo, existencia y crédito. El CFO debe registrar por separado cualquier autoridad de excepción admitida. Faltantes de datos o incumplimientos bloquean la oferta; obtener datos es un paso previo, no una cotización ficticia.

## Versiones, aprobación y resultados

- Guardar una nota/plazo o añadir/reemplazar la oferta crea una nueva versión. La interfaz muestra lo guardado y exige aprobar esa versión.
- `aprobar` no acepta parámetros distintos de los guardados. Cambios de fecha, datos o versión invalidan la aprobación. Editar nunca crea artefactos.
- La ejecución guarda versión, actor, parámetros y artefactos. Repetirla no los duplica. Una tarea dependiente requiere que los pasos previos estén realizados en orden cronológico.
- Aprobar, preparar un borrador y realizar un contacto son hechos diferentes. El seguimiento comienza con un contacto registrado, no con la firma.
- Se observan recompra, ventas y margen a 7/30/60 días. Fuera del dataset el horizonte es `no_observable`, sin convertir ausencia de observación en cero.
- Recompra cierra la ausencia, sin demostrar recuperación sostenida o efecto de la intervención. El deterioro parcial requiere cierre revisado con motivo y consulta actual de la entidad.

La bitácora conserva decisiones y resultados observados. La memoria de rechazo da contexto a análisis posteriores; no reentrena modelos ni aprende efectos causales. La revisión humana sigue siendo necesaria aunque el decisor asigne confianza alta.

## Decisiones pendientes para una organización real

Validar delegaciones por tipo de decisión y excepción, responsables nominales, separación de funciones, autenticación, integración con ERP/CRM, criterios económicos y límites monetarios. También deben definirse reservas, entrega, trazabilidad de contactos, tratamiento de datos y evaluación de intervenciones. Ninguna de estas decisiones se presume validada por el kit.
