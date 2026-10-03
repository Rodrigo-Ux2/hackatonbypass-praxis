# Políticas listas para consumo

Los tres JSONL de `Vectorizable/` son la fuente documental del software. Contienen **43 fragmentos**:
16 de FIN-POL-004, 11 de COM-POL-002 y 16 de OPE-POL-007. Los PDF originales están en `Originals/`.
`politicas_combinadas.jsonl` es una copia de referencia; el cargador la excluye para no duplicar ni
mezclar contenido si queda desactualizada. Mantén los cambios en los archivos individuales.

| Módulo | Fragmentos vigentes en la versión 3 | Consumo |
|---|---:|---|
| `mora` | 16 | FIN-POL-004: agentes, verificación y paquete de decisión |
| `descuentos` | 11 | COM-POL-002: consulta de reglas y topes por segmento; no crea un detector |
| `inventario` | 8 | Objetivo, cobertura y proveedores de OPE-POL-007; el plan usa las coberturas del JSONL |
| `pricing` | 20 | COM-POL-002 y objetivo/precios/márgenes de OPE-POL-007; el simulador usa el margen documental |
| `churn` | 43 | Contexto transversal para los agentes de retención |

Las reglas documentales no habilitan acciones externas. El catálogo de acciones permitidas y la
aprobación humana siguen en sus módulos. El catálogo de pricing incluye las reglas comerciales,
pero su simulación de precio no implementa un flujo de aprobación de descuentos.

## Desde Python

Ejecuta desde `backend/`:

```python
from datetime import date
from conocimiento.catalogo import politicas_para, coberturas, margen_minimo, topes_descuento

corte = date(2026, 9, 30)
fragmentos = politicas_para('mora', corte)
cobertura = coberturas(corte)  # {'A': 10, 'B': 7, 'C': 5}
margen = margen_minimo('Hogar', corte)  # 25 (porcentaje, no fracción)
topes = topes_descuento('Mayoristas', corte)
```

Cada fragmento conserva texto, ID, versión, vigencia, sección, metadatos, página y fuente. Expone
también `modulos`, `huella`, `fuente_ruta` y `texto_embedding`. `fuente_ruta` resuelve los nombres de
PDF con sufijo `(1)` que aparecen en algunos JSONL a los archivos presentes en `Originals/`, sin
modificar la referencia recibida. La huella SHA-256 cubre el registro normalizado completo, incluidos
los metadatos; no es la huella del PDF binario. Los paquetes de agentes usan esa huella del fragmento
en el campo existente `documento_hash`.

Se elige la última versión de cada **documento completo** vigente al corte. Una regla eliminada en
una versión nueva no se recupera desde la anterior. Las versiones deben crecer con fechas de vigencia
no decrecientes y cada versión nueva debe contener todo el documento, no solo sus cambios.
Un duplicado idéntico se deduplica; uno contradictorio, una fecha inconsistente o una regla numérica
inválida produce un error. No hay sustitución silenciosa por textos incrustados en código.

Antes del **2026-01-01**, la consulta devuelve una lista vacía. Las operaciones que requieren una
regla numérica vigente fallan explícitamente. Inventario mantiene su fórmula de planificación con
demanda futura, usando los días ABC documentados; no confunde esa fórmula con la cobertura histórica
de los últimos 30 días. Pricing aplica el mayor mínimo entre el documento y `ref_margen_minimo_linea`,
e informa diferencias en `advertencias`.

## Desde la API

```text
GET /politicas?modulo=inventario&corte=2026-09-30
```

`modulo` y `corte` son obligatorios. La respuesta es una lista de fragmentos; un módulo inválido
produce 422 y un catálogo ausente o inválido produce 503. El endpoint está descrito en `/docs`.

## Validación y exportación

```powershell
Set-Location backend
uv run python -m herramientas.politicas validar
uv run python -m herramientas.politicas exportar --modulo pricing --corte 2026-09-30 --salida ../knowledge/Preparado/pricing.jsonl
```

La exportación escribe un JSONL con texto y metadatos listos para un generador de embeddings.
Para exportar los cinco módulos:

```powershell
foreach ($modulo in 'mora', 'descuentos', 'inventario', 'pricing', 'churn') {
    uv run python -m herramientas.politicas exportar --modulo $modulo --corte 2026-09-30 --salida "../knowledge/Preparado/$modulo.jsonl"
}
```

`Preparado/` es una salida regenerable excluida de Git. No escribas exportaciones dentro de
`Vectorizable/`: contienen campos derivados y no reemplazan sus fuentes. El CLI rechaza esa ruta.

**No se generan embeddings ni se indexa pgvector con esta integración.** El consumo por módulo y
vigencia funciona directamente sobre los JSONL, sin API keys ni base de datos. `texto_embedding` es
el texto de entrada preparado para una futura integración vectorial, no un vector numérico.

## Ejecución local y Docker

En local se encuentra `knowledge/Vectorizable` a partir de la ubicación del código, sin depender
del directorio de trabajo. `POLITICAS_DIR` permite indicar otro directorio con el catálogo completo.
Docker Compose monta `./knowledge` en `/knowledge` en modo lectura y configura la ruta del servicio
API. Para ejecutar la imagen fuera de Compose, monta también ese directorio y configura
`POLITICAS_DIR=/knowledge/Vectorizable`.

Después de editar políticas, valida y reinicia la API: los agentes conservan su catálogo desde el
arranque para mantener estable el contexto. No edites el catálogo mientras hay análisis en curso.
