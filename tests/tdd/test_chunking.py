"""Successeur de `chiron/tests/test_chunk.py::test_empty_returns_no_chunks` (archivé dans `lab/archive/`) : découpage sans réseau."""
import unittest
from types import SimpleNamespace
from unittest import mock

import chiron_env  # noqa: F401 — environnement avant tout import de Chiron
import chunking


class ChunkTextTest(unittest.TestCase):
    def test_empty_and_blank_return_no_chunks_without_embedding(self):
        with mock.patch.object(chunking, "_splitter", side_effect=AssertionError("splitter appelé")):
            self.assertEqual(chunking.chunk_text(""), [])
            self.assertEqual(chunking.chunk_text("   \n\n  "), [])

    def test_nodes_are_stripped_and_blank_nodes_dropped(self):
        contents = ["  premier  ", "   ", "\nsecond\n"]
        nodes = [SimpleNamespace(get_content=lambda c=c: c) for c in contents]
        splitter = mock.Mock()
        splitter.get_nodes_from_documents.return_value = nodes

        with mock.patch.object(chunking, "_splitter", return_value=splitter):
            chunks = chunking.chunk_text("texte non vide")

        self.assertEqual(chunks, ["premier", "second"])

    def test_splitter_reads_semantic_settings(self):
        self.assertEqual(chunking._BUFFER, 1)
        self.assertEqual(chunking._THRESHOLD, 95)
        self.assertEqual(chunking._BASE_URL, "http://ollama-tdd:1")


if __name__ == "__main__":
    unittest.main()
