"""Knowledge : schéma MCP (C2/C3), `stats` sur base vide, santé (C7), auth bearer (C8), lancement (C5/C6), pool en lecture seule."""
import asyncio
import contextlib
import io
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

from fastmcp import Client
from starlette.testclient import TestClient

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
# noms de modules uniques : Chiron occupe déjà `server`, `config`, `db` et `ingest` dans ce processus
sys.path.insert(0, str(ROOT / "servers" / "knowledge"))

import knowledge  # noqa: E402
import store  # noqa: E402

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "tdd", "version": "0"}},
}
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


class FakeStore:
    """Double du store : comptes par source fixés, ou base injoignable."""

    def __init__(self, rows=(), down=False):
        self.rows = list(rows)
        self.down = down

    def ping(self):
        if self.down:
            raise OSError("connexion refusée à db.example:5432")

    def source_counts(self):
        self.ping()

        return self.rows


def http_client(fake, token=""):
    """Client de l'application HTTP d'un serveur créé avec `MCP_AUTH_TOKEN=token`."""

    with mock.patch.dict("os.environ", {"MCP_AUTH_TOKEN": token}):
        app = knowledge.create_server(fake).http_app()

    return TestClient(app)


def post_initialize(token, bearer):
    """Statut HTTP d'un `initialize` MCP, avec ou sans en-tête Authorization."""

    headers = dict(HEADERS)
    if bearer is not None:
        headers["Authorization"] = f"Bearer {bearer}"
    with http_client(FakeStore(), token) as client, contextlib.redirect_stderr(io.StringIO()):
        response = client.post("/mcp", json=INITIALIZE, headers=headers)

    return response.status_code


def without_descriptions(schema):
    """Copie du schéma sans les clés `description`, à toute profondeur."""

    if isinstance(schema, dict):
        return {k: without_descriptions(v) for k, v in schema.items() if k != "description"}
    if isinstance(schema, list):
        return [without_descriptions(v) for v in schema]

    return schema


async def list_tools():
    async with Client(knowledge.create_server(FakeStore())) as client:
        return await client.list_tools()


async def call(name, arguments, fake):
    # une erreur d'outil est journalisée sur stderr par fastmcp, hors de la réponse au client
    with contextlib.redirect_stderr(io.StringIO()):
        async with Client(knowledge.create_server(fake)) as client:
            return await client.call_tool(name, arguments, raise_on_error=False)


class SchemaTest(unittest.TestCase):
    def test_schema_without_descriptions(self):
        tools = asyncio.run(list_tools())
        actual = {
            tool.name: {"input": without_descriptions(tool.inputSchema), "output": without_descriptions(tool.outputSchema)}
            for tool in tools
        }

        self.assertEqual(actual, {
            "stats": {
                "input": {"additionalProperties": False, "properties": {}, "type": "object"},
                "output": {"additionalProperties": True, "type": "object"},
            },
        })

    def test_stats_docstring_announces_keys(self):
        tool = asyncio.run(list_tools())[0]

        self.assertIn("{docs, passages, sources}", tool.description)
        self.assertIn("[{source, docs, passages}]", tool.description)


class StatsTest(unittest.TestCase):
    def test_empty_base(self):
        result = asyncio.run(call("stats", {}, FakeStore()))

        self.assertFalse(result.is_error)
        self.assertEqual(result.structured_content, {"docs": 0, "passages": 0, "sources": []})

    def test_totals_sum_the_sources(self):
        rows = [
            {"source": "cours", "docs": 2, "passages": 5},
            {"source": "refs", "docs": 1, "passages": 3},
        ]
        result = asyncio.run(call("stats", {}, FakeStore(rows)))

        self.assertEqual(result.structured_content, {"docs": 3, "passages": 8, "sources": rows})

    def test_unreachable_base_is_error(self):
        result = asyncio.run(call("stats", {}, FakeStore(down=True)))

        self.assertTrue(result.is_error)


