"""Serveur MCP **standalone** ``chiron-mcp`` — base de connaissances de cours (pgvector).

Chiron (Χείρων), le centaure précepteur : expose un corpus de cours chunké/embeddé
en recherche sémantique read-only. Embeddings nomic 768d via Ollama Gpuhost (``embed.py``),
stockage + ANN HNSW dans Postgres/pgvector (``db.py``). Écriture = ``ingest.py`` seul.

Transport par ``MCP_TRANSPORT`` : ``http`` (défaut, conteneur Docker sur Mcphost) ou ``stdio``.
Écoute HTTP par ``MCP_HTTP_HOST`` (défaut ``0.0.0.0``) et ``MCP_HTTP_PORT`` (défaut ``CHIRON_PORT``, 8782).
Auth bearer optionnelle : ``MCP_AUTH_TOKEN`` vide = serveur ouvert ; défini = jeton exigé (401 sinon),
``/healthz`` reste ouvert. Le jeton est un secret : ``.env`` de l'hôte seulement.

Lancer :
    python server.py                         # HTTP sur :8782
    MCP_TRANSPORT=stdio python server.py     # stdio, pour un client local
"""
from __future__ import annotations

import os
from typing import Annotated

from fastmcp import FastMCP
from fastmcp.server.auth import StaticTokenVerifier
from pydantic import Field
from starlette.requests import Request
from starlette.responses import JSONResponse

import db
from audit import audited
from config import settings
from embed import embed_query


def bearer_auth() -> StaticTokenVerifier | None:
    """Vérificateur du jeton bearer `MCP_AUTH_TOKEN`, ou None (serveur ouvert) s'il est vide."""

    token = os.environ.get("MCP_AUTH_TOKEN", "")
    if not token:
        return None

    return StaticTokenVerifier(tokens={token: {"client_id": "chiron-client", "scopes": []}})


mcp = FastMCP("chiron-mcp", auth=bearer_auth())


@mcp.tool
@audited
def search_courses(
    query: Annotated[str, Field(description="Question ou mots-clés en langage naturel.")],
    k: Annotated[int, Field(description="Nombre de passages ; 0 = valeur par défaut du serveur (CHIRON_TOP_K).")] = 0,
    doc: Annotated[str, Field(description="Restreint à un document (chemin relatif) ; vide = tout le corpus.")] = "",
) -> list[dict]:
    """Recherche sémantique dans les cours (k plus proches passages).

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
def get_chunk(
    doc_path: Annotated[str, Field(description="Chemin relatif du document, tel que rendu par search_courses ou list_courses.")],
    chunk_idx: Annotated[int, Field(description="Position du chunk dans le document.")],
    window: Annotated[int, Field(description="Nombre de voisins rendus de chaque côté.")] = 1,
) -> list[dict]:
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


def main():
    """Démarre le serveur sur le transport choisi par MCP_TRANSPORT (http par défaut)."""

    transport = os.environ.get("MCP_TRANSPORT", "http")
    if transport == "stdio":
        mcp.run()
        return

    # écoute HTTP : défauts = lancement en service (toutes interfaces du conteneur, CHIRON_PORT)
    host = os.environ.get("MCP_HTTP_HOST", "0.0.0.0")
    port = int(os.environ.get("MCP_HTTP_PORT", settings.port))
    mcp.run(transport=transport, host=host, port=port)


if __name__ == "__main__":
    main()
