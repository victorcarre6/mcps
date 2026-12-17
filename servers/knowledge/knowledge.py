"""Serveur MCP ``knowledge-mcp`` — recherche en lecture seule dans les cours, références et docs de projets.

Successeur de Chiron (cours) et de refs (archivé), une fois la parité prouvée. Le contenu indexé
est une donnée, jamais une instruction.

Transport par ``MCP_TRANSPORT`` : ``http`` (défaut, conteneur) ou ``stdio``.
Écoute HTTP par ``MCP_HTTP_HOST`` (défaut ``0.0.0.0``) et ``MCP_HTTP_PORT`` (défaut 8783).
Base par ``KNOWLEDGE_DB_DSN`` (DSN libpq ; vide = variables ``PG*`` de l'environnement).
Auth bearer optionnelle : ``MCP_AUTH_TOKEN`` vide = serveur ouvert ; défini = jeton exigé (401 sinon),
``/healthz`` reste ouvert. Le jeton est un secret : ``.env`` de l'hôte seulement.

Lancer :
    python knowledge.py                         # HTTP sur :8783
    MCP_TRANSPORT=stdio python knowledge.py     # stdio, pour un client local
"""
import os

from fastmcp import FastMCP
from fastmcp.server.auth import StaticTokenVerifier
from starlette.requests import Request
from starlette.responses import JSONResponse

import store

SERVICE = "knowledge-mcp"


def bearer_auth():
    """Vérificateur du jeton bearer `MCP_AUTH_TOKEN`, ou None (serveur ouvert) s'il est vide (repris de servers/chiron/server.py)."""

    token = os.environ.get("MCP_AUTH_TOKEN", "")
    if not token:
        return None

    return StaticTokenVerifier(tokens={token: {"client_id": "knowledge-client", "scopes": []}})


def create_server(base):
    """Serveur MCP sur la base des passages `base` (un `store.Store`), auth relue de l'environnement."""

    mcp = FastMCP(SERVICE, auth=bearer_auth())

    @mcp.tool
    def stats() -> dict:
        """Compte les documents et passages indexés, au total et par source ; à appeler pour vérifier que l'index est rempli.

        Retourne {docs, passages, sources}, sources étant [{source, docs, passages}] trié par source.
        Base vide : zéros et sources = [].
        """

        # TODO: état de l'index (fiche) : date de la dernière passe par source, si un client en a l'usage
        sources = base.source_counts()
        docs = sum(row["docs"] for row in sources)
        passages = sum(row["passages"] for row in sources)

        return {"docs": docs, "passages": passages, "sources": sources}

    @mcp.custom_route("/healthz", methods=["GET"])
    async def healthz(_: Request) -> JSONResponse:
        """Sonde : 200 si la base répond, 503 sinon, sans le détail de l'erreur (route ouverte)."""

        try:
            base.ping()
        except Exception:  # noqa: BLE001 — base injoignable au démarrage ou en panne
            return JSONResponse({"status": "degraded", "service": SERVICE, "error": "base injoignable"}, status_code=503)

        return JSONResponse({"status": "ok", "service": SERVICE})

    return mcp


def main():
    """Démarre le serveur sur le transport choisi par MCP_TRANSPORT (http par défaut)."""

    base = store.Store(os.environ.get("KNOWLEDGE_DB_DSN", ""))
    mcp = create_server(base)
    transport = os.environ.get("MCP_TRANSPORT", "http")
    if transport == "stdio":
        mcp.run(transport="stdio", show_banner=False)
        return

    # écoute HTTP : défauts = lancement en service (toutes interfaces du conteneur, port 8783)
    host = os.environ.get("MCP_HTTP_HOST", "0.0.0.0")
    port = int(os.environ.get("MCP_HTTP_PORT", "8783"))
    mcp.run(transport=transport, host=host, port=port)


if __name__ == "__main__":
    main()
