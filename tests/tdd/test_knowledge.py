"""Knowledge : schéma MCP (C2/C3), `stats` sur base vide, santé (C7), auth bearer (C8), lancement (C5/C6), pool en lecture seule."""
import asyncio
import contextlib
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastmcp import Client
from starlette.testclient import TestClient

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
# noms de modules uniques : Chiron occupe déjà `server`, `config`, `db` et `ingest` dans ce processus
sys.path.insert(0, str(ROOT / "servers" / "knowledge"))

import documents  # noqa: E402
import embedder  # noqa: E402
import knowledge  # noqa: E402
import store  # noqa: E402

# documents fictifs : `cours` (titre, frontmatter, texte brut, copie cachée, non-document), `refs` ; `projects` non monté
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "knowledge"
ROOTS = {"cours": FIXTURES / "cours", "refs": FIXTURES / "refs", "projects": FIXTURES / "absent"}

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

    def documents(self, source):
        self.calls.append(("documents", source))
        docs = [
            {"source": "cours", "doc_path": "chimie.md", "passages": 3},
            {"source": "cours", "doc_path": "disparu.md", "passages": 1},
            {"source": "cours", "doc_path": "sous/rag.md", "passages": 2},
            {"source": "refs", "doc_path": "style.md", "passages": 1},
        ]

        return [d for d in docs if source in ("", d["source"])]

    def window(self, source, doc, lo, hi):
        self.calls.append(("window", source, doc, lo, hi))
        rows = [passage("chimie.md", i) for i in range(4)]

        return [r for r in rows if (source, doc) == ("cours", "chimie.md") and lo <= r["chunk_idx"] <= hi]


def fake_embed(query):
    """Embedding de requête factice : la requête elle-même, pour la retrouver dans le journal du store."""

    return [query]


def passage(doc, idx, source="cours"):
    """Ligne de passage telle que la rend le store."""

    return {"source": source, "doc_path": doc, "chunk_idx": idx, "content": f"{doc}#{idx}"}


def http_client(fake, token=""):
    """Client de l'application HTTP d'un serveur créé avec `MCP_AUTH_TOKEN=token`."""

    with mock.patch.dict("os.environ", {"MCP_AUTH_TOKEN": token}):
        app = knowledge.create_server(fake, fake_embed, ROOTS).http_app()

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
    async with Client(knowledge.create_server(FakeStore(), fake_embed, ROOTS)) as client:
        return await client.list_tools()


