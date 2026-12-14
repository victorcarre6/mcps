"""Ingestion de Chiron : sélection des fichiers (chemins cachés écartés), purge des documents absents."""
import contextlib
import dataclasses
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import chiron_env  # noqa: F401 — environnement avant tout import de Chiron
import ingest

# arborescence de cours fictive : vrais cours, puis métadonnées macOS, copies et marqueurs de synchro
KEPT = ["a.md", "notes.txt", "sous/b.md"]
HIDDEN = ["._a.md", "sous/._b.md", ".backups/a.md", ".stfolder/marqueur.txt", "sous/.brouillon.md"]


class IterFilesTest(unittest.TestCase):
    def test_hidden_paths_skipped(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in KEPT + HIDDEN + ["image.png"]:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("x", encoding="utf-8")

            found = [str(path.relative_to(root)) for path in ingest._iter_files(root)]

        self.assertEqual(sorted(found), sorted(KEPT))

    def test_hidden_root_itself_allowed(self):
        with tempfile.TemporaryDirectory(prefix=".racine-") as folder:
            root = Path(folder)
            (root / "a.md").write_text("x", encoding="utf-8")

            found = [path.name for path in ingest._iter_files(root)]

        self.assertEqual(found, ["a.md"])


class PurgeTest(unittest.TestCase):
    """Base simulée : les documents absents de la source sont retirés, une source vide est refusée."""

    def run_ingest(self, names):
        """Ingestion d'une source fictive ; requêtes SQL exécutées, dans l'ordre."""

        conn = mock.MagicMock()
        cursor = conn.cursor.return_value.__enter__.return_value
        vector = [0.0] * ingest.EMBED_DIM
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in names:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("x", encoding="utf-8")
            with mock.patch.object(ingest, "settings", dataclasses.replace(ingest.settings, source_path=str(root))), \
                    mock.patch.object(ingest, "_connect", return_value=conn), \
                    mock.patch.object(ingest, "chunk_text", return_value=["c"]), \
                    mock.patch.object(ingest, "embed_documents", return_value=[vector]), \
                    contextlib.redirect_stdout(io.StringIO()):
                ingest.ingest()

        return conn, cursor.execute.call_args_list

    def test_absent_documents_purged_after_indexing(self):
        conn, calls = self.run_ingest(["a.md", "sous/b.md", "._a.md"])
        last_sql, last_args = calls[-1].args

        self.assertEqual(last_sql, ingest._PURGE)
        self.assertEqual(sorted(last_args[0]), ["a.md", "sous/b.md"])
        self.assertTrue(conn.commit.called)

    def test_empty_source_refused_before_any_write(self):
        connect = mock.patch.object(ingest, "_connect").start()
        self.addCleanup(mock.patch.stopall)

        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(ingest, "settings", dataclasses.replace(ingest.settings, source_path=folder)):
            (Path(folder) / "._fantome.md").write_text("x", encoding="utf-8")
            with self.assertRaises(SystemExit):
                ingest.ingest()

        connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
