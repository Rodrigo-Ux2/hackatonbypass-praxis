"""Renderiza los flujos declarados en flujos.json como SVG, PNG y documentación.

Desde la raíz, Windows: backend/.venv/Scripts/python.exe Diagrams/generar.py
En otros entornos: python Diagrams/generar.py (requiere Pillow).
No importa el backend, consulta datos, entrena modelos ni llama APIs.
"""

from __future__ import annotations

import json
import math
import os
from html import escape
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
WIDTH, MARGIN, GAP = 1680, 72, 66
CARD_W = (WIDTH - 2 * MARGIN - 2 * GAP) // 3
INK, MUTED, BACKGROUND, LINE = "#14283e", "#52657a", "#f3f6fa", "#73879b"
COLORS = {
    "trigger": ("ACTIVADOR", "#435472", "#eef1f7"),
    "data": ("DATOS / CONTEXTO", "#2868a9", "#ebf4ff"),
    "rule": ("PYTHON / SQL", "#167568", "#e9f6f1"),
    "ml": ("MACHINE LEARNING", "#a5660e", "#fff5dc"),
    "llm": ("LLM · CLAUDE", "#7143af", "#f3edff"),
    "jev": ("JEV · TYPESAFE", "#bc4b65", "#fff0f3"),
    "human": ("DECISIÓN HUMANA", "#96613b", "#fff1e6"),
    "output": ("SALIDA / REGISTRO", "#3f6075", "#edf4f8"),
}


def font(size, bold=False):
    candidates = [
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / ("segoeuib.ttf" if bold else "segoeui.ttf"),
        Path("/usr/share/fonts/truetype/dejavu") / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size)
    raise RuntimeError("Instala Segoe UI o DejaVu Sans para conservar la legibilidad de las imágenes.")


FONTS = {(size, bold): font(size, bold) for size in (15, 17, 19, 21, 23, 26, 28, 44) for bold in (False, True)}


def wrap(text, width, size, bold=False):
    result = []
    f = FONTS[size, bold]
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            if f.getlength(word) > width:
                raise ValueError(f"Palabra demasiado ancha: {word!r}")
            candidate = f"{line} {word}".strip()
            if line and f.getlength(candidate) > width:
                result.append(line)
                line = word
            else:
                line = candidate
        result.append(line)
    return result


class Canvas:
    """Las mismas primitivas generan ambas imágenes, sin rasterizadores externos."""

    def __init__(self, height, title, description):
        self.height = height
        self.image = Image.new("RGB", (WIDTH, height), BACKGROUND)
        self.draw = ImageDraw.Draw(self.image)
        self.svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}" role="img" aria-labelledby="title desc">',
            f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>',
            f'<rect width="{WIDTH}" height="{height}" fill="{BACKGROUND}"/>',
        ]

    def rect(self, box, fill, outline=None, radius=0, stroke=1):
        x, y, w, h = box
        self.draw.rounded_rectangle((x, y, x + w, y + h), radius, fill, outline, width=stroke)
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}"'
                        + (f' stroke="{outline}" stroke-width="{stroke}"' if outline else "") + "/>")

    def text(self, x, y, text, size=21, fill=INK, bold=False):
        f = FONTS[size, bold]
        # "lt" coincide con el borde superior de los glifos en Pillow.
        self.draw.text((x, y), text, font=f, fill=fill, anchor="lt")
        ascent = f.getmetrics()[0]
        glyph_top = f.getbbox(text)[1]
        baseline = y + ascent - glyph_top
        weight = "700" if bold else "400"
        self.svg.append(f'<text x="{x}" y="{baseline}" font-family="Segoe UI, DejaVu Sans, sans-serif" '
                        f'font-size="{size}" font-weight="{weight}" fill="{fill}">{escape(text)}</text>')

    def paragraph(self, x, y, text, width, size=21, fill=INK, bold=False, leading=None):
        leading = leading or size + 8
        lines = wrap(text, width, size, bold)
        for i, line in enumerate(lines):
            self.text(x, y + i * leading, line, size, fill, bold)
        return y + len(lines) * leading

    def arrow(self, points, color=LINE, dashed=False):
        if dashed:
            for (x1, y1), (x2, y2) in zip(points, points[1:]):
                distance = math.hypot(x2 - x1, y2 - y1)
                if not distance:
                    continue
                for offset in range(0, math.ceil(distance), 15):
                    a, b = offset / distance, min(offset + 8, distance) / distance
                    self.draw.line((x1 + (x2 - x1) * a, y1 + (y2 - y1) * a,
                                    x1 + (x2 - x1) * b, y1 + (y2 - y1) * b), fill=color, width=3)
        else:
            self.draw.line(points, fill=color, width=3, joint="curve")
        coords = " ".join(f"{x},{y}" for x, y in points)
        dash = ' stroke-dasharray="8 7"' if dashed else ""
        self.svg.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="3"{dash}/>')
        end, previous = points[-1], points[-2]
        dx, dy = end[0] - previous[0], end[1] - previous[1]
        norm = math.hypot(dx, dy)
        ux, uy = dx / norm, dy / norm
        triangle = [end, (end[0] - 12 * ux + 6 * uy, end[1] - 12 * uy - 6 * ux),
                    (end[0] - 12 * ux - 6 * uy, end[1] - 12 * uy + 6 * ux)]
        self.draw.polygon(triangle, fill=color)
        self.svg.append(f'<polygon points="{" ".join(f"{x},{y}" for x, y in triangle)}" fill="{color}"/>')

    def save(self, stem):
        self.image.save(ROOT / f"{stem}.png", optimize=True)
        (ROOT / f"{stem}.svg").write_text("\n".join([*self.svg, "</svg>"]) + "\n", encoding="utf-8")


