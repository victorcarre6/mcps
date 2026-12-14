"""Serveur MCP **standalone** ``chiron-mcp`` — base de connaissances de cours (pgvector).

Chiron (Χείρων), le centaure précepteur : expose un corpus de cours chunké/embeddé
en recherche sémantique read-only. Embeddings nomic 768d via Ollama Gpuhost (``embed.py``),
stockage + ANN HNSW dans Postgres/pgvector (``db.py``). Écriture = ``ingest.py`` seul.

Transport **HTTP** pour conteneurisation Docker sur Mcphost (port ``CHIRON_PORT``, défaut 8782).

Lancer :
    python server.py          # HTTP sur :8782
"""
from __future__ import annotations

from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

import db
from audit import audited
from config import settings
from embed import embed_query

mcp = FastMCP("chiron-mcp")


@mcp.tool
@audited
def search_courses(query: str, k: int = 0, doc: str = "") -> list[dict]:
    """Recherche sémantique dans les cours (k plus proches passages).

    Args:
        query: question / mots-clés en langage naturel.
        k:     nombre de passages (défaut : CHIRON_TOP_K).
        doc:   restreint à un document précis (chemin relatif), vide = tout le corpus.

    Retourne [{doc_path, chunk_idx, content, score, metadata}] trié par similarité décroissante.
    """
    embedding = embed_query(query)
    return db.search(embedding, k=k or settings.top_k, doc=doc or None)


@mcp.tool
@audited
def list_courses() -> list[dict]:
    """Liste les documents de cours indexés avec leur nombre de chunks.

    Retourne [{doc_path, chunks}].
    """
    return db.list_docs()


@mcp.tool
@audited
def get_chunk(doc_path: str, chunk_idx: int, window: int = 1) -> list[dict]:
    """Retourne un chunk et ses ``window`` voisins (contexte de lecture autour d'un hit).

    Retourne [{doc_path, chunk_idx, content, metadata}] ordonné par position.
    """
    return db.get_chunk(doc_path, chunk_idx, window=window)


@mcp.tool
@audited
def course_stats() -> dict:
    """Compteurs globaux du corpus : {chunks, docs}."""
    return db.stats()


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(_: Request) -> JSONResponse:
    """Liveness probe : statut + accessibilité de la base + compteurs."""
    try:
        s = db.stats()
        return JSONResponse({"status": "ok", "service": "chiron-mcp", **s})
    except Exception as e:  # noqa: BLE001 — DB injoignable au démarrage
        return JSONResponse({"status": "degraded", "service": "chiron-mcp", "error": str(e)}, status_code=503)


if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=settings.port)
