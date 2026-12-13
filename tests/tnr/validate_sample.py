"""Validation statistique de l'échantillon TNR de Chiron (item D4), selon le plan figé du 13:12.

Critères :
- couverture : au moins 2 unités par strate et 1 par cellule ;
- intervalle à 95 % : chaque métrique de l'échantillon est dans [P2,5 ; P97,5] de B tirages du
  même plan dans le jeu complet (unités de data/tnr/full.json) ;
- sensibilité : pour chaque régression plantée, chaque métrique qui varie sur le jeu complet varie
  dans le même sens sur l'échantillon ; `identique` passe sous 100 % pour les régressions 1 à 5.
Rejoue le harnais (code courant sur l'échantillon, puis chaque mutation sur le jeu complet et sur
l'échantillon). Rapport JSON sur stdout ; code de retour 0 si tous les critères passent.
"""
import json
import random
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TNR = ROOT / "data" / "tnr"
sys.path.insert(0, str(TNR))
sys.path.insert(0, str(Path(__file__).parent))

from harness import MUTATIONS  # noqa: E402
from metrics import aggregate  # noqa: E402
from sample import SEED, cell, draw  # noqa: E402

B = 1000
INTERVAL_METRICS = ("chunks_v1", "chunks_v2", "hits_defaut", "score_top1", "fenetre", "identique")
SENSITIVITY_METRICS = INTERVAL_METRICS + ("global_identique", "healthz_down_503")


def run_harness(workdir, name, mutation, ids):
    """Une passe du harnais ; rend sa sortie JSON."""

    out = workdir / f"{name}.json"
    command = [sys.executable, str(Path(__file__).with_name("harness.py")), "--ids", ids, "--out", str(out)]
    if mutation:
        command += ["--mutation", str(mutation)]
    subprocess.run(command, check=True, stderr=subprocess.DEVNULL)

    return json.loads(out.read_text(encoding="utf-8"))


def percentile(values, q):
    """Percentile par rang (valeurs triées)."""
    ordered = sorted(values)

    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def direction(before, after):
    """Sens de variation : -1, 0, +1, ou `absent` si la métrique devient non applicable."""

    if after is None and before is not None:
        return "absent"
    if after is None or before is None:
        return 0
    delta = after - before

    return 0 if abs(delta) < 1e-12 else (1 if delta > 0 else -1)


def coverage(units, sample_ids):
    """Unités par strate et nombre de cellules couvertes."""

    by_id = {unit["id"]: unit for unit in units}
    strata = Counter((by_id[i]["format"], by_id[i]["taille"]) for i in sample_ids)
    cells = {cell(by_id[i]) for i in sample_ids}
    all_cells = {cell(unit) for unit in units}
    ok = min(strata.values()) >= 2 and len(strata) == 6 and cells == all_cells
    report = {
        "par_strate": {f"{f} x {t}": n for (f, t), n in strata.items()},
        "cellules": f"{len(cells)}/{len(all_cells)}",
        "ok": ok,
    }

    return report


def interval(units, full, sample_ids):
    """Valeur de l'échantillon face à [P2,5 ; P97,5] des B tirages du plan."""

    draws = [aggregate(full, full, draw(units, random.Random(SEED * 1000 + b))) for b in range(B)]
    sample_values = aggregate(full, full, sample_ids)
    report = {}
    for name in INTERVAL_METRICS:
        low = percentile([d[name] for d in draws], 0.025)
        high = percentile([d[name] for d in draws], 0.975)
        value = sample_values[name]
        report[name] = {"echantillon": value, "p2_5": low, "p97_5": high, "ok": low <= value <= high}

    return report


def sensitivity(workdir, full, sample_ids):
    """Chaque régression : sens de variation sur le jeu complet, puis sur l'échantillon."""

    all_ids = sorted(full["units"])
    base_full = aggregate(full, full, all_ids)
    base_sample = aggregate(full, full, sample_ids)
    report = {}
    for number in MUTATIONS:
        mutated_full = run_harness(workdir, f"m{number}-full", number, "all")
        mutated_sample = run_harness(workdir, f"m{number}-sample", number, ",".join(sample_ids))
        values_full = aggregate(mutated_full, full, all_ids)
        values_sample = aggregate(mutated_sample, full, sample_ids)

        # une ligne par métrique qui bouge sur le jeu complet
        moved = {}
        for name in SENSITIVITY_METRICS:
            sense_full = direction(base_full[name], values_full[name])
            if sense_full == 0:
                continue
            sense_sample = direction(base_sample[name], values_sample[name])
            moved[name] = {"complet": sense_full, "echantillon": sense_sample, "ok": sense_full == sense_sample}

        identity_drop = values_sample["identique"] < 100 if number <= 5 else True
        ok = bool(moved) and identity_drop and all(m["ok"] for m in moved.values())
        report[number] = {"metriques": moved, "identique_echantillon": values_sample["identique"], "ok": ok}

    return report


def main():
    """Rejoue, évalue les critères, imprime le rapport."""

    cases = json.loads((TNR / "cases.json").read_text(encoding="utf-8"))
    full = json.loads((TNR / "full.json").read_text(encoding="utf-8"))
    sample_ids = json.loads((TNR / "sample.json").read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory(prefix="chiron-validate-") as tmp:
        workdir = Path(tmp)

        # rejeu du code courant sur l'échantillon : mêmes empreintes que le jeu complet
        replay = run_harness(workdir, "sample", None, ",".join(sample_ids))
        replay_same = all(replay["units"][i]["sha"] == full["units"][i]["sha"] for i in sample_ids)
        replay_same = replay_same and replay["global"]["sha"] == full["global"]["sha"]

        report = {
            "rejeu_identique": replay_same,
            "couverture": coverage(cases["units"], sample_ids),
            "intervalle": interval(cases["units"], full, sample_ids),
            "sensibilite": sensitivity(workdir, full, sample_ids),
        }

    checks = [
        replay_same,
        report["couverture"]["ok"],
        all(item["ok"] for item in report["intervalle"].values()),
        all(item["ok"] for item in report["sensibilite"].values()),
    ]
    report["ok"] = all(checks)
    print(json.dumps(report, indent=1, ensure_ascii=False))

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
