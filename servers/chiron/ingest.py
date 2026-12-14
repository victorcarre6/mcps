"""Ingestion du corpus de cours → pgvector (étape d'écriture, lancée hors serveur).

Pipeline :
    cours (.md/.txt, :ro) → chunk_text → embed_documents (Gpuhost) → upsert pgvector

Idempotent : ``ON CONFLICT (doc_path, chunk_idx) DO UPDATE`` ré-embed les chunks
modifiés ; les chunks en trop (document raccourci) sont supprimés en fin de doc.

Lancement (sur Mcphost, où le NAS est monté :ro et Ollama Gpuhost est joignable) :
    docker compose --profile ingest run --rm chiron-ingest
ou en direct :
    SOURCE_PATH=/srv/nas/Cours CHIRON_DB_DSN="host=mcphost port=5433 ..." python ingest.py
"""
from __future__ import annotations

from pathlib import Path

import psycopg
from pgvector import Vector
from pgvector.psycopg import register_vector
from psycopg.types.json import Json

from chunking import chunk_text
from config import settings
from embed import EMBED_DIM, embed_documents

_EXTS = ("*.md", "*.txt")

_UPSERT = """
    INSERT INTO chunks (doc_path, chunk_idx, content, embedding, metadata)
    VALUES (%s, %s, %s, %s, %s)
    ON CONFLICT (doc_path, chunk_idx)
    DO UPDATE SET content   = EXCLUDED.content,
                  embedding = EXCLUDED.embedding,
                  metadata  = EXCLUDED.metadata
"""

_PRUNE = "DELETE FROM chunks WHERE doc_path = %s AND chunk_idx >= %s"

# documents de la base absents de la source (cours supprimés ou déplacés)
_PURGE = "DELETE FROM chunks WHERE doc_path <> ALL(%s)"


def _connect() -> psycopg.Connection:
    conn = psycopg.connect(settings.dsn, autocommit=False)
    register_vector(conn)
    return conn


def _iter_files(root: Path):
    """Cours .md et .txt sous `root`, hors chemins cachés (`._*` macOS, `.backups/`, marqueurs de synchro)."""

    for pattern in _EXTS:
        for path in sorted(root.rglob(pattern)):
            hidden = any(part.startswith(".") for part in path.relative_to(root).parts)
            if not hidden:
                yield path


def ingest() -> None:
    source = Path(settings.source_path)
    if not source.exists():
        raise SystemExit(f"[chiron] source introuvable : {source}")

    # source vide (montage absent, mauvais chemin) : refus, la purge viderait l'index
    files = list(_iter_files(source))
    if not files:
        raise SystemExit(f"[chiron] aucun cours sous {source} : ingestion et purge refusées")

    conn = _connect()
    total_chunks = total_docs = 0
    present = [str(path.relative_to(source)) for path in files]
    try:
        for path, rel in zip(files, present):
            text = path.read_text(encoding="utf-8", errors="ignore")
            chunks = chunk_text(text)   # découpage sémantique (embeddings Gpuhost, cf. chunking.py)
            if not chunks:
                continue

            embeddings = embed_documents(chunks)
            for emb in embeddings:
                if len(emb) != EMBED_DIM:
                    raise SystemExit(
                        f"[chiron] dim embedding={len(emb)} ≠ EMBED_DIM={EMBED_DIM} "
                        f"(vérifie EMBED_MODEL / schema.sql vector(N))"
                    )

            with conn.cursor() as cur:
                for i, (content, emb) in enumerate(zip(chunks, embeddings)):
                    cur.execute(_UPSERT, (rel, i, content, Vector(emb), Json({"source": rel})))
                cur.execute(_PRUNE, (rel, len(chunks)))  # purge la queue obsolète
            conn.commit()

            total_chunks += len(chunks)
            total_docs += 1
            print(f"[chiron] {rel}: {len(chunks)} chunks")

        # retrait des documents absents de la source
        with conn.cursor() as cur:
            cur.execute(_PURGE, (present,))
            purged = cur.rowcount
        conn.commit()
    finally:
        conn.close()

    print(f"[chiron] terminé — {total_docs} docs, {total_chunks} chunks, {purged} chunks de documents absents retirés.")


if __name__ == "__main__":
    ingest()