def render(flow):
    nodes = flow["nodes"]
    rows = math.ceil(len(nodes) / 3)
    prepared = []
    for kind, title, body in nodes:
        title_lines = wrap(title, CARD_W - 94, 26, True)
        body_lines = wrap(body, CARD_W - 48, 21)
        if len(title_lines) > 2 or len(body_lines) > 6:
            raise ValueError(f"Simplifica el texto de {flow['id']}: {title}")
        prepared.append((kind, title_lines, body_lines))
    card_h = max(206, max(75 + len(t) * 33 + len(b) * 28 for _, t, b in prepared))
    row_gap = 74
    graph_start = 246
    positions = []
    for i in range(len(nodes)):
        row, slot = divmod(i, 3)
        column = slot if row % 2 == 0 else 2 - slot
        positions.append((MARGIN + column * (CARD_W + GAP), graph_start + row * (card_h + row_gap)))

    graph_bottom = graph_start + rows * card_h + (rows - 1) * row_gap
    note_lines = wrap(flow["note"], WIDTH - 2 * MARGIN - 44, 21)
    note_h = 36 + len(note_lines) * 29
    explanations = flow["explanation"]
    expl_h = max(214, max(80 + len(wrap(e["short"], CARD_W - 48, 21)) * 29 for e in explanations))
    footer_y = graph_bottom + 36 + note_h + 40
    height = footer_y + expl_h + 104
    c = Canvas(height, flow["title"], flow["subtitle"] + ". " + flow["note"])

    c.rect((0, 0, WIDTH, 10), COLORS[flow.get("accent", "rule")][1])
    c.text(MARGIN, 36, "CENTINELA  /  ARQUITECTURA POR MÓDULO", 17, MUTED, True)
    c.text(MARGIN, 74, flow["title"], 44, INK, True)
    c.paragraph(MARGIN, 135, flow["subtitle"], WIDTH - 2 * MARGIN, 23, MUTED, leading=29)
    for i, (kind, (name, color, pale)) in enumerate(COLORS.items()):
        x = MARGIN + i * 194
        c.rect((x, 194, 12, 12), color, radius=3)
        label = {"trigger": "Activador", "data": "Datos", "rule": "Python / SQL", "ml": "ML local",
                 "llm": "LLM", "jev": "JEV", "human": "Humano", "output": "Salida"}[kind]
        c.text(x + 21, 189, label, 17, MUTED)

    edges = flow.get("edges", [[i, i + 1] for i in range(len(nodes) - 1)])
    for edge in edges:
        a, b = edge[:2]
        dashed = len(edge) > 2 and edge[2] == "dashed"
        x1, y1 = positions[a]
        x2, y2 = positions[b]
        if y1 == y2:
            if x2 > x1:
                points = [(x1 + CARD_W, y1 + card_h / 2), (x2 - 3, y2 + card_h / 2)]
            else:
                points = [(x1, y1 + card_h / 2), (x2 + CARD_W + 3, y2 + card_h / 2)]
        elif y2 > y1:
            mid = y1 + card_h + row_gap / 2
            points = [(x1 + CARD_W / 2, y1 + card_h), (x1 + CARD_W / 2, mid),
                      (x2 + CARD_W / 2, mid), (x2 + CARD_W / 2, y2 - 3)]
        else:
            raise ValueError("Usa retries para las flechas de corrección.")
        c.arrow(points, dashed=dashed)

    for a, b in flow.get("retries", []):
        x1, y1 = positions[a]
        x2, y2 = positions[b]
        if x1 != x2 or abs(y1 - y2) != card_h + row_gap:
            raise ValueError("La corrección requiere tarjetas consecutivas de la misma columna.")
        left = x1 < WIDTH / 2
        port = x1 if left else x1 + CARD_W
        side = port - 25 if left else port + 25
        c.arrow([(port, y1 + 55), (side, y1 + 55), (side, y2 + card_h - 36),
                 (port, y2 + card_h - 36)], color="#b85961", dashed=True)
        c.text(side - 17 if left else side - 4, y2 + card_h + 23, "1×", 15, "#a4414b", True)

    for i, ((kind, titles, body), (x, y)) in enumerate(zip(prepared, positions)):
        tag, color, pale = COLORS[kind]
        c.rect((x, y + 4, CARD_W, card_h), "#e2e8f0", radius=16)
        c.rect((x, y, CARD_W, card_h), "#ffffff", outline="#d6dfe9", radius=16)
        c.rect((x + 1, y + 17, 5, card_h - 34), color, radius=2)
        c.text(x + 24, y + 20, tag, 15, color, True)
        c.rect((x + CARD_W - 55, y + 15, 36, 31), pale, radius=8)
        c.text(x + CARD_W - 47, y + 20, f"{i+1:02}", 17, color, True)
        for j, title in enumerate(titles):
            c.text(x + 24, y + 49 + j * 33, title, 26, INK, True)
        body_y = y + 61 + len(titles) * 33
        for j, line in enumerate(body):
            c.text(x + 24, body_y + j * 28, line, 21, MUTED)
        assert body_y + len(body) * 28 <= y + card_h - 10, (flow["id"], nodes[i][1])

    note_y = graph_bottom + 36
    c.rect((MARGIN, note_y, WIDTH - 2 * MARGIN, note_h), "#e8edf5", radius=12)
    c.paragraph(MARGIN + 22, note_y + 18, flow["note"], WIDTH - 2 * MARGIN - 44, 21, MUTED)
    for i, explanation in enumerate(explanations):
        x = MARGIN + i * (CARD_W + GAP)
        c.rect((x, footer_y, CARD_W, expl_h), "#ffffff", outline="#d6dfe9", radius=16)
        c.text(x + 24, footer_y + 22, explanation["title"].upper(), 19, INK, True)
        c.paragraph(x + 24, footer_y + 59, explanation["short"], CARD_W - 48, 21, MUTED)
    c.text(MARGIN, height - 58, "LECTURA: sigue las flechas y los números. Flecha punteada: dependencia o una corrección.", 17, MUTED)
    c.text(MARGIN, height - 31, "Código revisado: bac006a · 08 oct 2026 · Las explicaciones completas y fuentes están en Diagrams/README.md.", 15, MUTED)
    c.save(flow["id"])
    return {"id": flow["id"], "nodes": len(nodes), "width": WIDTH, "height": height}


