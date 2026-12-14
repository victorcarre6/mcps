"""Disposition du monorepo : la source des serveurs est ici, plus aucun miroir tiré d'un hôte."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class LayoutTest(unittest.TestCase):
    def test_pull_script_archived_not_active(self):
        self.assertFalse((ROOT / "pull.sh").exists())
        self.assertTrue((ROOT / "lab" / "archive" / "pull.sh").exists())

    def test_docs_do_not_tell_to_pull(self):
        for name in ("README.md", "AGENTS.md"):
            with self.subTest(doc=name):
                self.assertNotIn("./pull.sh", (ROOT / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
