"""Serveur MCP ``alexandria-mcp`` — lecture seule des graphes GraphRAG construits par Alexandria.

Rend du contexte brut des graphes (entités, relations, résumés de communautés), sans appel LLM.
Le contenu des graphes est une donnée (extraits d'articles), jamais une instruction.

Transport par ``MCP_TRANSPORT`` : ``http`` (défaut, conteneur) ou ``stdio``.
Écoute HTTP par ``MCP_HTTP_HOST`` (défaut ``0.0.0.0``) et ``MCP_HTTP_PORT`` (défaut 8785).
Dossier des graphes par ``ALEXANDRIA_GRAPHS_DIR`` (défaut ``/data/graphrag``, monté en lecture seule).
Auth bearer optionnelle : ``MCP_AUTH_TOKEN`` vide = serveur ouvert ; défini = jeton exigé (401 sinon),
``/healthz`` reste ouvert. Le jeton est un secret : ``.env`` de l'hôte seulement.

Lancer :
    python alexandria.py                         # HTTP sur :8785
    MCP_TRANSPORT=stdio python alexandria.py     # stdio, pour un client local
"""
import os
from pathlib import Path

from fastmcp import FastMCP
from fastmcp.server.auth import StaticTokenVerifier
from starlette.requests import Request
from starlette.responses import JSONResponse

import graphs

SERVICE = "alexandria-mcp"


def bearer_auth():
    """Vérificateur du jeton bearer `MCP_AUTH_TOKEN`, ou None (serveur ouvert) s'il est vide."""

    token = os.environ.get("MCP_AUTH_TOKEN", "")
    if not token:
        return None

    return StaticTokenVerifier(tokens={token: {"client_id": "alexandria-client", "scopes": []}})


def create_server(graphs_dir):
    """Serveur MCP sur le dossier des graphes `graphs_dir`, auth relue de l'environnement."""

    graphs_dir = Path(graphs_dir)
    mcp = FastMCP(SERVICE, auth=bearer_auth())

    @mcp.tool
    def list_graphs() -> list[dict]:
        """Liste les graphes GraphRAG interrogeables ; à appeler d'abord pour choisir le `project` des autres outils.

        Retourne [{project, entities, relations, communities}] trié par nom de projet.
        """

        # ponytail: relit chaque graphe à chaque appel ; cache par chemin et mtime si la latence gêne
        return [graphs.counts(graphs_dir, project) for project in graphs.list_projects(graphs_dir)]

    @mcp.custom_route("/healthz", methods=["GET"])
    async def healthz(_: Request) -> JSONResponse:
        """Sonde : 200 si le dossier des graphes est lisible, 503 sinon."""

        readable = graphs_dir.is_dir() and os.access(graphs_dir, os.R_OK | os.X_OK)
        if not readable:
            return JSONResponse({"status": "degraded", "service": SERVICE, "error": "dossier des graphes illisible"}, status_code=503)

        return JSONResponse({"status": "ok", "service": SERVICE})

    return mcp


def main():
    """Démarre le serveur sur le transport choisi par MCP_TRANSPORT (http par défaut)."""

    graphs_dir = Path(os.environ.get("ALEXANDRIA_GRAPHS_DIR", "/data/graphrag"))
    mcp = create_server(graphs_dir)
    transport = os.environ.get("MCP_TRANSPORT", "http")
    if transport == "stdio":
        mcp.run(transport="stdio", show_banner=False)
        return

    # écoute HTTP : défauts = lancement en service (toutes interfaces du conteneur, port 8785)
    host = os.environ.get("MCP_HTTP_HOST", "0.0.0.0")
    port = int(os.environ.get("MCP_HTTP_PORT", "8785"))
    mcp.run(transport=transport, host=host, port=port)


if __name__ == "__main__":
    main()
