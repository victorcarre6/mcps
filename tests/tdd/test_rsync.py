"""deploy/rsync.sh : miroir du dépôt vers l'hôte, éprouvé entre deux dossiers temporaires (sans réseau)."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "deploy" / "rsync.sh"
if not SCRIPT.exists():  # dossiers locaux à l'hôte, jamais versionnés : absents d'un clone
    raise unittest.SkipTest("deploy/ absent")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@unittest.skipUnless(shutil.which("rsync"), "rsync absent")
class RsyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name) / "source"
        self.target = Path(self.tmp.name) / "target"

        # dépôt minimal : script, cible locale, code livré, suivi et tests hors livraison
        write(self.source / "deploy" / "rsync.sh", SCRIPT.read_text(encoding="utf-8"))
        write(self.source / "deploy" / "rsync.local.conf", f"{self.target}/\n")
        write(self.source / "deploy" / "mcphost" / "compose.yaml", "services: {}\n")
        write(self.source / "deploy" / "mcphost" / ".env", "PG_PASSWORD=source\n")
        write(self.source / "servers" / "knowledge" / "knowledge.py", "print()\n")
        (self.source / "servers" / "webcrawler").symlink_to("../../firecrawl/mcp")
        for internal in ("lab/docs/ELN.md", "tests/tdd/t.py", "data/tnr/refs.json", ".venv/bin/python", ".outil/etat"):
            write(self.source / internal, "interne\n")

        # hôte : secret propre et fichier périmé
        write(self.target / "deploy" / "mcphost" / ".env", "PG_PASSWORD=hote\n")
        write(self.target / "obsolete.py", "old\n")

    def sync(self, *options):
        return subprocess.run(["sh", str(self.source / "deploy" / "rsync.sh"), *options], capture_output=True, text=True)

    def test_mirror_keeps_host_secret_and_skips_internal(self):
        result = self.sync()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.target / "deploy" / "mcphost" / ".env").read_text(), "PG_PASSWORD=hote\n")
        self.assertTrue((self.target / "deploy" / "mcphost" / "compose.yaml").exists())
        self.assertTrue((self.target / "servers" / "knowledge" / "knowledge.py").exists())
        self.assertFalse((self.target / "obsolete.py").exists())
        for absent in ("servers/webcrawler", "lab", "tests", "data", ".venv", ".outil", "deploy/rsync.local.conf"):
            with self.subTest(absent=absent):
                self.assertFalse(Path(self.target, absent).is_symlink() or Path(self.target, absent).exists())

    def test_dry_run_sends_nothing(self):
        result = self.sync("-n", "--itemize-changes")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.target / "obsolete.py").exists())
        self.assertFalse((self.target / "servers").exists())

    def test_missing_target_config_fails_before_sending(self):
        (self.source / "deploy" / "rsync.local.conf").unlink()
        result = self.sync()

        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.target / "servers").exists())


if __name__ == "__main__":
    unittest.main()