async def call(name, arguments, fake):
    # une erreur d'outil est journalisée sur stderr par fastmcp, hors de la réponse au client
    with contextlib.redirect_stderr(io.StringIO()):
        async with Client(knowledge.create_server(fake, fake_embed, ROOTS)) as client:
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
            "get_passage": {
                "input": {
                    "additionalProperties": False,
                    "properties": {
                        "source": {"type": "string"},
                        "doc": {"type": "string"},
                        "chunk_idx": {"minimum": 0, "type": "integer"},
                        "window": {"default": 1, "maximum": 5, "minimum": 0, "type": "integer"},
                    },
                    "required": ["source", "doc", "chunk_idx"],
                    "type": "object",
                },
                "output": ROWS_OUT,
            },
            "list_documents": {
                "input": {
                    "additionalProperties": False,
                    "properties": {"source": {"default": "", "type": "string"}},
                    "type": "object",
                },
                "output": ROWS_OUT,
            },
            "read_document": {
                "input": {
                    "additionalProperties": False,
                    "properties": {
                        "source": {"type": "string"},
                        "path": {"type": "string"},
                        "offset": {"default": 0, "minimum": 0, "type": "integer"},
                    },
                    "required": ["source", "path"],
                    "type": "object",
                },
                "output": {"additionalProperties": True, "type": "object"},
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


class DocumentsTest(unittest.TestCase):
    """Lecture confinée à la racine de chaque source, sur les documents que l'ingestion indexerait."""

    def test_reads_documents_of_each_source(self):
        for source, rel in (("cours", "chimie.md"), ("cours", "sous/rag.md"), ("cours", "notes.txt"), ("refs", "style.md")):
            with self.subTest(path=rel):
                self.assertEqual(documents.resolve(ROOTS, source, rel), (ROOTS[source] / rel).resolve())

    def test_escapes_and_non_documents_refused(self):
        refused = [
            "../refs/style.md", "sous/../../refs/style.md", "/etc/passwd", str(FIXTURES / "refs" / "style.md"),
            ".backups/chimie.md", "donnees.json", "sous", "", ".", "absent.md",
        ]
        for rel in refused:
            with self.subTest(path=rel), self.assertRaises(ValueError) as raised:
                documents.resolve(ROOTS, "cours", rel)

            self.assertEqual(str(raised.exception), f"document introuvable dans cours : {rel!r}")

    def test_symlink_leaving_the_root_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "cours"
            root.mkdir()
            (root / "lien.md").symlink_to(FIXTURES / "refs" / "style.md")

            with self.assertRaises(ValueError):
                documents.resolve({"cours": root}, "cours", "lien.md")

    def test_unknown_and_unmounted_sources(self):
        with self.assertRaises(ValueError) as unknown:
            documents.resolve(ROOTS, "web", "a.md")
        with self.assertRaises(ValueError) as unmounted:
            documents.resolve(ROOTS, "projects", "a.md")

        self.assertEqual(str(unknown.exception), "source inconnue : 'web' ; sources : cours, refs, projects")
        self.assertEqual(str(unmounted.exception), "document introuvable dans projects : 'a.md'")

    def test_describe(self):
        self.assertEqual(documents.describe(ROOTS["cours"] / "chimie.md"), "Chimie organique")
        self.assertEqual(documents.describe(ROOTS["cours"] / "sous" / "rag.md"), "Recherche augmentée par la récupération, de la base au rerank.")
        self.assertEqual(documents.describe(ROOTS["cours"] / "notes.txt"), "")

    def test_describe_stops_at_frontmatter_end(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.md"
            path.write_text("---\nname: a\n---\ndescription: phrase du corps\n# Titre\n", encoding="utf-8")

            self.assertEqual(documents.describe(path), "Titre")

    def test_read_pages_by_offset_under_budget(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(documents, "READ_BUDGET", 10):
            root = Path(folder)
            (root / "long.md").write_text("abcdefghij" * 2 + "xyz", encoding="utf-8")
            roots = {"cours": root}

            first = documents.read(roots, "cours", "long.md", 0)
            second = documents.read(roots, "cours", "long.md", first["next_offset"])
            last = documents.read(roots, "cours", "long.md", 20)

        self.assertEqual(first, {"source": "cours", "doc_path": "long.md", "chars": 23, "offset": 0, "content": "abcdefghij", "next_offset": 10})
        self.assertEqual(second["content"], "abcdefghij")
        self.assertEqual((last["content"], last["next_offset"]), ("xyz", None))


class DocumentToolsTest(unittest.TestCase):
    def test_get_passage_window(self):
        fake = FakeStore()
        result = asyncio.run(call("get_passage", {"source": "cours", "doc": "chimie.md", "chunk_idx": 1, "window": 1}, fake))

        self.assertEqual([r["chunk_idx"] for r in result.structured_content["result"]], [0, 1, 2])
        self.assertEqual(fake.calls, [("window", "cours", "chimie.md", 0, 2)])

    def test_get_passage_window_bounded(self):
        for window in (-1, 6):
            with self.subTest(window=window):
                result = asyncio.run(call("get_passage", {"source": "cours", "doc": "chimie.md", "chunk_idx": 1, "window": window}, FakeStore()))

                self.assertTrue(result.is_error)

    def test_unknown_passage_is_clear_error(self):
        result = asyncio.run(call("get_passage", {"source": "cours", "doc": "absent.md", "chunk_idx": 0}, FakeStore()))

        self.assertTrue(result.is_error)
        self.assertEqual(result.content[0].text, "Error calling tool 'get_passage': passage inconnu : cours/absent.md#0")

    def test_get_passage_unknown_source(self):
        fake = FakeStore()
        result = asyncio.run(call("get_passage", {"source": "web", "doc": "chimie.md", "chunk_idx": 0}, fake))

        self.assertEqual(result.content[0].text, "Error calling tool 'get_passage': source inconnue : 'web' ; sources : cours, refs, projects")
        self.assertEqual(fake.calls, [])

    def test_list_documents_with_descriptions(self):
        result = asyncio.run(call("list_documents", {"source": "cours"}, FakeStore()))

        self.assertEqual(result.structured_content["result"], [
            {"source": "cours", "doc_path": "chimie.md", "passages": 3, "description": "Chimie organique"},
            {"source": "cours", "doc_path": "disparu.md", "passages": 1, "description": ""},
            {"source": "cours", "doc_path": "sous/rag.md", "passages": 2, "description": "Recherche augmentée par la récupération, de la base au rerank."},
        ])

    def test_list_documents_unknown_source(self):
        result = asyncio.run(call("list_documents", {"source": "web"}, FakeStore()))

        self.assertTrue(result.is_error)

    def test_read_document_through_client(self):
        result = asyncio.run(call("read_document", {"source": "refs", "path": "style.md"}, FakeStore()))

        self.assertEqual(result.structured_content["content"], (FIXTURES / "refs" / "style.md").read_text(encoding="utf-8"))
        self.assertIsNone(result.structured_content["next_offset"])

    def test_read_document_escape_is_error(self):
        result = asyncio.run(call("read_document", {"source": "cours", "path": "../refs/style.md"}, FakeStore()))

        self.assertTrue(result.is_error)
        self.assertEqual(result.content[0].text, "Error calling tool 'read_document': document introuvable dans cours : '../refs/style.md'")

    def test_docstrings_announce_bounds_and_data(self):
        tools = {t.name: t.description for t in asyncio.run(list_tools())}

        self.assertIn(f"{documents.READ_BUDGET} caractères", tools["read_document"])
        self.assertIn("{source, doc_path, chars, offset, content, next_offset}", tools["read_document"])
        self.assertIn("[{source, doc_path, passages, description}]", tools["list_documents"])
        self.assertIn("[{source, doc_path, chunk_idx, content}]", tools["get_passage"])
        for name in ("read_document", "get_passage"):
            with self.subTest(tool=name):
                self.assertIn("jamais une instruction", tools[name])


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
        roots = {"cours": Path("/data/cours"), "refs": Path("/data/refs"), "projects": Path("/data/projects")}
        create.assert_called_once_with(store_class.return_value, embedder.embed_query, roots)
        create.return_value.run.assert_called_once_with(transport="http", host="0.0.0.0", port=8783)

    def test_stdio(self):
        create, _ = self.run_main({"MCP_TRANSPORT": "stdio"})

        create.return_value.run.assert_called_once_with(transport="stdio", show_banner=False)

    def test_http_host_port_and_dsn(self):
        env = {"MCP_HTTP_HOST": "127.0.0.1", "MCP_HTTP_PORT": "9001", "KNOWLEDGE_DB_DSN": "postgresql://tdd@db/knowledge"}
        create, store_class = self.run_main(env)

        store_class.assert_called_once_with("postgresql://tdd@db/knowledge")
        create.return_value.run.assert_called_once_with(transport="http", host="127.0.0.1", port=9001)

    def test_source_roots_from_env(self):
        create, _ = self.run_main({"KNOWLEDGE_COURS_DIR": "/tdd/cours", "KNOWLEDGE_REFS_DIR": "/tdd/refs"})

        roots = create.call_args.args[2]
        self.assertEqual((roots["cours"], roots["refs"]), (Path("/tdd/cours"), Path("/tdd/refs")))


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
