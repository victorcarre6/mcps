"""Ingestion de knowledge sur doubles : refus avant connexion, ordre des opérations, purge bornée à la source, plafond de tokens."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from llama_index.core.utils import get_tokenizer

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
# noms de modules uniques : Chiron occupe déjà `ingest`, `chunking` et `embed` dans ce processus
sys.path.insert(0, str(ROOT / "servers" / "knowledge"))

import embedder  # noqa: E402
import indexer  # noqa: E402
import splitter  # noqa: E402

# arborescence fictive : vrais documents, puis métadonnées macOS, copies et marqueurs de synchro
KEPT = ["a.md", "notes.txt", "sous/b.md"]
HIDDEN = ["._a.md", "sous/._b.md", ".backups/a.md", ".stfolder/marqueur.txt", "sous/.brouillon.md"]


class FakeConn:
    """Connexion simulée : journal des opérations, dans l'ordre."""

    names = {indexer.UPSERT: "upsert", indexer.PRUNE: "prune", indexer.PURGE: "purge"}

    def __init__(self):
        self.ops = []

    def execute(self, sql, params=None):
        name = self.names.get(sql, "schema" if sql == indexer.SCHEMA.read_text(encoding="utf-8") else sql)
        self.ops.append((name, params))

        return SimpleNamespace(rowcount=4)

    def commit(self):
        self.ops.append(("commit", None))

    def close(self):
        self.ops.append(("close", None))


def write_tree(root, files):
    """Écrit `files` ({chemin relatif: texte}) sous `root`."""

    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def split_words(text):
    return text.split()


def embed_zeros(passages):
    return [[0.0] * indexer.DIM for _ in passages]


def run_ingest(files, source="cours", embed=embed_zeros):
    """Ingestion d'un dossier fictif ; rend (résultat, connexion simulée)."""

    conn = FakeConn()
    with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
        root = Path(folder)
        write_tree(root, files)
        result = indexer.ingest(lambda: conn, source, root, split_words, embed)

    return result, conn


