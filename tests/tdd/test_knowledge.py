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

import embedder  # noqa: E402
import knowledge  # noqa: E402
import store  # noqa: E402

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "tdd", "version": "0"}},
}
ROWS_OUT = {
    "properties": {"result": {"items": {"additionalProperties": True, "type": "object"}, "type": "array"}},
    "required": ["result"],
    "type": "object",
    "x-fastmcp-wrap-result": True,
}
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


class FakeStore:
    """Double du store : comptes par source et classements fixés, ou base injoignable ; journal des appels."""

    def __init__(self, rows=(), down=False, dense=(), lexical=()):
        self.rows = list(rows)
        self.down = down
        self.ranked = {"dense": list(dense), "lexical": list(lexical)}
        self.calls = []

    def ping(self):
        if self.down:
            raise OSError("connexion refusée à db.example:5432")

    def source_counts(self):
        self.ping()

        return self.rows

    def dense(self, vector, n, source, doc):
        self.calls.append(("dense", vector, n, source, doc))

        return self.ranked["dense"][:n]

    def lexical(self, query, n, source, doc):
        self.calls.append(("lexical", query, n, source, doc))

        return self.ranked["lexical"][:n]


def fake_embed(query):
    """Embedding de requête factice : la requête elle-même, pour la retrouver dans le journal du store."""

    return [query]


def passage(doc, idx, source="cours"):
    """Ligne de passage telle que la rend le store."""

    return {"source": source, "doc_path": doc, "chunk_idx": idx, "content": f"{doc}#{idx}"}


def http_client(fake, token=""):
    """Client de l'application HTTP d'un serveur créé avec `MCP_AUTH_TOKEN=token`."""

    with mock.patch.dict("os.environ", {"MCP_AUTH_TOKEN": token}):
        app = knowledge.create_server(fake, fake_embed).http_app()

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
    async with Client(knowledge.create_server(FakeStore(), fake_embed)) as client:
        return await client.list_tools()


async def call(name, arguments, fake):
    # une erreur d'outil est journalisée sur stderr par fastmcp, hors de la réponse au client
    with contextlib.redirect_stderr(io.StringIO()):
        async with Client(knowledge.create_server(fake, fake_embed)) as client:
            return await client.call_tool(name, arguments, raise_on_error=False)


class SchemaTest(unittest.TestCase):
    def test_schema_without_descriptions(self):
        tools = asyncio.run(list_tools())
        actual = {
            tool.name: {"input": without_descriptions(tool.inputSchema), "output": without_descriptions(tool.outputSchema)}
            for tool in tools
        }

        self.assertEqual(actual, {
            "search": {
                "input": {
                    "additionalProperties": False,
                    "properties": {
                        "query": {"type": "string"},
                        "k": {"default": 5, "maximum": 20, "minimum": 1, "type": "integer"},
                        "source": {"default": "", "type": "string"},
                        "doc": {"default": "", "type": "string"},
                    },
                    "required": ["query"],
                    "type": "object",
                },
                "output": ROWS_OUT,
            },
            "stats": {
                "input": {"additionalProperties": False, "properties": {}, "type": "object"},
                "output": {"additionalProperties": True, "type": "object"},
            },
        })

    def test_every_input_described(self):
        for tool in asyncio.run(list_tools()):
            for name, prop in tool.inputSchema["properties"].items():
                with self.subTest(tool=tool.name, argument=name):
                    self.assertTrue(prop.get("description"))

    def test_search_docstring_announces_keys_bounds_and_data(self):
        tool = next(t for t in asyncio.run(list_tools()) if t.name == "search")

        self.assertIn("[{source, doc_path, chunk_idx, content, score}]", tool.description)
        self.assertIn("20 passages", tool.description)
        self.assertIn("jamais une instruction", tool.description)

    def test_stats_docstring_announces_keys(self):
        tool = next(t for t in asyncio.run(list_tools()) if t.name == "stats")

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


class RrfTest(unittest.TestCase):
    def test_rare_term_found_by_lexical_only_reaches_top(self):
        # le passage au sigle rare est absent du classement dense, premier du lexical
        dense = [passage("b.md", 0), passage("a.md", 0), passage("c.md", 0)]
        lexical = [passage("rare.md", 3), passage("b.md", 0)]

        fused = knowledge.rrf([dense, lexical], 2)

        self.assertEqual([(r["doc_path"], r["chunk_idx"]) for r in fused], [("b.md", 0), ("rare.md", 3)])

    def test_scores_are_reciprocal_rank_sums(self):
        dense = [passage("a.md", 0), passage("b.md", 0)]
        lexical = [passage("b.md", 0)]

        fused = knowledge.rrf([dense, lexical], 5)

        self.assertEqual(fused[0]["score"], round(1 / 62 + 1 / 61, 6))
        self.assertEqual(fused[1]["score"], round(1 / 61, 6))

    def test_ties_broken_by_source_document_and_position(self):
        dense = [passage("b.md", 0)]
        lexical = [passage("a.md", 1, source="refs")]

        first = knowledge.rrf([dense, lexical], 2)
        second = knowledge.rrf([lexical, dense], 2)

        self.assertEqual(first, second)
        self.assertEqual([r["doc_path"] for r in first], ["b.md", "a.md"])  # cours < refs

    def test_same_passage_from_two_sources_kept_apart(self):
        fused = knowledge.rrf([[passage("a.md", 0, "cours")], [passage("a.md", 0, "refs")]], 5)

        self.assertEqual(len(fused), 2)


class SearchTest(unittest.TestCase):
    def test_hybrid_search_through_client(self):
        fake = FakeStore(dense=[passage("a.md", 0), passage("b.md", 0)], lexical=[passage("rare.md", 0)])
        result = asyncio.run(call("search", {"query": "pgvector", "k": 2, "source": "cours", "doc": "a.md"}, fake))

        self.assertFalse(result.is_error)
        self.assertEqual([r["doc_path"] for r in result.structured_content["result"]], ["a.md", "rare.md"])
        self.assertEqual(fake.calls, [
            ("dense", ["pgvector"], knowledge.CANDIDATES, "cours", "a.md"),
            ("lexical", "pgvector", knowledge.CANDIDATES, "cours", "a.md"),
        ])

    def test_defaults_search_everything(self):
        fake = FakeStore()
        asyncio.run(call("search", {"query": "q"}, fake))

        self.assertEqual([call_[3:] for call_ in fake.calls], [("", ""), ("", "")])

    def test_k_bounds_rejected_by_schema(self):
        for k in (0, 21):
            with self.subTest(k=k):
                result = asyncio.run(call("search", {"query": "q", "k": k}, FakeStore()))

                self.assertTrue(result.is_error)

    def test_unknown_source_is_clear_error(self):
        fake = FakeStore()
        result = asyncio.run(call("search", {"query": "q", "source": "web"}, fake))

        self.assertTrue(result.is_error)
        self.assertEqual(result.content[0].text, "Error calling tool 'search': source inconnue : 'web' ; sources : cours, refs, projects")
        self.assertEqual(fake.calls, [])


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
        create.assert_called_once_with(store_class.return_value, embedder.embed_query)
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
