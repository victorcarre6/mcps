"""Accès pgvector **read-only** pour le serveur MCP Chiron.

Pool de connexions psycopg3, chaque connexion :
- enregistre l'adaptateur pgvector (``register_vector``) → mapping list/Vector ↔ ``vector`` ;
- est forcée en **transaction read-only** → le process serveur ne peut rien écrire
  (les écritures passent exclusivement par ``ingest.py``, cf. guidelines read-only par défaut).

Requêtes figées et **paramétrées** (pas de SQL dérivé d'input utilisateur) :
- ``search``     : k plus proches voisins en distance cosinus (opérateur ``<=>``) ;
- ``list_docs``  : documents distincts + nb de chunks ;
- ``get_chunk``  : un chunk + ses voisins (fenêtre) ;
- ``stats``      : compteurs globaux.
"""
from __future__ import annotations

from functools import lru_cache

from pgvector import Vector
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from config import settings


def _configure(conn) -> None:
    """Callback par connexion : adaptateur pgvector + read-only."""
    register_vector(conn)
    conn.read_only = True


@lru_cache
def _pool() -> ConnectionPool:
    return ConnectionPool(settings.dsn, min_size=1, max_size=4, open=True, configure=_configure)


def search(embedding: list[float], k: int = 5, doc: str | None = None) -> list[dict]:
    """k plus proches chunks (distance cosinus). ``doc`` filtre sur un document précis.

    ``score`` = similarité cosinus dans [−1, 1] (1 = identique).
    """
    where = "WHERE doc_path = %(doc)s" if doc else ""
    sql = f"""
        SELECT doc_path, chunk_idx, content,
               1 - (embedding <=> %(vec)s) AS score,
               metadata
        FROM chunks
        {where}
        ORDER BY embedding <=> %(vec)s
        LIMIT %(k)s
    """
    params = {"vec": Vector(embedding), "k": k, "doc": doc}
    with _pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def list_docs() -> list[dict]:
    """Documents indexés : chemin + nombre de chunks."""
    sql = """
        SELECT doc_path, count(*) AS chunks
        FROM chunks
        GROUP BY doc_path
        ORDER BY doc_path
    """
    with _pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql)
        return cur.fetchall()


def get_chunk(doc_path: str, chunk_idx: int, window: int = 1) -> list[dict]:
    """Un chunk + ses ``window`` voisins de part et d'autre (contexte de lecture)."""
    sql = """
        SELECT doc_path, chunk_idx, content, metadata
        FROM chunks
        WHERE doc_path = %(doc)s AND chunk_idx BETWEEN %(lo)s AND %(hi)s
        ORDER BY chunk_idx
    """
    params = {"doc": doc_path, "lo": chunk_idx - window, "hi": chunk_idx + window}
    with _pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def stats() -> dict:
    """Compteurs globaux : chunks + documents distincts."""
    sql = "SELECT count(*) AS chunks, count(DISTINCT doc_path) AS docs FROM chunks"
    with _pool().connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql)
        return cur.fetchone() or {"chunks": 0, "docs": 0}
