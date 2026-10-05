import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from adapters import policies as legacy
from agents.policies import END_POL_004, effective
from knowledge.catalog import (DEFAULT_DIRECTORY, InvalidPolicy, load_catalog,
                                   coverages, min_margin, policies_for, select, discount_caps)
from core.app import app

CUTOFF = date(2026, 9, 30)


def write(tmp_path, rows):
    destination = tmp_path / 'catalog.jsonl'
    destination.write_text(''.join(json.dumps(f, ensure_ascii=False) + '\n' for f in rows), encoding='utf-8')
    return destination


def original():
    return [legacy.from_legacy(json.loads(line)) for p in sorted(DEFAULT_DIRECTORY.glob('politica_*.jsonl'))
            for line in p.read_text(encoding='utf-8-sig').splitlines() if line.strip()]


def test_catalog_without_duplicates_and_resolvable_sources():
    catalog = load_catalog()
    assert len(catalog) == 43
    assert len({(f.id, f.version) for f in catalog}) == 43
    root = Path(__file__).resolve().parents[2]
    assert all((root / f.source_path).is_file() for f in catalog)
    assert {f.code for f in catalog} == {'FIN-POL-004', 'COM-POL-002', 'OPE-POL-007'}


def test_redundant_combined_is_not_loaded(tmp_path):
    write(tmp_path, original())
    (tmp_path / 'politicas_combinadas.jsonl').write_text('copia obsoleta', encoding='utf-8')
    assert len(load_catalog(tmp_path)) == 43


@pytest.mark.parametrize('module,quantity', [('arrears', 16), ('discounts', 11), ('inventory', 8), ('pricing', 20), ('churn', 43)])
def test_chunk_assignment_by_module(module, quantity):
    rows = policies_for(module, CUTOFF)
    assert len(rows) == quantity
    assert all(module in f.modules for f in rows)
    assert not policies_for(module, date(2025, 12, 31))


def test_new_version_replaces_whole_document_without_resurrecting_rules(tmp_path):
    rows = original()
    new = next(f.copy() for f in rows if f['id'] == 'FIN-POL-004-CUPO-001')
    new.update(version=4, valid_from='2026-08-01', content='Cupo actualizado.')
    write(tmp_path, [*rows, new])
    catalog = load_catalog(tmp_path)
    assert len(select(catalog, 'arrears', date(2026, 7, 31))) == 16
    current = select(catalog, 'arrears', date(2026, 8, 1))
    assert [(f.id, f.version) for f in current] == [('FIN-POL-004-CUPO-001', 4)]


@pytest.mark.parametrize('mutation', ['duplicate', 'validity', 'metadata', 'missing_document'])
def test_rejects_ambiguous_or_incomplete_data(tmp_path, mutation):
    rows = original()
    if mutation == 'duplicate':
        rows.append({**rows[0], 'content': 'Contenido contradictorio'})
    elif mutation == 'validity':
        rows[0]['valid_from'] = '2026-02-01'
    elif mutation == 'metadata':
        next(f for f in rows if f['id'] == 'OPE-POL-007-COB-A')['metadata']['min_coverage_days'] = -1
    else:
        rows = [f for f in rows if f['code'] != 'FIN-POL-004']
    write(tmp_path, rows)
    with pytest.raises(InvalidPolicy):
        load_catalog(tmp_path)


def test_explicit_config_does_not_silently_fall_back_to_default_catalog(tmp_path, monkeypatch):
    monkeypatch.setenv('POLITICAS_DIR', str(tmp_path))
    with pytest.raises(FileNotFoundError):
        policies_for('arrears', CUTOFF)
    response = TestClient(app).get('/policies', params={'module': 'arrears', 'cutoff': str(CUTOFF)})
    assert response.status_code == 503


def test_numeric_rules_and_validity():
    assert coverages(CUTOFF) == {'A': 10, 'B': 7, 'C': 5}
    assert min_margin('Hogar', CUTOFF) == 25
    assert discount_caps('Mayoristas', CUTOFF)['cap_without_approval_pct'] == 15
    with pytest.raises(InvalidPolicy):
        coverages(date(2025, 12, 31))
    with pytest.raises(InvalidPolicy):
        min_margin('Linea inexistente', CUTOFF)


def test_fingerprint_changes_if_metadata_changes(tmp_path):
    rows = original()
    write(tmp_path, rows)
    before = {f.id: f.fingerprint for f in load_catalog(tmp_path)}
    next(f for f in rows if f['id'] == 'OPE-POL-007-COB-A')['metadata']['min_coverage_days'] = 12
    write(tmp_path, rows)
    after = {f.id: f.fingerprint for f in load_catalog(tmp_path)}
    assert before['OPE-POL-007-COB-A'] != after['OPE-POL-007-COB-A']
    assert before['OPE-POL-007-COB-B'] == after['OPE-POL-007-COB-B']


def test_agents_use_text_ids_and_fingerprints_from_jsonl():
    expected = policies_for('arrears', CUTOFF)
    used = effective(END_POL_004, CUTOFF)
    assert [(e.chunk_id, e.text, e.fingerprint) for e in used] == [(f.id, f.content, f.fingerprint) for f in expected]
    assert not effective(END_POL_004, date(2025, 12, 31))


def test_api_filters_and_exposes_traceability():
    customer = TestClient(app)
    response = customer.get('/policies?module=inventory&cutoff=2026-01-01')
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 8
    assert all(f['code'] == 'OPE-POL-007' and len(f['fingerprint']) == 64 for f in rows)
    assert all(f['content'] in f['text_embedding'] and f['source_path'] for f in rows)
    assert customer.get('/policies?module=inventory&cutoff=2025-12-31').json() == []
    assert customer.get('/policies?module=no_existe&cutoff=2026-01-01').status_code == 422
    assert customer.get('/policies?module=inventory').status_code == 422


def test_export_ready_for_embeddings_without_inventing_vectors(tmp_path):
    output = tmp_path / 'mora.jsonl'
    result = subprocess.run([sys.executable, '-m', 'tools.policies', 'export',
        '--module', 'arrears', '--cutoff', str(CUTOFF), '--output', str(output)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    rows = [json.loads(line) for line in output.read_text(encoding='utf-8').splitlines()]
    assert len(rows) == 16 and all('text_embedding' in f and 'embedding' not in f for f in rows)


def test_export_does_not_overwrite_sources(tmp_path):
    file = write(tmp_path, original())
    before = file.read_bytes()
    result = subprocess.run([sys.executable, '-m', 'tools.policies', 'export',
        '--directory', str(tmp_path), '--module', 'arrears', '--cutoff', str(CUTOFF), '--output', str(file)],
        capture_output=True, text=True)
    assert result.returncode != 0 and file.read_bytes() == before
