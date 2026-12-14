"""Non-régression qualité de Chiron : l'échantillon de data/tnr/ rejoué contre les références gelées.

Les références (full.json, refs.json) ne se régénèrent que par `make tnr-refs`. Une
différence ici se corrige dans le code, pas dans les références. Lancé par `make tnr`
(Docker requis : base pgvector éphémère).
"""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))

import harness  # noqa: E402
from metrics import aggregate  # noqa: E402

DATA = harness.ROOT / "data" / "tnr"
CODE_DIR = (harness.ROOT / os.environ.get("CHIRON_DIR", "servers/chiron")).resolve()


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def sha256(name):
    return hashlib.sha256((DATA / name).read_bytes()).hexdigest()


class QualityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.refs = load("refs.json")
        cls.full = load("full.json")
        cls.sample = load("sample.json")

    def replay(self, code_dir):
        """Rejoue l'échantillon (et les cas globaux) sur `code_dir`."""
        return harness.run(code_dir, ",".join(self.sample))

    def changed(self, output):
        """Unités de l'échantillon, puis `global`, dont l'empreinte diffère de full.json."""

        units = [uid for uid in self.sample if output["units"][uid]["sha"] != self.full["units"][uid]["sha"]]
        if output["global"]["sha"] != self.full["global"]["sha"]:
            units.append("global")

        return units

    def test_references_prises_sur_ces_donnees(self):
        self.assertEqual(sha256("cases.json"), self.refs["cases_sha256"])
        self.assertEqual(sha256("sample.json"), self.refs["sample_sha256"])

    def test_echantillon_identique_aux_references(self):
        output = self.replay(CODE_DIR)

        # empreintes unité par unité, puis métriques contre celles gelées
        self.assertEqual(self.changed(output), [])
        self.assertEqual(aggregate(output, self.full, self.sample), self.refs["sample"])

    def test_regressions_plantees_detectees(self):
        for number in harness.MUTATIONS:
            with self.subTest(mutation=number), tempfile.TemporaryDirectory(prefix="chiron-mut-") as tmp:
                code_dir = harness.mutate(CODE_DIR, number, Path(tmp))
                self.assertNotEqual(self.changed(self.replay(code_dir)), [])


if __name__ == "__main__":
    unittest.main()
