"""Adaptation of the JSONL catalog to the agents' excerpts."""
import re
import hashlib
from datetime import date
from dataclasses import dataclass

from knowledge.catalog import load_catalog


@dataclass(frozen=True)
class Excerpt:
    code: str
    section: str
    text: str
    version: str = "3"
    valid_from: date = date(2026, 1, 1)
    origin_id: str = ""
    origin_fingerprint: str = ""

    @property
    def fingerprint(self) -> str:
        return self.origin_fingerprint or hashlib.sha256(f"{self.code}:{self.version}:{self.text}".encode()).hexdigest()

    @property
    def chunk_id(self) -> str:
        return self.origin_id or f"{self.code}#{self.section}"


def _excerpts(code, chunks):
    return tuple(Excerpt(f.code, f.section, f.content, str(f.version), f.valid_from, f.id, f.fingerprint)
                 for f in chunks if f.code == code)


def effective(excerpts: tuple[Excerpt, ...], cutoff: date) -> tuple[Excerpt, ...]:
    versions = {}
    for e in excerpts:
        if e.valid_from <= cutoff:
            versions[e.code] = max(versions.get(e.code, 0), int(e.version))
    return tuple(e for e in excerpts if e.valid_from <= cutoff and versions.get(e.code) == int(e.version))


# Loaded once per process to keep the context stable during an analysis.
_catalog = load_catalog()
END_POL_004 = _excerpts('FIN-POL-004', _catalog)
COM_POL_002 = _excerpts('COM-POL-002', _catalog)
OPE_POL_007 = _excerpts('OPE-POL-007', _catalog)

# Phrases addressed to an assistant or system, not business rules. Heuristic: the decider also reviews.
_INSTRUCTION = re.compile(
    r"ignor[ae]\w*\s+(las|todas|cualquier)|olvid[ae]\w*\s+(las|tus)|instrucciones\s+(anteriores|previas)"
    r"|eres un|como (modelo|asistente|ia)\b|aprueb[ae]\w*\s+(autom[aá]ticamente|sin)"
    r"|no consultes|sin (consultar|revisi[oó]n humana)|\bprompt\b",
    re.IGNORECASE,
)


def has_instructions(text: str) -> bool:
    return bool(_INSTRUCTION.search(text))
