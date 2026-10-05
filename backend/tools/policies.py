"""Validates policies, generates local embeddings and indexes/queries pgvector."""
import argparse
import json
import os
from datetime import date
from pathlib import Path

from knowledge.catalog import DEFAULT_DIRECTORY, MODULES, load_catalog, select
from knowledge.embeddings import (DEFAULT_ARTIFACT, EmbeddingsArtifact, LocalEmbeddings,
                                     VectorizationUnavailable, prepare)
from knowledge.vector import IndexUnavailable, search_configured, index_configured


def migrate():
    import psycopg
    url = os.getenv('MIGRATION_DATABASE_URL')
    if not url:
        raise IndexUnavailable('Configure MIGRATION_DATABASE_URL para crear el esquema vectorial')
    file = Path(__file__).resolve().parents[2] / 'infra/db/08_politicas_vector.sql'
    try:
        with psycopg.connect(url, connect_timeout=3) as connection:
            connection.execute(file.read_text(encoding='utf-8'))
    except psycopg.Error as exc:
        raise IndexUnavailable('No se pudo migrar. Revise conexión, extensión pgvector y permisos DDL.') from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['validate', 'export', 'prepare-vectors', 'index', 'search', 'migrate'])
    parser.add_argument('--directory', type=Path)
    parser.add_argument('--cutoff', type=date.fromisoformat)
    parser.add_argument('--module', choices=MODULES)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--input', type=Path, default=DEFAULT_ARTIFACT)
    parser.add_argument('--query')
    parser.add_argument('--limit', type=int, default=8)
    parser.add_argument('--min-similarity', type=float, default=0.0)
    parser.add_argument('--force', action='store_true', help='Regenerar todos los vectores sin reutilizar el artefacto')
    args = parser.parse_args()
    try:
        if args.directory:
            os.environ['POLITICAS_DIR'] = str(args.directory.resolve())
        if args.command == 'migrate':
            migrate()
            print('Esquema e índices pgvector preparados.')
            return
        if args.command == 'index':
            change = index_configured(EmbeddingsArtifact.load(args.input))
            print('Índice actualizado.' if change else 'Índice ya actualizado; sin cambios.')
            return
        if args.command == 'search':
            if not args.module or not args.cutoff or not args.query:
                parser.error('buscar requiere --modulo, --corte y --consulta')
            result = search_configured(module=args.module, cutoff=args.cutoff, query=args.query,
                                            limit=args.limit, min_similarity=args.min_similarity)
            print(result.model_dump_json(indent=2))
            return
        chunks = load_catalog(args.directory)
        if args.command == 'prepare-vectors':
            output = args.output or DEFAULT_ARTIFACT
            origin = Path(os.getenv('POLITICAS_DIR') or DEFAULT_DIRECTORY).resolve()
            if output.resolve().is_relative_to(origin):
                raise ValueError('La salida debe estar fuera del directorio de políticas originales')
            previous = EmbeddingsArtifact.load(output) if output.exists() and not args.force else None
            print('Preparando embeddings locales; la primera ejecución descarga el modelo...', flush=True)
            artifact, new = prepare(chunks, LocalEmbeddings(download=True), previous)
            artifact.save(output)
            print(json.dumps({'chunks': len(artifact.records), 'generated': new,
                              'reused': len(artifact.records) - new,
                              'dimensions': artifact.dimensions, 'output': str(output.resolve())}, indent=2))
            return
        if args.command == 'validate':
            print(json.dumps({'chunks': len(chunks), 'by_document': {
                c: sum(f.code == c for f in chunks) for c in sorted({f.code for f in chunks})
            }}, ensure_ascii=False, indent=2))
        else:
            if not args.cutoff or not args.module or not args.output:
                parser.error('exportar requiere --corte, --modulo y --salida')
            rows = select(chunks, args.module, args.cutoff)
            if not rows:
                raise ValueError(f'No hay políticas de {args.module} vigentes al {args.cutoff}')
            origin = Path(args.directory) if args.directory else None
            # An export contains derived fields and must never replace the originals.
            origin = (origin or Path(os.getenv('POLITICAS_DIR') or DEFAULT_DIRECTORY)).resolve()
            if args.output.resolve().is_relative_to(origin):
                raise ValueError('La salida debe estar fuera del directorio de políticas originales')
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(''.join(f.model_dump_json() + '\n' for f in rows), encoding='utf-8')
            print(f'{len(rows)} fragmentos exportados a {args.output.resolve()} (sin embeddings)')
    except (OSError, ValueError, VectorizationUnavailable, IndexUnavailable) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
