"""C8 : auth bearer optionnelle de Chiron, éprouvée sur l'application HTTP (ASGI) réelle."""
import contextlib
import io
import unittest
from unittest import mock

import chiron_env  # noqa: F401 — environnement avant tout import de Chiron
import server
from starlette.testclient import TestClient

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "tdd", "version": "0"}},
}
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def post_initialize(token_env, bearer):
    """Statut HTTP d'un `initialize` MCP, serveur configuré par `MCP_AUTH_TOKEN=token_env`."""

    # serveur configuré comme au démarrage, auth relue de l'environnement
    with mock.patch.dict("os.environ", {"MCP_AUTH_TOKEN": token_env}), \
            mock.patch.object(server.mcp, "auth", None):
        server.mcp.auth = server.bearer_auth()
        app = server.mcp.http_app()

    # requête, avec ou sans en-tête Authorization
    headers = dict(HEADERS)
    if bearer is not None:
        headers["Authorization"] = f"Bearer {bearer}"
    with TestClient(app) as client, contextlib.redirect_stderr(io.StringIO()):
        response = client.post("/mcp", json=INITIALIZE, headers=headers)

    return response.status_code


class BearerAuthTest(unittest.TestCase):
    def test_no_token_configured_stays_open(self):
        self.assertEqual(post_initialize("", None), 200)

    def test_missing_token_rejected(self):
        self.assertEqual(post_initialize("s3cret", None), 401)

    def test_wrong_token_rejected(self):
        self.assertEqual(post_initialize("s3cret", "autre"), 401)

    def test_right_token_accepted(self):
        self.assertEqual(post_initialize("s3cret", "s3cret"), 200)

    def test_healthz_open_with_auth(self):
        with mock.patch.dict("os.environ", {"MCP_AUTH_TOKEN": "s3cret"}), \
                mock.patch.object(server.mcp, "auth", None), \
                mock.patch.object(server.db, "stats", return_value={"chunks": 1, "docs": 1}):
            server.mcp.auth = server.bearer_auth()
            with TestClient(server.mcp.http_app()) as client:
                response = client.get("/healthz")

        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
