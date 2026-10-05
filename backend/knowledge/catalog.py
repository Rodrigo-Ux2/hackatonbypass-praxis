"""Validated loading of JSONL, selection by domain and validity, without external services."""
import hashlib
import json
import os
from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from adapters import policies as legacy

Module = Literal['arrears', 'discounts', 'inventory', 'pricing', 'churn']
MODULES = ('arrears', 'discounts', 'inventory', 'pricing', 'churn')
DEFAULT_DIRECTORY = Path(__file__).resolve().parents[2] / 'knowledge' / 'Vectorizable'
SOURCES = {
    'FIN-POL-004': 'Politica_Credito_y_Cartera.pdf',
    'COM-POL-002': 'Politica_Descuentos_Comerciales.pdf',
    'OPE-POL-007': 'Politica_Inventario_y_Precios.pdf',
}


class InvalidPolicy(ValueError):
    """An incomplete, ambiguous or out-of-validity catalog cannot be used."""


class PolicyChunk(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, str_strip_whitespace=True)

    id: str = Field(min_length=1)
    document: str = Field(min_length=1)
    code: Literal['FIN-POL-004', 'COM-POL-002', 'OPE-POL-007']
    version: int = Field(gt=0, strict=True)
    valid_from: date
    approved_by: str = Field(min_length=1)
    section: str = Field(min_length=1)
    type: Literal['target', 'rule', 'control', 'procedure', 'alert', 'ban', 'formula']
    content: str = Field(min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)
    source: str = Field(min_length=1)
    page: int = Field(gt=0, strict=True)

    @model_validator(mode='after')
    def validate_identity_and_rules(self):
        if not self.id.startswith(self.code + '-'):
            raise ValueError('El id debe comenzar por el código de la política')
        if self.source.replace('(1)', '') != SOURCES[self.code]:
            raise ValueError('La fuente no corresponde a la política')
        m = self.metadata
        json.dumps(m, allow_nan=False)
        if self.id in ('OPE-POL-007-COB-A', 'OPE-POL-007-COB-B', 'OPE-POL-007-COB-C'):
            if m.get('class_code') != self.id[-1] or type(m.get('min_coverage_days')) is not int or m['min_coverage_days'] <= 0:
                raise ValueError('Cobertura ABC inválida o incompleta')
        if self.id.startswith('OPE-POL-007-MARGEN-'):
            if not isinstance(m.get('line'), str) or not m['line'].strip():
                raise ValueError('Falta la línea del margen mínimo')
            self._percentage('min_margin_pct')
        if 'cost_increase_pct_greater_than' in m or 'business_days_review_term' in m:
            self._percentage('cost_increase_pct_greater_than')
            if type(m.get('business_days_review_term')) is not int or m['business_days_review_term'] <= 0:
                raise ValueError('El plazo de revisión de precios debe ser un entero positivo de días hábiles')
        if self.id.startswith('COM-POL-002-TOPE-'):
            if not isinstance(m.get('segment'), str) or not m['segment'].strip():
                raise ValueError('Falta el segmento del tope')
            self._percentage('cap_without_approval_pct')
            self._percentage('cap_with_approval_pct')
            if m['cap_without_approval_pct'] > m['cap_with_approval_pct']:
                raise ValueError('El tope especial no puede ser menor al ordinario')
        return self

    def _percentage(self, field):
        value = self.metadata.get(field)
        if type(value) not in (int, float) or not 0 <= value < 100:
            raise ValueError(f'{field} debe estar entre 0 y 100 (exclusivo)')

    @computed_field
    @property
    def modules(self) -> list[Module]:
        if self.code == 'FIN-POL-004':
            return ['arrears', 'churn']
        if self.code == 'COM-POL-002':
            return ['discounts', 'pricing', 'churn']
        if self.section == 'Objetivo':
            return ['inventory', 'pricing', 'churn']
        if self.section == 'Revisión de precios':
            return ['pricing', 'churn']
        return ['inventory', 'churn']

    @computed_field
    @property
    def source_path(self) -> str:
        return f'knowledge/Originals/{SOURCES[self.code]}'

    @computed_field
    @property
    def fingerprint(self) -> str:
        original = {k: getattr(self, k) for k in type(self).model_fields}
        # Hashed in the original (Spanish) record format: fingerprints already stored in indexes stay valid.
        serialized = json.dumps(legacy.to_legacy(original), ensure_ascii=False, sort_keys=True, default=str,
                                allow_nan=False)
        return hashlib.sha256(serialized.encode('utf-8')).hexdigest()

    @computed_field
    @property
    def text_embedding(self) -> str:
        # Code and version are filters/metadata; they add no meaning to the embedding.
        return f'{self.section}\n{self.content}'