class HealthzTest(unittest.TestCase):
    def test_reachable_base_is_ok(self):
        with http_client(FakeStore()) as client:
            response = client.get("/healthz")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "service": "knowledge-mcp"})

    def test_unreachable_base_is_503_without_details(self):
        with http_client(FakeStore(down=True)) as client:
            response = client.get("/healthz")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["status"], "degraded")
        # sonde ouverte sans jeton : le message de la base (hôte, port) ne sort pas
        self.assertNotIn("db.example", response.text)

    def test_healthz_open_with_auth(self):
        with http_client(FakeStore(), "s3cret") as client:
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
    """C5/C6 : transport, écoute et base lus de l'environnement ; défaut = lancement en service."""

    def run_main(self, env):
        with mock.patch.dict("os.environ", env), mock.patch.object(knowledge, "create_server") as create, \
                mock.patch.object(store, "Store") as store_class:
            knowledge.main()

        return create, store_class

    def test_default_is_deployed_launch(self):
        # environnement vidé : aucune variable du poste ne masque les défauts
        with mock.patch.dict("os.environ", clear=True):
            create, store_class = self.run_main({})

        store_class.assert_called_once_with("")
        create.assert_called_once_with(store_class.return_value)
        create.return_value.run.assert_called_once_with(transport="http", host="0.0.0.0", port=8783)

    def test_stdio(self):
        create, _ = self.run_main({"MCP_TRANSPORT": "stdio"})

        create.return_value.run.assert_called_once_with(transport="stdio", show_banner=False)

    def test_http_host_port_and_dsn(self):
        env = {"MCP_HTTP_HOST": "127.0.0.1", "MCP_HTTP_PORT": "9001", "KNOWLEDGE_DB_DSN": "postgresql://tdd@db/knowledge"}
        create, store_class = self.run_main(env)

        store_class.assert_called_once_with("postgresql://tdd@db/knowledge")
        create.return_value.run.assert_called_once_with(transport="http", host="127.0.0.1", port=9001)


class SchemaSqlTest(unittest.TestCase):
    """schema.sql est rejoué sur la base de Chiron avant chaque ingestion : idempotent, sans toucher `chunks`."""

    sql = (ROOT / "servers" / "knowledge" / "schema.sql").read_text(encoding="utf-8")
    statements = [s.strip() for s in re.sub(r"--[^\n]*", "", sql).split(";") if s.strip()]

    def test_every_create_is_idempotent(self):
        for statement in self.statements:
            with self.subTest(statement=statement.split("\n")[0]):
                self.assertRegex(statement, r"^CREATE (EXTENSION|TABLE|INDEX) IF NOT EXISTS ")

    def test_chiron_table_never_named(self):
        self.assertNotRegex("\n".join(self.statements), r"\bchunks\b")

    def test_full_text_is_french_and_generated(self):
        self.assertIn("GENERATED ALWAYS AS (to_tsvector('french', content)) STORED", self.sql)

    def test_store_columns_exist(self):
        table = self.statements[1]

        self.assertTrue(table.startswith("CREATE TABLE IF NOT EXISTS passages ("))
        for column in ("source", "doc_path", "chunk_idx", "content", "embedding", "tsv"):
            with self.subTest(column=column):
                self.assertRegex(table, rf"\n\s*{column}\s")


class StoreTest(unittest.TestCase):
    def test_pool_opened_on_first_use_only(self):
        with mock.patch.object(store, "ConnectionPool") as pool_class:
            base = store.Store("postgresql://tdd@db/knowledge")
            pool_class.assert_not_called()
            base.ping()
            base.ping()

        pool_class.assert_called_once()
        self.assertEqual(pool_class.call_args.args, ("postgresql://tdd@db/knowledge",))

    def test_connections_are_read_only(self):
        with mock.patch.object(store, "ConnectionPool") as pool_class:
            store.Store("postgresql://tdd@db/knowledge").ping()
        conn = mock.Mock(read_only=False)
        pool_class.call_args.kwargs["configure"](conn)

        self.assertTrue(conn.read_only)


if __name__ == "__main__":
    unittest.main()
