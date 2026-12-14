"""Alexandria : santé (C7), auth bearer (C8) et lancement (C5/C6), sur l'application HTTP réelle."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from starlette.testclient import TestClient

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
# nom de module unique : Chiron occupe déjà `server` et `config` dans ce processus
sys.path.insert(0, str(ROOT / "servers" / "alexandria"))

import alexandria  # noqa: E402

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "tdd", "version": "0"}},
}
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def http_client(graphs_dir, token=""):
    """Client de l'application HTTP d'un serveur créé avec `MCP_AUTH_TOKEN=token`."""

    with mock.patch.dict("os.environ", {"MCP_AUTH_TOKEN": token}):
        app = alexandria.create_server(graphs_dir).http_app()

    return TestClient(app)


def post_initialize(token, bearer):
    """Statut HTTP d'un `initialize` MCP, avec ou sans en-tête Authorization."""

    headers = dict(HEADERS)
    if bearer is not None:
        headers["Authorization"] = f"Bearer {bearer}"
    with tempfile.TemporaryDirectory() as graphs_dir, http_client(graphs_dir, token) as client, \
            contextlib.redirect_stderr(io.StringIO()):
        response = client.post("/mcp", json=INITIALIZE, headers=headers)

    return response.status_code


class HealthzTest(unittest.TestCase):
    def test_readable_graphs_dir_is_ok(self):
        with tempfile.TemporaryDirectory() as graphs_dir, http_client(graphs_dir) as client:
            response = client.get("/healthz")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_missing_graphs_dir_is_503(self):
        with tempfile.TemporaryDirectory() as parent, http_client(Path(parent) / "absent") as client:
            response = client.get("/healthz")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["status"], "degraded")

    def test_healthz_open_with_auth(self):
        with tempfile.TemporaryDirectory() as graphs_dir, http_client(graphs_dir, "s3cret") as client:
            response = client.get("/healthz")

        self.assertEqual(response.status_code, 200)


class BearerAuthTest(unittest.TestCase):
    def test_no_token_configured_stays_open(self):
        self.assertEqual(post_initialize("", None), 200)

    def test_missing_token_rejected(self):
        self.assertEqual(post_initialize("s3cret", None), 401)

    def test_wrong_token_rejected(self):
        self.assertEqual(post_initialize("s3cret", "autre"), 401)

    def test_right_token_accepted(self):
        self.assertEqual(post_initialize("s3cret", "s3cret"), 200)


class MainTest(unittest.TestCase):
    """C5/C6 : transport, écoute et dossier des graphes lus de l'environnement ; défaut = lancement en service."""

    def run_main(self, env):
        with mock.patch.dict("os.environ", env), mock.patch.object(alexandria, "create_server") as create:
            alexandria.main()

        return create

    def test_default_is_deployed_launch(self):
        create = self.run_main({})

        create.assert_called_once_with(Path("/data/graphrag"))
        create.return_value.run.assert_called_once_with(transport="http", host="0.0.0.0", port=8785)

    def test_stdio(self):
        create = self.run_main({"MCP_TRANSPORT": "stdio"})

        create.return_value.run.assert_called_once_with(transport="stdio", show_banner=False)

    def test_http_host_port_and_graphs_dir(self):
        env = {"MCP_HTTP_HOST": "127.0.0.1", "MCP_HTTP_PORT": "9001", "ALEXANDRIA_GRAPHS_DIR": "/tdd/graphes"}
        create = self.run_main(env)

        create.assert_called_once_with(Path("/tdd/graphes"))
        create.return_value.run.assert_called_once_with(transport="http", host="127.0.0.1", port=9001)


if __name__ == "__main__":
    unittest.main()
