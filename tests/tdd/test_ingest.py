"""Sélection des fichiers ingérés par Chiron : cours .md/.txt, chemins cachés écartés."""
import tempfile
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
