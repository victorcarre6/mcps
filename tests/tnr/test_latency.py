"""Latence de l'arbre courant contre la référence de cette machine (data/tnr/latence.local.json).

À la demande seulement : `TNR_LATENCE=1 make tnr`. La référence, propre à la machine et ignorée
par git, s'écrit par `make tnr-latence-ref`. En cas de désaccord, le contrôle alterné
(`make tnr-latence`) décide.
"""
import json
import os
import statistics
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))

import latency  # noqa: E402


@unittest.skipUnless(os.environ.get("TNR_LATENCE"), "latence à la demande (TNR_LATENCE=1)")
class LatencyTest(unittest.TestCase):
    def median_ms(self, ids):
        times = latency.series(ids, trees=("current",))
        return statistics.median(times["current"]) * 1000

    def test_pas_plus_lent_que_la_reference_machine(self):
        self.assertTrue(latency.MACHINE_REF.exists(), "référence absente : make tnr-latence-ref")
        ref = json.loads(latency.MACHINE_REF.read_text(encoding="utf-8"))
        limit = ref["median_ms"] * (1 + ref["tolerance"])
        ids = latency.sample_ids()

        # seconde série seulement pour confirmer un dépassement
        observed = self.median_ms(ids)
        if observed > limit:
            observed = self.median_ms(ids)
        self.assertLessEqual(observed, limit, "médiane {0:.0f} ms > {1:.0f} ms".format(observed, limit))


if __name__ == "__main__":
    unittest.main()