class IterFilesTest(unittest.TestCase):
    def test_hidden_paths_skipped(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write_tree(root, {name: "x" for name in KEPT + HIDDEN + ["image.png"]})

            found = [str(path.relative_to(root)) for path in indexer.iter_files(root)]

        self.assertEqual(sorted(found), sorted(KEPT))


class RefusalTest(unittest.TestCase):
    """Aucune connexion, donc aucune purge, quand la source est douteuse."""

    def assert_refused(self, root, source="cours"):
        connect = mock.Mock(side_effect=AssertionError("connexion ouverte"))
        with self.assertRaises(SystemExit):
            indexer.ingest(connect, source, root, split_words, embed_zeros)

        connect.assert_not_called()

    def test_empty_source_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            write_tree(Path(folder), {name: "x" for name in HIDDEN + ["image.png"]})
            self.assert_refused(Path(folder))

    def test_missing_dir_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assert_refused(Path(folder) / "absent")

    def test_unknown_source_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            write_tree(Path(folder), {"a.md": "x"})
            self.assert_refused(Path(folder), source="../cours")


class OrderTest(unittest.TestCase):
    def test_operations_in_order(self):
        result, conn = run_ingest({"a.md": "un deux", "vide.md": "  \n", "sous/b.txt": "trois"})

        vector = str([0.0] * indexer.DIM)
        self.assertEqual(conn.ops, [
            ("schema", None),
            ("commit", None),
            ("upsert", ("cours", "a.md", 0, "un", vector)),
            ("upsert", ("cours", "a.md", 1, "deux", vector)),
            ("prune", ("cours", "a.md", 2)),
            ("commit", None),
            # document vidé : tous ses passages retirés
            ("prune", ("cours", "vide.md", 0)),
            ("commit", None),
            ("upsert", ("cours", "sous/b.txt", 0, "trois", vector)),
            ("prune", ("cours", "sous/b.txt", 1)),
            ("commit", None),
            # purge en dernier, bornée à la source ingérée
            ("purge", ("cours", ["a.md", "vide.md", "sous/b.txt"])),
            ("commit", None),
            ("close", None),
        ])
        self.assertEqual(result, {"docs": 3, "passages": 3, "purged": 4})

    def test_purge_scoped_to_source(self):
        _, conn = run_ingest({"r.md": "x"}, source="refs")

        self.assertEqual(conn.ops[-3], ("purge", ("refs", ["r.md"])))
        self.assertIn("source = %s", indexer.PURGE)

    def test_empty_document_not_embedded(self):
        embed = mock.Mock(side_effect=embed_zeros)
        run_ingest({"a.md": "un", "vide.md": ""}, embed=embed)

        embed.assert_called_once_with(["un"])

    def test_wrong_dimension_stops_before_purge(self):
        conn = FakeConn()
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(SystemExit):
            write_tree(Path(folder), {"a.md": "un"})
            indexer.ingest(lambda: conn, "cours", Path(folder), split_words, lambda p: [[0.0] * 3 for _ in p])

        names = [name for name, _ in conn.ops]
        self.assertNotIn("purge", names)
        self.assertNotIn("upsert", names)
        self.assertEqual(names[-1], "close")

    def test_dim_matches_schema(self):
        self.assertIn(f"vector({indexer.DIM})", indexer.SCHEMA.read_text(encoding="utf-8"))


class MainTest(unittest.TestCase):
    def test_source_and_path_from_env(self):
        env = {"KNOWLEDGE_SOURCE": "refs", "KNOWLEDGE_SOURCE_PATH": "/tdd/refs", "KNOWLEDGE_DB_DSN": "dbname=tdd"}
        with mock.patch.dict("os.environ", env), mock.patch.object(indexer, "ingest") as ingest, \
                mock.patch.object(indexer.psycopg, "connect") as connect:
            indexer.main()
            args = ingest.call_args.args
            args[0]()

        self.assertEqual(args[1:], ("refs", Path("/tdd/refs"), splitter.split, embedder.embed_documents))
        connect.assert_called_once_with("dbname=tdd")

    def test_defaults(self):
        with mock.patch.dict("os.environ", clear=True), mock.patch.object(indexer, "ingest") as ingest:
            indexer.main()

        self.assertEqual(ingest.call_args.args[1:3], ("cours", Path("/data/cours")))


class SplitterTest(unittest.TestCase):
    def test_blank_text_without_embedding(self):
        with mock.patch.object(splitter, "semantic_splitter", side_effect=AssertionError("splitter appelé")):
            self.assertEqual(splitter.split(""), [])
            self.assertEqual(splitter.split("   \n\n  "), [])

    def test_oversized_chunk_split_under_token_cap(self):
        # le modèle d'embedding a 512 tokens de contexte : un passage plus long serait tronqué
        long_text = " ".join(f"Phrase numéro {i} du cours de chimie organique." for i in range(400))
        nodes = [SimpleNamespace(get_content=lambda c=c: c) for c in ["  court  ", "   ", long_text]]
        semantic = mock.Mock()
        semantic.get_nodes_from_documents.return_value = nodes

        with mock.patch.object(splitter, "semantic_splitter", return_value=semantic):
            passages = splitter.split("texte non vide")

        tokens = get_tokenizer()
        self.assertEqual(passages[0], "court")
        self.assertGreater(len(passages), 2)
        self.assertTrue(all(len(tokens(p)) <= 300 for p in passages))
        self.assertEqual(" ".join(passages[1:]).split(), long_text.split())  # rien de perdu


class EmbedderTest(unittest.TestCase):
    def test_document_prefix_model_and_truncation(self):
        fake = mock.Mock()
        fake.embed.return_value = {"embeddings": [[1.0], [2.0]]}
        env = {"EMBED_MODEL": "modele-tdd", "EMBED_DOC_PREFIX": "doc: "}
        with mock.patch.dict("os.environ", env), mock.patch.object(embedder, "client", return_value=fake):
            vectors = embedder.embed_documents(["a", "b"])

        self.assertEqual(vectors, [[1.0], [2.0]])
        fake.embed.assert_called_once_with(model="modele-tdd", input=["doc: a", "doc: b"], truncate=True)

    def test_query_prefix(self):
        fake = mock.Mock()
        fake.embed.return_value = {"embeddings": [[3.0]]}
        env = {"EMBED_MODEL": "modele-tdd", "EMBED_QUERY_PREFIX": "question: "}
        with mock.patch.dict("os.environ", env), mock.patch.object(embedder, "client", return_value=fake):
            vector = embedder.embed_query("a")

        self.assertEqual(vector, [3.0])
        fake.embed.assert_called_once_with(model="modele-tdd", input=["question: a"], truncate=True)


if __name__ == "__main__":
    unittest.main()