def load_catalog(directory: Path | str | None = None) -> tuple[PolicyChunk, ...]:
    root = Path(directory or os.getenv('POLITICAS_DIR') or DEFAULT_DIRECTORY)
    # The combined file is a redundant export; it is never used as a second source.
    files = sorted(p for p in root.glob('*.jsonl') if p.name != 'politicas_combinadas.jsonl')
    if not files:
        raise FileNotFoundError(f'No hay políticas JSONL en {root}. Configure POLITICAS_DIR.')
    chunks = {}
    documents = {}
    for file in files:
        for number, line in enumerate(file.read_text(encoding='utf-8-sig').splitlines(), 1):
            if not line.strip():
                continue
            try:
                f = PolicyChunk.model_validate(legacy.from_legacy(json.loads(line)))
                key = (f.id, f.version)
                if key in chunks and chunks[key] != f:
                    raise ValueError(f'Fragmento duplicado contradictorio: {f.id} v{f.version}')
                doc = (f.code, f.version)
                signature = (f.document, f.valid_from, f.approved_by, f.source_path)
                if doc in documents and documents[doc] != signature:
                    raise ValueError(f'Metadatos de documento inconsistentes: {f.code} v{f.version}')
                documents[doc] = signature
                chunks[key] = f
            except ValueError as exc:
                raise InvalidPolicy(f'{file.name}:{number}: {exc}') from exc
    missing = set(SOURCES) - {f.code for f in chunks.values()}
    if missing:
        raise InvalidPolicy(f'Faltan documentos: {", ".join(sorted(missing))}')
    for code in SOURCES:
        versions = sorted((v, signature[1]) for (c, v), signature in documents.items() if c == code)
        if any(b[1] < a[1] for a, b in zip(versions, versions[1:])):
            raise InvalidPolicy(f'Versiones con vigencia fuera de orden: {code}')
    return tuple(chunks.values())


def select(chunks: tuple[PolicyChunk, ...], module: Module, cutoff: date) -> tuple[PolicyChunk, ...]:
    if module not in MODULES:
        raise ValueError(f'Módulo desconocido: {module}')
    # The whole document is replaced: a rule withdrawn in v4 does not reappear from v3.
    versions = {}
    for f in chunks:
        if f.valid_from <= cutoff:
            versions[f.code] = max(versions.get(f.code, 0), f.version)
    return tuple(f for f in chunks if versions.get(f.code) == f.version and module in f.modules)


def policies_for(module: Module, cutoff: date) -> tuple[PolicyChunk, ...]:
    return select(load_catalog(), module, cutoff)


def coverages(cutoff: date) -> dict[str, int]:
    rows = [f for f in policies_for('inventory', cutoff) if 'min_coverage_days' in f.metadata]
    result = {f.metadata['class_code']: f.metadata['min_coverage_days'] for f in rows}
    if len(rows) != 3 or set(result) != {'A', 'B', 'C'}:
        raise InvalidPolicy(f'Falta una política de cobertura ABC completa vigente al {cutoff}')
    return result


def min_margin(line: str, cutoff: date) -> float:
    rows = [f for f in policies_for('pricing', cutoff)
             if f.code == 'OPE-POL-007' and f.metadata.get('line') == line and 'min_margin_pct' in f.metadata]
    if len(rows) != 1:
        raise InvalidPolicy(f'Falta un margen mínimo único vigente para {line} al {cutoff}')
    return float(rows[0].metadata['min_margin_pct'])


def prices_review(cutoff: date) -> PolicyChunk | None:
    """OPE-POL-007 rule that requires reviewing the price after a cost rise; None before its validity."""
    effective = policies_for('pricing', cutoff)
    if not effective:
        return None
    rows = [f for f in effective if f.code == 'OPE-POL-007' and 'cost_increase_pct_greater_than' in f.metadata]
    if len(rows) != 1:
        raise InvalidPolicy(f'Falta una regla única de revisión de precios vigente al {cutoff}')
    return rows[0]


def discount_caps(segment: str, cutoff: date) -> dict[str, Any]:
    rows = [f for f in policies_for('discounts', cutoff) if f.metadata.get('segment') == segment]
    if len(rows) != 1:
        raise InvalidPolicy(f'Falta un tope de descuento único vigente para {segment} al {cutoff}')
    return dict(rows[0].metadata)
