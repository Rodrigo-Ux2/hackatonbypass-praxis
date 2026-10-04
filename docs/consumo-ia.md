# Registro de consumo de IA

La sección `/consumo-ia` del frontend usa `GET /consumo-ia`. El endpoint devuelve dos proveedores, Claude y JEV, con llamadas, tokens de entrada/salida, costo estimado en USD y desglose por modelo.

Los adaptadores registran el uso antes de validar el contenido de la respuesta. Una respuesta con rechazo, truncamiento o esquema JEV inválido conserva su consumo; un error de transporte sin `usage` no permite conocer lo facturado. Los reintentos HTTP que no traen respuesta no añaden un registro ficticio. Los modelos reales devueltos por el proveedor determinan el desglose, incluido el respaldo de Claude.

El evento `consumo_ia` se escribe en una transacción de `Almacen` y se publica por SSE. Se incluyen las llamadas del orquestador, del selector del chat y de la redacción de informes. Los eventos de trazas y los costos acumulados de los informes no se suman otra vez.

## Tarifas y alcance

Se usan las tarifas configuradas que ya estaban en `agentes/modelos.py` y `agentes/jev.py`. Son estimaciones, no una consulta a facturación. Un modelo desconocido, o tokens de caché de Claude sin tarifa configurada, incrementa `llamadas_sin_tarifa`; sus tokens se conservan y el costo conocido se muestra como parcial. La pantalla usa USD sin convertirlo a COP y mantiene la precisión de los importes pequeños.

El historial comienza al activar esta instrumentación. No se atribuye gasto de ejecuciones anteriores a proveedores sin evidencia. Los tiempos `desde` y `hasta` son los de la bitácora, no fechas simuladas.

La persistencia sigue la de `Almacen`: PostgreSQL conserva los eventos en su auditoría; el modo en memoria se reinicia al reiniciar la API o la simulación. No se guardan prompts ni credenciales en los eventos de uso.

## Validación

`tests/test_consumo.py` cubre registro ante rechazo de Claude, uso de caché o modelo desconocido, reintentos JEV, respuestas inválidas con tokens, agregación sin doble conteo, precisión de importes pequeños y contrato HTTP vacío/con datos.
