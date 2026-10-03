# Cómo agregar un escenario a los agentes

El grafo de `backend/agentes/grafo.py` no conoce ningún escenario: trabaja con el registro de `backend/agentes/escenarios.py`. Agregar un tipo de alerta es completar cuatro piezas y registrarlas; no se tocan nodos ni aristas.

## 1. Consultas con nombre (Datos)

En `backend/agentes/consultas.py`, una función por escenario que recibe la conexión, la entidad y la fecha de corte, y devuelve la lista de consultas registradas usando `ejecutar`. Reglas:

- SQL fijo con parámetros (`%(nombre)s`), nunca texto armado con datos.
- Solo vistas `v_*` del schema `centinela`; si hace falta una vista nueva, va en `infra/db/` con su `GRANT SELECT ... TO centinela_ro`.
- La fecha de corte entra como parámetro y filtra todo lo que tenga fecha: ninguna fila posterior al día simulado.
- Nada de nombres de personas o clientes en las columnas.
- Una prueba con marcador `db` que compare contra cifras ya verificadas del dataset.

## 2. Acciones permitidas e impacto (Negocio/PM)

Un catálogo como el de `backend/agentes/acciones.py`: qué acciones permite la política para cada situación, quién es responsable, qué regla las habilita y con qué fórmula se calcula su impacto a partir de las consultas. El impacto lo calcula Python. Máximo tres alternativas, la más pertinente primero. Pruebas de las fronteras de cada regla.

## 3. Políticas

Extractos de la política aplicable en `backend/agentes/politicas.py`, copiados del PDF del kit sin cambiar cifras. Se entregan al modelo como datos delimitados. Cuando llegue el RAG con pgvector, este paso se reemplaza por la búsqueda.

## 4. Registro

Una entrada en `ESCENARIOS` con el tipo de alerta, una frase de contexto para los agentes, los extractos, la función de consultas y la función de alternativas.

## 5. Ejecutor (opcional)

Si una acción nueva necesita un borrador distinto a una tarea (correo, condición comercial, orden de compra en borrador), agregarlo en `backend/agentes/ejecutor.py`. Las acciones sin borrador específico generan una tarea para el responsable.

## 6. Verificación

- Pruebas del grafo con el Claude falso de `backend/tests/falsos.py` y respuestas cuyas cifras salgan de las consultas del escenario.
- Un recorrido real con `backend/herramientas/probar_analisis.py` y la alerta del escenario, revisando el costo impreso.
