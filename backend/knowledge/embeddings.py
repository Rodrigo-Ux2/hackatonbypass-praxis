"""Reproducible local embeddings and portable artifact, independent of PostgreSQL."""
import hashlib
import json
import math
import os
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from adapters import policies
from knowledge.catalog import PolicyChunk

MODEL = 'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2'
REPOSITORY = 'qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q'
REVISION = 'faf4aa4225822f3bc6376869cb1164e8e3feedd0'
DIMENSIONS = 384
PROFILE = f'{MODEL}@{REVISION}:fastembed-{version("fastembed")}:texto-v2:l2'
ARTIFACTS_ROOT = Path(__file__).resolve().parents[1] / 'artifacts' / 'policies'
DEFAULT_ARTIFACT = ARTIFACTS_ROOT / 'embeddings.json'


class VectorizationUnavailable(RuntimeError):
    pass


def normalize(vector) -> list[float]:
    values = [float(v) for v in vector]
    if len(values) != DIMENSIONS or not all(math.isfinite(v) for v in values):
        raise ValueError(f'El embedding debe tener {DIMENSIONS} valores finitos')
    norm = math.hypot(*values)
    if not math.isfinite(norm) or norm == 0:
        raise ValueError('El embedding no puede tener norma cero o infinita')
    return [v / norm for v in values]


def catalog_fingerprint(chunks) -> str:
    content = sorted((f.id, f.version, f.fingerprint, [policies.module_to_legacy(m) for m in f.modules],
                      f.text_embedding) for f in chunks)
    return hashlib.sha256(json.dumps(content, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


class EmbeddingsGenerator(Protocol):
    profile: str

    def documents(self, texts: list[str]) -> list[list[float]]: ...
    def query(self, text: str) -> list[float]: ...


@lru_cache(maxsize=2)
def _local_model(cache: str, download: bool):
    from fastembed import TextEmbedding
    from huggingface_hub import snapshot_download

    try:
        route = snapshot_download(REPOSITORY, revision=REVISION, cache_dir=cache,
                                 allow_patterns=['*.json', 'model_optimized.onnx'],
                                 local_files_only=not download)
        return TextEmbedding(model_name=MODEL, specific_model_path=route, cache_dir=cache,
                             threads=2, providers=['CPUExecutionProvider'])
    except Exception as exc:
        raise VectorizationUnavailable(
            'Modelo local no disponible. Ejecute tools.policies prepare-vectors '
            'con acceso a internet y conserve POLITICAS_MODELO_CACHE.') from exc


class LocalEmbeddings:
    profile = PROFILE

    def __init__(self, *, download=False):
        self.download = download

    def _model(self):
        cache = Path(os.getenv('POLITICAS_MODELO_CACHE') or ARTIFACTS_ROOT / 'model').resolve()
        return _local_model(str(cache), self.download)

    def documents(self, texts):
        if not texts:
            return []
        try:
            return [normalize(v) for v in self._model().passage_embed(texts, batch_size=16)]
        except VectorizationUnavailable:
            raise
        except Exception as exc:
            raise VectorizationUnavailable('No se pudieron generar los embeddings locales') from exc

    def query(self, text):
        if not text.strip():
            raise ValueError('La consulta no puede estar vacía')
        try:
            return normalize(next(self._model().query_embed(text)))
        except VectorizationUnavailable:
            raise
        except Exception as exc:
            raise VectorizationUnavailable('No se pudo vectorizar la consulta') from exc


class VectorRecord(BaseModel):
    model_config = ConfigDict(extra='forbid')
    chunk: PolicyChunk
    embedding: list[float] = Field(min_length=DIMENSIONS, max_length=DIMENSIONS)

    @field_validator('embedding')
    @classmethod
    def validate_vector(cls, value):
        # A silently modified artifact is not corrected when loading it.
        if not all(math.isfinite(v) for v in value) or not math.isclose(math.hypot(*value), 1, abs_tol=1e-5):
            raise ValueError('Embedding no finito o sin normalizar')
        return value


class EmbeddingsArtifact(BaseModel):
    model_config = ConfigDict(extra='forbid')
    format: Literal[1] = 1
    profile: str
    dimensions: Literal[384] = DIMENSIONS
    catalog_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    records: list[VectorRecord] = Field(min_length=1)
    content_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')

    @model_validator(mode='after')
    def check_integrity(self):
        keys = [(r.chunk.id, r.chunk.version) for r in self.records]
        if len(keys) != len(set(keys)):
            raise ValueError('El artefacto contiene fragmentos duplicados')
        if self.catalog_sha256 != catalog_fingerprint(r.chunk for r in self.records):
            raise ValueError('La huella del catálogo no coincide con el artefacto')
        if self.content_sha256 != self.compute_fingerprint(self.profile, self.records):
            raise ValueError('La huella del artefacto no coincide: regenere los embeddings')
        return self

    @staticmethod
    def compute_fingerprint(profile, records):
        # Hashed in the original (Spanish) record format so existing indexes stay valid.
        content = {'perfil': profile, 'registros': [
            {'fragmento': policies.to_legacy(r.chunk.model_dump(mode='json', exclude_computed_fields=True)),
             'embedding': r.embedding}
            for r in records]}
        return hashlib.sha256(json.dumps(content, ensure_ascii=False, sort_keys=True,
                                         allow_nan=False).encode()).hexdigest()

    @classmethod
    def load(cls, route: Path):
        return cls.model_validate_json(route.read_text(encoding='utf-8'))

    def save(self, route: Path):
        route.parent.mkdir(parents=True, exist_ok=True)
        # Atomic write: an interruption leaves no partial artifact.
        import tempfile
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=route.parent,
                                         prefix=route.name, suffix='.tmp', delete=False) as file:
            temporary = Path(file.name)
            file.write(self.model_dump_json(exclude_computed_fields=True))
        try:
            temporary.replace(route)
        finally:
            temporary.unlink(missing_ok=True)


def prepare(chunks, generator: EmbeddingsGenerator, previous: EmbeddingsArtifact | None = None):
    chunks = tuple(chunks)
    cache = {(r.chunk.id, r.chunk.version, r.chunk.fingerprint): r.embedding
             for r in previous.records} if previous and previous.profile == generator.profile else {}
    pending_items = [f for f in chunks if (f.id, f.version, f.fingerprint) not in cache]
    vectors = generator.documents([f.text_embedding for f in pending_items])
    if len(vectors) != len(pending_items):
        raise ValueError('El generador no devolvió un vector por fragmento')
    for f, vector in zip(pending_items, vectors):
        cache[(f.id, f.version, f.fingerprint)] = normalize(vector)
    records = [VectorRecord(chunk=f, embedding=cache[(f.id, f.version, f.fingerprint)]) for f in chunks]
    artifact = EmbeddingsArtifact(profile=generator.profile, catalog_sha256=catalog_fingerprint(chunks),
        records=records, content_sha256=EmbeddingsArtifact.compute_fingerprint(generator.profile, records))
    return artifact, len(pending_items)
