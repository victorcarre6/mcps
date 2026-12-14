"""Successeur de `chiron/tests/test_chunk.py::test_empty_returns_no_chunks` (archivé dans `lab/archive/`) : découpage sans réseau."""
import unittest
from types import SimpleNamespace
from unittest import mock

import chiron_env  # noqa: F401 — environnement avant tout import de Chiron
import chunking
from llama_index.core.utils import get_tokenizer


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

    def test_oversized_semantic_chunk_split_under_token_cap(self):
        # le modèle d'embedding a 512 tokens de contexte : un fragment plus long serait tronqué
        long_text = " ".join(f"Phrase numéro {i} du cours de chimie organique." for i in range(400))
        nodes = [SimpleNamespace(get_content=lambda c=c: c) for c in ["court", long_text]]
        splitter = mock.Mock()
        splitter.get_nodes_from_documents.return_value = nodes

        with mock.patch.object(chunking, "_splitter", return_value=splitter):
            chunks = chunking.chunk_text("texte non vide")

        tokens = get_tokenizer()
        self.assertEqual(chunks[0], "court")
        self.assertGreater(len(chunks), 2)
        self.assertTrue(all(len(tokens(c)) <= 300 for c in chunks))  # sous les 512 de nomic, marge comprise
        self.assertEqual(" ".join(chunks[1:]).split(), long_text.split())  # rien de perdu

    def test_splitter_reads_semantic_settings(self):
        self.assertEqual(chunking._BUFFER, 1)
        self.assertEqual(chunking._THRESHOLD, 95)
        self.assertEqual(chunking._BASE_URL, "http://ollama-tdd:1")


if __name__ == "__main__":
    unittest.main()
