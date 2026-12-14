"""Contrôle de latence alterné : arbre de départ figé (lab/tnr-baseline/chiron/) contre arbre courant.

Un tour = l'échantillon data/tnr/ rejoué par le harnais (base pgvector éphémère, embeddings
factices) ; seule compte la durée des unités mesurée dans run_cases.py, imports et conteneur
exclus. Les deux arbres alternent sur N tours, après un tour de chauffe chacun ; le rapport
compare les médianes. Un dépassement de la tolérance n'est retenu qu'après une seconde série.

Usage : python tests/tnr/latency.py         → rapport JSON, code 1 si dépassement confirmé
        python tests/tnr/latency.py --ref   → écrit la référence machine data/tnr/latence.local.json
"""
import json
import os
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))

import harness  # noqa: E402

ROUNDS = 10
# bruit A/A mesuré (T4, 13:12, 3 séries) : médianes ≤ 0,7 %, tour isolé ≤ 26 %, CV 1,8–6 %
TOLERANCE = 0.10
BASELINE = harness.ROOT / "lab" / "tnr-baseline" / "chiron"
MACHINE_REF = harness.ROOT / "data" / "tnr" / "latence.local.json"
TREES = {
    "baseline": BASELINE,
    "current": (harness.ROOT / os.environ.get("CHIRON_DIR", "servers/chiron")).resolve(),
}


def sample_ids():
    return ",".join(json.loads((harness.ROOT / "data" / "tnr" / "sample.json").read_text(encoding="utf-8")))


def series(ids, trees=("baseline", "current"), rounds=ROUNDS):
    """Tours alternés après une chauffe par arbre : {arbre: [durées en s]}."""

    for tree in trees:
        harness.run(TREES[tree], ids)
    times = {tree: [] for tree in trees}
    for _ in range(rounds):
        for tree in trees:
            times[tree].append(harness.run(TREES[tree], ids)["seconds"])

    return times


def ratio(times):
    """Médiane courante / médiane de départ."""

    return statistics.median(times["current"]) / statistics.median(times["baseline"])


def summary(times):
    return {tree: round(statistics.median(values) * 1000, 1) for tree, values in times.items()}


def main():
    """Série alternée ; seconde série si la première dépasse la tolérance."""

    ids = sample_ids()
    first = series(ids)
    report = {"rounds": ROUNDS, "tolerance": TOLERANCE, "median_ms": summary(first), "ratio": round(ratio(first), 4)}
    exceeded = ratio(first) > 1 + TOLERANCE

    # confirmation d'un dépassement par une seconde série
    if exceeded:
        second = series(ids)
        report["confirmation"] = {"median_ms": summary(second), "ratio": round(ratio(second), 4)}
        exceeded = ratio(second) > 1 + TOLERANCE
    report["ok"] = not exceeded

    # référence machine : médiane de l'arbre courant, lue par test_latency.py
    if "--ref" in sys.argv:
        machine = {"median_ms": summary(first)["current"], "rounds": ROUNDS, "tolerance": TOLERANCE}
        MACHINE_REF.write_text(json.dumps(machine, indent=1) + "\n", encoding="utf-8")

    # logging
    log_content = json.dumps(report, indent=1)
    print(log_content)

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
