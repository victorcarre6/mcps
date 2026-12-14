"""Outils MCP et `/healthz` de Chiron, base et embeddings simulés."""
import asyncio
import contextlib
import io
import json
import unittest
from unittest import mock

import chiron_env  # noqa: F401 — environnement avant tout import de Chiron
import embed
import server

ROWS = [{"doc_path": "a.md", "chunk_idx": 0, "content": "x", "score": 0.9, "metadata": {}}]


def quiet(fn, *args, **kwargs):
    """Appelle un outil `@audited` en capturant sa ligne d'audit JSON (stderr)."""

    out = io.StringIO()
    with contextlib.redirect_stderr(out):
        result = fn(*args, **kwargs)

    return result, out.getvalue()


class SearchCoursesTest(unittest.TestCase):
    def setUp(self):
        self.embed = mock.patch.object(server, "embed_query", return_value=[0.1]).start()
        self.search = mock.patch.object(server.db, "search", return_value=ROWS).start()
        self.addCleanup(mock.patch.stopall)

    def test_default_k_and_empty_doc(self):
        result, _ = quiet(server.search_courses, "question")

        self.assertEqual(result, ROWS)
        self.embed.assert_called_once_with("question")
        self.search.assert_called_once_with([0.1], k=7, doc=None)

    def test_explicit_k_and_doc(self):
        quiet(server.search_courses, "question", k=2, doc="dir/b.md")

        self.search.assert_called_once_with([0.1], k=2, doc="dir/b.md")

    def test_audit_line(self):
        _, log = quiet(server.search_courses, query="q" * 100)
        entry = json.loads(log)

        self.assertEqual(entry["tool"], "search_courses")
        self.assertEqual(entry["outcome"], "OK")
        self.assertEqual(entry["args"]["query"], "q" * 80 + "…")


class OtherToolsTest(unittest.TestCase):
    def test_list_courses(self):
        docs = [{"doc_path": "a.md", "chunks": 3}]
        with mock.patch.object(server.db, "list_docs", return_value=docs):
            result, _ = quiet(server.list_courses)

        self.assertEqual(result, docs)

    def test_get_chunk_passes_window(self):
        with mock.patch.object(server.db, "get_chunk", return_value=ROWS) as get_chunk:
            quiet(server.get_chunk, "a.md", 4)
            quiet(server.get_chunk, "a.md", 4, window=2)

        self.assertEqual(get_chunk.call_args_list, [mock.call("a.md", 4, window=1), mock.call("a.md", 4, window=2)])

    def test_course_stats(self):
        with mock.patch.object(server.db, "stats", return_value={"chunks": 3, "docs": 1}):
            result, _ = quiet(server.course_stats)

        self.assertEqual(result, {"chunks": 3, "docs": 1})

    def test_error_is_audited_then_raised(self):
        with mock.patch.object(server.db, "stats", side_effect=RuntimeError("base")):
            out = io.StringIO()
            with contextlib.redirect_stderr(out), self.assertRaises(RuntimeError):
                server.course_stats()

        self.assertEqual(json.loads(out.getvalue())["outcome"], "ERROR")


class HealthzTest(unittest.TestCase):
    def test_ok(self):
        with mock.patch.object(server.db, "stats", return_value={"chunks": 3, "docs": 1}):
            response = asyncio.run(server.healthz(None))

        body = {"status": "ok", "service": "chiron-mcp", "chunks": 3, "docs": 1}
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.body), body)

    def test_db_down_is_503(self):
        with mock.patch.object(server.db, "stats", side_effect=OSError("injoignable")):
            response = asyncio.run(server.healthz(None))

        body = json.loads(response.body)
        self.assertEqual(response.status_code, 503)
        self.assertEqual((body["status"], body["error"]), ("degraded", "injoignable"))


class EmbedPrefixTest(unittest.TestCase):
    def test_query_and_document_prefixes(self):
        client = mock.Mock()
        client.embeddings.return_value = {"embedding": [0.5]}

        with mock.patch.object(embed, "_client", return_value=client):
            embed.embed_query("q")
            embed.embed_documents(["d1", "d2"])

        prompts = [c.kwargs["prompt"] for c in client.embeddings.call_args_list]
        self.assertEqual(prompts, ["search_query: q", "search_document: d1", "search_document: d2"])
        self.assertEqual({c.kwargs["model"] for c in client.embeddings.call_args_list}, {"modele-tdd"})


if __name__ == "__main__":
    unittest.main()
