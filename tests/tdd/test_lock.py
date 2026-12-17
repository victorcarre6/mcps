"""Dépendances de knowledge : l'image installe le lock de test (C11, C12)."""
import subprocess
import unittest
from pathlib import Path

EXPORT = ["uv", "export", "--frozen", "--no-hashes", "--no-emit-project"]
ROOT = Path(__file__).resolve().parents[2]
KNOWLEDGE_DIR = ROOT / "servers" / "knowledge"


class LockTest(unittest.TestCase):
    def test_knowledge_image_lock_is_uv_export(self):
        exported = subprocess.run(EXPORT, cwd=ROOT, capture_output=True, text=True, check=True).stdout

        self.assertEqual((KNOWLEDGE_DIR / "requirements.lock").read_text(), exported)

    def test_knowledge_dockerfile_copies_every_module(self):
        # module ou schéma oublié dans le COPY explicite : l'image démarre, l'appel plante sur l'hôte
        dockerfile = (KNOWLEDGE_DIR / "Dockerfile").read_text()
        copy = [line.split()[1:-1] for line in dockerfile.splitlines() if line.startswith("COPY ") and line.rstrip().endswith("./")]
        shipped = sorted(p.name for p in KNOWLEDGE_DIR.iterdir() if p.suffix in (".py", ".sql"))

        self.assertEqual(copy, [shipped])

    def test_dockerfile_installs_lock_as_non_root(self):
        dockerfile = (KNOWLEDGE_DIR / "Dockerfile").read_text()
        instructions = [line.strip() for line in dockerfile.splitlines() if line.strip() and not line.startswith("#")]

        self.assertIn("RUN pip install --no-cache-dir -r requirements.lock", instructions)
        self.assertIn("ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1", instructions)
        self.assertIn("EXPOSE 8783", instructions)
        self.assertEqual([i for i in instructions if i.startswith("USER ")], ["USER nobody"])
        self.assertTrue(instructions[-1].startswith("CMD "))


if __name__ == "__main__":
    unittest.main()
