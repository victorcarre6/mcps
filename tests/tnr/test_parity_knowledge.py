"""Parité de knowledge avec Chiron sur data/tnr/ : mêmes passages, et le passage attendu par Chiron dans le top-k de `search`.

Deux niveaux : le classement dense seul doit égaler celui de Chiron (mêmes passages, même ordre) ;
la recherche hybride doit garder le premier passage de Chiron dans son top-k (critère de la fiche),
la fusion avec le plein texte ayant le droit de réordonner le reste.

Les attendus sont les sorties gelées de Chiron (full.json, toutes les unités et les cas globaux), jamais
régénérées ici. Knowledge est rejoué avec le découpage et les embeddings factices de la TNR de Chiron
(run_cases.py), sur une base pgvector éphémère qui porte déjà la table de Chiron. Lancé par `make tnr`.
"""
import asyncio
import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))

import harness  # noqa: E402
import run_cases  # noqa: E402

sys.path.insert(0, str(harness.ROOT / "servers" / "knowledge"))
import embedder  # noqa: E402
import indexer  # noqa: E402
import knowledge  # noqa: E402
import splitter  # noqa: E402
import store  # noqa: E402

from fastmcp import Client  # noqa: E402

DATA = harness.ROOT / "data" / "tnr"
CHIRON_DIR = (harness.ROOT / os.environ.get("CHIRON_DIR", "servers/chiron")).resolve()
# k par défaut de Chiron dans la TNR (CHIRON_TOP_K de harness.worker_env)
TOP_K = 3
# réglages de découpage et d'embedding de la TNR de Chiron
ENV = {
    "EMBED_MODEL": "fake-embed",
    "EMBED_QUERY_PREFIX": "search_query: ",
    "EMBED_DOC_PREFIX": "search_document: ",
    "SEMANTIC_BUFFER_SIZE": "1",
    "SEMANTIC_BREAKPOINT_PCT": "95",
    "OLLAMA_BASE_URL": "http://127.0.0.1:9",
}


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def keys(rows):
    """(doc_path, chunk_idx, empreinte du contenu) d'une liste de passages, Chiron (normalisés) ou knowledge."""

    return [(r["doc_path"], r["chunk_idx"], r.get("content_sha") or sha(r["content"])) for r in rows]


class Knowledge:
    """Serveur knowledge sur la base éphémère et un dossier de cours temporaire."""

    def __init__(self, dsn, root):
        self.dsn = dsn
        self.root = root
        roots = {source: root.parent / source for source in store.SOURCES}
        self.base = store.Store(dsn)
        self.server = knowledge.create_server(self.base, embedder.embed_query, roots)

    def ingest(self, docs, key):
        """Remplace les cours par `docs` (texte `key`) et les ingère."""

        run_cases.write_docs(self.root, docs, key)
        with contextlib.redirect_stdout(io.StringIO()):
            indexer.ingest(lambda: run_cases.psycopg.connect(self.dsn), "cours", self.root, splitter.split, embedder.embed_documents)

    def dense(self, query, n, doc=""):
        """Classement dense seul : celui de Chiron, à comparer sans la fusion."""

        return self.base.dense(embedder.embed_query(query), n, "", doc)

    def passages(self):
        """Table des passages, comme `ingest_v1` de Chiron."""

        sql = "SELECT doc_path, chunk_idx, content FROM passages ORDER BY doc_path, chunk_idx"
        with run_cases.psycopg.connect(self.dsn) as conn:
            rows = conn.execute(sql).fetchall()

        return [(doc, idx, sha(content)) for doc, idx, content in rows]

    def call(self, tool, **arguments):
        """Résultat d'un outil par client MCP en mémoire ; None si l'outil rend une erreur."""

        async def run():
            async with Client(self.server) as client:
                return await client.call_tool(tool, arguments, raise_on_error=False)

        with contextlib.redirect_stderr(io.StringIO()):
            result = asyncio.run(run())
        if result.is_error:
            return None
        content = result.structured_content

        return content["result"] if "result" in content else content


class ParityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads((DATA / "cases.json").read_text(encoding="utf-8"))
        cls.full = json.loads((DATA / "full.json").read_text(encoding="utf-8"))

        # découpage et embeddings factices de la TNR de Chiron
        cls.patches = [
            mock.patch.dict("os.environ", ENV),
            mock.patch.object(splitter, "OllamaEmbedding", run_cases.FakeOllamaEmbedding),
            mock.patch.object(embedder, "client", run_cases.FakeOllamaClient),
        ]
        for patch in cls.patches:
            patch.start()
        splitter.semantic_splitter.cache_clear()

        # base éphémère, schéma de knowledge appliqué une fois
        cls.container, cls.dsn = harness.start_db(CHIRON_DIR)
        with run_cases.psycopg.connect(cls.dsn, autocommit=True) as conn:
            conn.execute(indexer.SCHEMA.read_text(encoding="utf-8"))
        cls.tmp = tempfile.TemporaryDirectory(prefix="knowledge-parite-")
        cls.kb = Knowledge(cls.dsn, Path(cls.tmp.name) / "cours")

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["docker", "rm", "-f", cls.container], capture_output=True)
        cls.tmp.cleanup()
        for patch in cls.patches:
            patch.stop()
        splitter.semantic_splitter.cache_clear()

    def truncate(self):
        with run_cases.psycopg.connect(self.dsn, autocommit=True) as conn:
            conn.execute("TRUNCATE passages")

    def assert_expected_in_top_k(self, expected, found, k):
        """Le premier passage de Chiron figure dans les `k` premiers de knowledge ; aucun passage si Chiron n'en rend aucun."""

        if not expected:
            self.assertEqual(found, [])
            return
        top = keys(found)[:k]
        self.assertIn(keys(expected)[0], top)

    def assert_window(self, expected, found):
        """Fenêtre identique ; Chiron rend [] là où knowledge rend l'erreur « passage inconnu »."""

        if not expected:
            self.assertIsNone(found)
            return
        self.assertEqual(keys(found), keys(expected))

    def test_units(self):
        for unit in self.cases["units"]:
            ref = self.full["units"][unit["id"]]["result"]
            doc = unit["doc_path"]
            query = unit["queries"][0]
            with self.subTest(unit=unit["id"]):
                self.truncate()

                # ingestion v1 : mêmes passages que Chiron
                self.kb.ingest([unit], "text")
                self.assertEqual(self.kb.passages(), keys(ref["ingest_v1"]))
                n_v1 = len(ref["ingest_v1"])
                last = max(n_v1 - 1, 0)

                # dense seul : mêmes passages que Chiron, dans le même ordre
                self.assertEqual(keys(self.kb.dense(query, TOP_K)), keys(ref["search_default_k"]))
                self.assertEqual(keys(self.kb.dense(query, 2, doc)), keys(ref["search_doc_k2"]))

                # hybride : passage attendu par Chiron dans le top-k (critère de la fiche)
                self.assert_expected_in_top_k(ref["search_default_k"], self.kb.call("search", query=query, k=TOP_K), TOP_K)
                self.assert_expected_in_top_k(ref["search_doc_k2"], self.kb.call("search", query=query, k=2, doc=doc), 2)
                self.assertEqual(self.kb.call("search", query=query, doc="absent.md"), [])

                # fenêtres, documents et compteurs
                self.assert_window(ref["get_chunk_first"], self.kb.call("get_passage", source="cours", doc=doc, chunk_idx=0))
                self.assert_window(ref["get_chunk_last"], self.kb.call("get_passage", source="cours", doc=doc, chunk_idx=last))
                self.assert_window(ref["get_chunk_mid_w2"], self.kb.call("get_passage", source="cours", doc=doc, chunk_idx=n_v1 // 2, window=2))
                listed = [(d["doc_path"], d["passages"]) for d in self.kb.call("list_documents")]
                self.assertEqual(listed, [(d["doc_path"], d["chunks"]) for d in ref["list_courses"]])
                stats = self.kb.call("stats")
                self.assertEqual((stats["passages"], stats["docs"]), (ref["course_stats"]["chunks"], ref["course_stats"]["docs"]))

                # ingestion v2 (raccourcie) : queue retirée comme chez Chiron
                self.kb.ingest([unit], "text_v2")
                self.assertEqual(self.kb.passages(), keys(ref["ingest_v2"]))
                self.assert_window(ref["get_chunk_old_last"], self.kb.call("get_passage", source="cours", doc=doc, chunk_idx=last))

    def test_global_corpus(self):
        ref = self.full["global"]["result"]
        self.truncate()

        self.kb.ingest(self.cases["corpus"], "text")

        self.assertEqual(self.kb.passages(), keys(ref["ingest"]))
        listed = [(d["doc_path"], d["passages"]) for d in self.kb.call("list_documents")]
        self.assertEqual(listed, [(d["doc_path"], d["chunks"]) for d in ref["list_courses"]])
        stats = self.kb.call("stats")
        self.assertEqual((stats["passages"], stats["docs"]), (ref["course_stats"]["chunks"], ref["course_stats"]["docs"]))
        for query, expected in zip(self.cases["global_queries"], ref["search"]):
            with self.subTest(query=query):
                self.assertEqual(keys(self.kb.dense(query, TOP_K)), keys(expected))
                self.assert_expected_in_top_k(expected, self.kb.call("search", query=query, k=TOP_K), TOP_K)


if __name__ == "__main__":
    unittest.main()