def documentation(flows):
    content = """# Diagramas de Centinela

Flujos revisados contra el código del checkout `bac006a` el **8 de octubre de 2026**. Cada módulo incluye una imagen PNG, un SVG ampliable y una explicación de costos, contexto y análisis debajo de la imagen. Los tres argumentos también aparecen en el pie de cada imagen.

La eficiencia que se explica aquí es una justificación del diseño para el alcance de Centinela. No hay una comparación experimental que demuestre un óptimo universal ni un ahorro porcentual frente a otras arquitecturas.

## Cómo leerlos

Sigue los números y las flechas: las filas alternan su dirección. Los colores separan activadores, datos/contexto, Python/SQL, machine learning local, LLM Claude, JEV TypeSafe, decisión humana y salidas. Las flechas punteadas indican la dependencia señalada en el texto o un retorno para corregir una respuesta.

- **Python/SQL:** aplica reglas, detecta, calcula montos y restringe acciones. No consume tokens de un proveedor.
- **ML predictivo:** CatBoost estima demanda para pricing; LightGBM pronostica demanda para inventario/quiebre; la regresión logística aporta riesgo de mora. Estos modelos se ejecutan localmente.
- **LLM:** explica evidencia, investiga mediante consultas del catálogo y redacta propuestas o respuestas. Los roles y alias se toman de [models.py](../backend/agents/models.py); son configuración del repositorio, no una verificación de disponibilidad del proveedor.
- **JEV:** evalúa alternativas con preguntas tipadas sobre acción, respaldo y política, y detecta posibles instrucciones en los extractos. En quiebre añade peligro, éxito y riesgo por opción. Su probabilidad no está calibrada con resultados de la empresa. En el código actual la urgencia se deriva de la severidad; JEV no la calcula. Si no tiene clave o falla, el grafo usa `FAST_MODEL` de Claude y registra el respaldo; si tampoco responde, el paquete conserva la falta del decisor.
- **Embeddings:** MiniLM multilingüe local con FastEmbed, opcional cuando se configura pgvector. Representa texto para recuperación, no es el modelo generativo ni decide una acción. El catálogo es el modo predeterminado.
- **Humano:** en las alertas aprobables, autoriza la versión vigente antes de generar tareas o borradores. Los servicios predictivos y el chat no tienen ese ciclo de aprobación. Ventas bajo costo usa un acuse de revisión.

Las rutas del backend que aparecen aquí son las del código actual en inglés (`/pricing/simulate`, `/inventory/plan`, etc.). Algunos documentos anteriores conservan nombres de rutas y carpetas en español.

### Modelos configurados en este checkout

| Rol | Modelo / alias local | Dónde entra |
|---|---|---|
| `REASON_MODEL` | `claude-sonnet-5-5` | Investigador de churn, Analista y Estratega |
| `FAST_MODEL` | `claude-haiku-4-5` | Clasificar alcance del chat y respaldar al decisor JEV |
| `REPORT_MODEL` / `CHAT_MODEL` | `claude-opus-5-5` | Informe opcional de bajo costo y respuesta del asistente |
| JEV | `jev-1.13.0` por defecto; configurable con `JEV_MODEL` | Preguntas tipadas del decisor de alertas |
| Pricing | `CatBoostRegressor`, global Poisson | Demanda por precio y simulación económica |
| Inventario | LightGBM global directo multihorizonte | Pronóstico por SKU/bodega; reutilizado por Quiebre |
| Cartera | `StandardScaler` + `LogisticRegression` | Score y contribuciones como evidencia de mora |
| Recuperación opcional | `paraphrase-multilingual-MiniLM-L12-v2`, local, 384 dimensiones | Embeddings de políticas para pgvector |
| Precios autónomo | Regresión log-log con efectos fijos y prior | Elasticidad y opciones en `backend/prices` |

Los alias generativos y JEV describen la configuración leída en [models.py](../backend/agents/models.py), [jev.py](../backend/agents/jev.py) y [embeddings.py](../backend/knowledge/embeddings.py). No se comprobó su disponibilidad externa ni se consultaron tarifas en vivo.

## Índice y reparto de responsabilidades

| Flujo | Activador principal | ML predictivo | LLM | JEV |
|---|---|---|---|---|
"""
    for flow in flows:
        content += f"| [{flow['title']}](#{flow['id']}) | {flow['trigger']} | {flow['ml']} | {flow['llm']} | {flow['jev']} |\n"
    content += """
## Por qué esta separación mejora la eficiencia

**Costos.** El barrido de datos, las reglas y los controles de consulta directa corren sin un LLM. El triage envía a análisis automático los expedientes nuevos de Bandeja, no cada fila ni todos los avisos del Digest. La deduplicación y la ejecución idempotente evitan repetir casos y artefactos. Los modelos globales comparten aprendizaje entre SKU; pricing e inventario reutilizan artefactos entrenados y no entrenan dentro de una petición. El clasificador del asistente usa `FAST_MODEL`, el análisis de alertas `REASON_MODEL` y el chat/informe `CHAT_MODEL`/`REPORT_MODEL`. Esto asigna capacidad según tarea, aunque chat e informes usan el modelo de mayor costo configurado y la regresión logística se entrena por análisis. JEV concentra la evaluación cerrada en vez de pedir otra redacción extensa al modelo de razonamiento. El ahorro real depende de entradas, salidas, reintentos y respaldos, y debe medirse en el panel de consumo.

**Contexto.** Cada escenario entrega consultas y reglas de su problema con fecha de corte y huella, en vez de enviar todo el dataset al modelo. Churn puede ampliar evidencia dentro de un catálogo cerrado. La memoria aporta hasta cinco precedentes relevantes, sin reentrenar. pgvector, si está activo, prioriza fragmentos de política y conserva todas las reglas obligatorias; no se promete una reducción automática de tokens por usarlo. Datos, políticas y precedentes llegan delimitados como información. El asistente limita a 40 las filas de cada consulta enviadas al modelo, conserva el total real y acota su ciclo de herramientas a seis iteraciones.

**Análisis.** Los cálculos económicos y restricciones provienen de código; el LLM se concentra en interpretación, evidencia faltante y elección entre opciones permitidas. Los verificadores comprueban números y, en el Analista, referencias y entidades. JEV añade un contraste separado de la propuesta y el paquete expone discrepancias. La validación temporal y los baselines de ML distinguen predicción útil de sobreajuste. Esto aumenta trazabilidad y reproducibilidad, pero una cifra verificada no prueba causalidad, una probabilidad de JEV no garantiza éxito y el resultado observado no demuestra el efecto de la acción.

**Cómo comprobarlo.** Comparar alternativas de arquitectura sobre el mismo corte y los mismos casos, con igual criterio de calidad: costo total de IA por expediente útil, latencia, tokens enviados, respuestas que pasan verificación, trabajo de corrección de gerencia y error temporal de cada predictor. [core/usage.py](../backend/core/usage.py) y [agents/models.py](../backend/agents/models.py) registran consumo estimado; no se confunde esa estimación con la factura del proveedor. Aquí se documenta el flujo, sin ejecutar llamadas de IA ni nuevos entrenamientos.

"""
    for flow in flows:
        content += f"<a id=\"{flow['id']}\"></a>\n\n## {flow['title']}\n\n{flow['subtitle']}\n\n"
        content += f"![{flow['title']}: activadores, datos, reglas, ML, LLM y JEV]({flow['id']}.png)\n\n"
        content += f"[Abrir SVG ampliable]({flow['id']}.svg) · [Abrir PNG]({flow['id']}.png)\n\n"
        for explanation in flow["explanation"]:
            content += f"**{explanation['title']}.** {explanation['detail']}\n\n"
        content += f"**Alcance y límites.** {flow['limits']}\n\n"
        content += "**Código de referencia:** " + ", ".join(f"[{path.removeprefix('backend/')}](../{path})" for path in flow["sources"]) + ".\n\n"
    content += """## Regenerar o ajustar las imágenes

Edita [flujos.json](flujos.json), que declara los pasos, dependencias, fuentes y explicaciones, y ejecuta desde la raíz:

```powershell
& backend/.venv/Scripts/python.exe Diagrams/generar.py
```

En Linux/macOS: `python Diagrams/generar.py`. El generador requiere Pillow y una fuente Segoe UI o DejaVu Sans; genera SVG y PNG con el mismo contenido, verifica que los textos quepan y valida los enlaces a código. No modifica archivos de aplicación ni usa el kit, credenciales, APIs, entrenamiento o facturación. Cada SVG incluye título y descripción accesibles. Las imágenes y este README se pueden leer sin ejecutar el generador.

Al cambiar la arquitectura, actualiza los pasos, el corte de revisión del generador y las explicaciones junto con el código. Los diagramas documentan lo implementado; las extensiones propuestas deben identificarse como pendientes.
"""
    (ROOT / "README.md").write_text(content, encoding="utf-8")


def main():
    flows = json.loads((ROOT / "flujos.json").read_text(encoding="utf-8"))
    ids = [flow["id"] for flow in flows]
    if len(ids) != len(set(ids)):
        raise ValueError("Los identificadores de diagramas deben ser únicos.")
    for flow in flows:
        if len(flow["explanation"]) != 3:
            raise ValueError("Cada imagen requiere explicación de costos, contexto y análisis.")
        for path in flow["sources"]:
            if not (ROOT.parent / path).is_file():
                raise FileNotFoundError(path)
    results = [render(flow) for flow in flows]
    documentation(flows)
    print(json.dumps({"diagrams": results, "formats": ["png", "svg"], "documentation": "Diagrams/README.md"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
