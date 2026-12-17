"""Ingestion d'une source de documents dans la table `passages` (profil `ingest`, lancé par l'humain).

Pipeline : documents .md/.txt (montés en lecture seule) → découpage → embeddings → upsert.
Reprend les acquis de Chiron (servers/chiron/ingest.py) : chemins cachés ignorés, source vide
refusée avant toute connexion, queue d'un document raccourci retirée, documents absents purgés.
Écarts : la purge ne touche que la source ingérée ; un document vidé perd ses passages.

Variables : `KNOWLEDGE_SOURCE` (cours, refs, projects ; défaut cours), `KNOWLEDGE_SOURCE_PATH`
(défaut /data/cours), `KNOWLEDGE_DB_DSN`, et celles de splitter.py et embedder.py.

Lancer :
    KNOWLEDGE_SOURCE_PATH=/srv/nas/Cours KNOWLEDGE_DB_DSN="host=… dbname=…" python indexer.py
"""
import os
from pathlib import Path

import psycopg

import embedder
import splitter

SOURCES = ("cours", "refs", "projects")
EXTENSIONS = ("*.md", "*.txt")
# dimension de `vector(768)` dans schema.sql
DIM = 768
SCHEMA = Path(__file__).with_name("schema.sql")

UPSERT = """
    INSERT INTO passages (source, doc_path, chunk_idx, content, embedding)
    VALUES (%s, %s, %s, %s, %s::vector)
    ON CONFLICT (source, doc_path, chunk_idx)
    DO UPDATE SET content = EXCLUDED.content, embedding = EXCLUDED.embedding
"""
# queue d'un document raccourci ou vidé
PRUNE = "DELETE FROM passages WHERE source = %s AND doc_path = %s AND chunk_idx >= %s"
# documents de la source absents du dossier (supprimés ou déplacés)
PURGE = "DELETE FROM passages WHERE source = %s AND doc_path <> ALL(%s)"


def iter_files(root):
    """Documents .md et .txt sous `root`, hors chemins cachés (repris de servers/chiron/ingest.py, `_iter_files`)."""

    for pattern in EXTENSIONS:
        for path in sorted(root.rglob(pattern)):
            hidden = any(part.startswith(".") for part in path.relative_to(root).parts)
            if not hidden:
                yield path


def ingest(connect, source, root, split, embed):
    """
    Indexe les documents de `root` sous la source `source` ; rend {docs, passages, purged}.

    `connect()` ouvre la connexion d'écriture, `split(text)` rend les passages d'un texte,
    `embed(passages)` leurs vecteurs. Source inconnue, dossier absent ou sans document :
    SystemExit avant toute connexion (une purge sur un montage absent viderait l'index).
    Le schéma est rejoué d'abord ; chaque document est validé (commit) seul ; la purge vient en dernier.
    """

    # refus avant toute connexion
    if source not in SOURCES:
        raise SystemExit(f"[knowledge] source inconnue : {source!r} ; sources : {', '.join(SOURCES)}")
    if not root.is_dir():
        raise SystemExit(f"[knowledge] dossier introuvable : {root}")
    files = list(iter_files(root))
    if not files:
        raise SystemExit(f"[knowledge] aucun document sous {root} : ingestion et purge refusées")

    present = [str(path.relative_to(root)) for path in files]
    total = 0
    conn = connect()
    try:
        # schéma idempotent : la base existe déjà, l'initdb de Postgres ne le jouera pas
        conn.execute(SCHEMA.read_text(encoding="utf-8"))
        conn.commit()

        # un document = une transaction
        for path, rel in zip(files, present):
            text = path.read_text(encoding="utf-8", errors="ignore")
            passages = split(text)
            vectors = embed(passages) if passages else []
            sizes = {len(vector) for vector in vectors}
            if sizes - {DIM}:
                raise SystemExit(f"[knowledge] {rel} : dimension {sorted(sizes)} ≠ {DIM} (EMBED_MODEL ou schema.sql)")

            for i, (content, vector) in enumerate(zip(passages, vectors)):
                conn.execute(UPSERT, (source, rel, i, content, str(vector)))
            conn.execute(PRUNE, (source, rel, len(passages)))
            conn.commit()
            total += len(passages)

            # logging
            log_content = f"[knowledge] {source}/{rel} : {len(passages)} passages"
            print(log_content, flush=True)

        # documents absents, après tous les upserts
        purged = conn.execute(PURGE, (source, present)).rowcount
        conn.commit()
    finally:
        conn.close()

    # logging
    log_content = f"[knowledge] {source} terminé : {len(files)} documents, {total} passages, {purged} passages de documents absents retirés"
    print(log_content, flush=True)

    return {"docs": len(files), "passages": total, "purged": purged}


def main():
    """Ingestion de la source décrite par l'environnement."""

    source = os.environ.get("KNOWLEDGE_SOURCE", "cours")
    root = Path(os.environ.get("KNOWLEDGE_SOURCE_PATH", "/data/cours"))
    dsn = os.environ.get("KNOWLEDGE_DB_DSN", "")
    ingest(lambda: psycopg.connect(dsn), source, root, splitter.split, embedder.embed_documents)


if __name__ == "__main__":
    main()
