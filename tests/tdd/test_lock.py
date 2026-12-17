"""Dépendances de Chiron et de knowledge : le lock de test reprend `requirements.txt`, les images installent le lock (C11, C12)."""
import re
import subprocess
import tomllib
import unittest

import chiron_env

EXPORT = ["uv", "export", "--frozen", "--no-hashes", "--no-emit-project"]
KNOWLEDGE_DIR = chiron_env.ROOT / "servers" / "knowledge"


def normalize(requirement):
    """Forme comparable d'une exigence : sans espaces, nom en minuscules, `_` → `-`."""

    compact = re.sub(r"\s+", "", requirement)
    name, rest = re.match(r"([A-Za-z0-9_.-]+)(.*)", compact).groups()

    return name.lower().replace("_", "-") + rest


class LockTest(unittest.TestCase):
    def test_pyproject_matches_requirements(self):
        lines = (chiron_env.CHIRON_DIR / "requirements.txt").read_text().splitlines()
        stripped = [line.split("#")[0].strip() for line in lines]
        requirements = {normalize(line) for line in stripped if line}

        pyproject = tomllib.loads((chiron_env.ROOT / "pyproject.toml").read_text())
        locked = {normalize(dep) for dep in pyproject["project"]["dependencies"]}

        self.assertEqual(locked, requirements)


    def test_image_lock_is_uv_export(self):
        exported = subprocess.run(EXPORT, cwd=chiron_env.ROOT, capture_output=True, text=True, check=True).stdout

        self.assertEqual((chiron_env.CHIRON_DIR / "requirements.lock").read_text(), exported)

    def test_knowledge_image_lock_is_uv_export(self):
        exported = subprocess.run(EXPORT, cwd=chiron_env.ROOT, capture_output=True, text=True, check=True).stdout

        self.assertEqual((KNOWLEDGE_DIR / "requirements.lock").read_text(), exported)

    def test_knowledge_dockerfile_copies_every_module(self):
        # module ou schéma oublié dans le COPY explicite : l'image démarre, l'appel plante sur l'hôte
        dockerfile = (KNOWLEDGE_DIR / "Dockerfile").read_text()
        copy = [line.split()[1:-1] for line in dockerfile.splitlines() if line.startswith("COPY ") and line.rstrip().endswith("./")]
        shipped = sorted(p.name for p in KNOWLEDGE_DIR.iterdir() if p.suffix in (".py", ".sql"))

        self.assertEqual(copy, [shipped])

    def test_dockerfile_installs_lock_as_non_root(self):
        for server, port in ((chiron_env.CHIRON_DIR, "8782"), (KNOWLEDGE_DIR, "8783")):
            dockerfile = (server / "Dockerfile").read_text()
            instructions = [line.strip() for line in dockerfile.splitlines() if line.strip() and not line.startswith("#")]
            with self.subTest(server=server.name):
                self.assertIn("RUN pip install --no-cache-dir -r requirements.lock", instructions)
                self.assertIn("ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1", instructions)
                self.assertIn(f"EXPOSE {port}", instructions)
                self.assertEqual([i for i in instructions if i.startswith("USER ")], ["USER nobody"])
                self.assertTrue(instructions[-1].startswith("CMD "))


if __name__ == "__main__":
    unittest.main()
