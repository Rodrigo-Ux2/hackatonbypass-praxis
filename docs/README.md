# Documentación de Centinela

Índice de la documentación técnica y funcional. El [README principal](../README.md) explica qué es Centinela y cómo ponerlo en marcha; aquí está el detalle, ordenado en cinco partes.

| Parte | Qué encuentras | Empieza por |
|---|---|---|
| [Arquitectura](arquitectura/README.md) | Lo que comparten todos los módulos: datos, agentes, plataforma, IA y contratos | [Visión general](arquitectura/README.md) |
| [Módulos](modulos/README.md) | Cada problema de negocio: reglas, evidencia, decisiones, resultados en el kit y límites | [Mapa de módulos](modulos/README.md) |
| Operación | Configurar, desplegar, entrenar, probar y diagnosticar | [Configuración](operacion/configuracion.md) |
| [Guías](guias/agregar-un-modulo.md) | Cómo extender el sistema | [Agregar un módulo](guias/agregar-un-modulo.md) |
| [Reto](reto/README.md) | Material del hackatón, cumplimiento del kit y demo | [Cumplimiento](reto/cumplimiento-kit.md) |

## Arquitectura compartida

| Documento | Contenido |
|---|---|
| [Visión general](arquitectura/README.md) | Capas, flujo de una alerta, estados, mapa del código y decisiones de diseño |
| [Datos y corte](arquitectura/datos-y-corte.md) | Fuentes, modos PostgreSQL y CSV, fecha de corte, calidad de datos y significado de las cifras |
| [Agentes y decisiones](arquitectura/agentes-y-decisiones.md) | Grafo, roles, verificador, decisor, memoria de decisiones, aprobación, ejecución y seguimiento |
| [Plataforma](arquitectura/plataforma.md) | API, estado, persistencia, cola de trabajos, eventos en vivo y bitácora |
| [IA y consumo](arquitectura/ia-y-consumo.md) | Modelos de Claude y JEV, clientes, tarifas y panel de consumo |
| [Roles y autoridad](arquitectura/roles-y-autoridad.md) | Quién decide qué, planes combinados, versiones y límites de la autoridad |
| [Contratos y API](arquitectura/contratos-y-api.md) | Contratos Pydantic, endpoints, estados, errores y eventos |
| [Políticas](../knowledge/README.md) | Catálogo JSONL, vigencias, exportación y búsqueda vectorial |
| [Frontend](../frontend/README.md) | Pantallas, conexión con la API, pruebas de interfaz y diseño |

## Módulos

| Módulo | Guía |
|---|---|
| Fuga de clientes (churn) | [Guía](modulos/churn/README.md) · [datos y reglas](modulos/churn/datos-y-reglas.md) · [alcance y límites](modulos/churn/alcance-y-limitaciones.md) |
| Mora y cartera | [Guía](modulos/cartera/README.md) · [consultas y política](modulos/cartera/consultas-y-politica.md) |
| Descuentos | [Guía](modulos/descuentos/README.md) |
| Ventas bajo costo | [Guía](modulos/ventas-bajo-costo/README.md) |
| Erosión del margen | [Guía](modulos/margen/README.md) |
| Quiebre de stock | [Guía](modulos/quiebre/README.md) |
| Pricing | [Guía](modulos/pricing/README.md) |
| Inventario | [Guía](modulos/inventario/README.md) |
| Asistente | [Guía](modulos/asistente/README.md) |
| Precios (módulo independiente) | [Guía](modulos/precios-independiente/README.md) |

## Operación

| Documento | Contenido |
|---|---|
| [Configuración](operacion/configuracion.md) | Todas las variables de entorno, agrupadas, con su efecto si faltan |
| [Docker](operacion/docker.md) | Servicios de Compose, scripts de base de datos, volúmenes y actualización |
| [Desarrollo local](operacion/desarrollo-local.md) | API y frontend en la máquina, con base de Compose, base existente o CSV |
| [Modelos y artefactos](operacion/modelos-y-artefactos.md) | Entrenar pricing e inventario y preparar los embeddings de políticas |
| [Corte y replay](operacion/corte-y-replay.md) | Fecha de corte, «Revisar datos» y cómo reproducir fechas pasadas |
| [Pruebas](operacion/pruebas.md) | Pruebas del backend y del frontend, evaluaciones con el kit |
| [Diagnóstico](operacion/diagnostico.md) | Síntomas habituales y cómo resolverlos |

## Estado y antecedentes

- [Estado y pendientes](estado-y-pendientes.md): cobertura actual, trabajo pendiente y límites conocidos.
- [Histórico](historico/README.md): diseños y registros de integración anteriores, conservados como antecedente.

## Cómo mantener esta documentación

- Al cambiar un módulo, actualiza su guía en `modulos/` y, si cambia algo compartido, el documento de `arquitectura/` correspondiente.
- Los esquemas completos viven en Pydantic y OpenAPI. Aquí se describe el comportamiento; no copies esquemas a Markdown.
- Los resultados de evaluaciones indican corte, método y origen del informe JSON. Una cifra archivada no se presenta como ejecución nueva.
- Las rutas de código se escriben relativas a la raíz del repositorio (`backend/...`, `frontend/...`).
