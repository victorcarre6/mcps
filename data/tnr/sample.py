"""Tire l'échantillon TNR de Chiron selon le plan figé (lab/docs/TDD-TNR.md, 13:12).

Plan : une unité par cellule (format × taille × emplacement, 12 cellules), dans l'ordre des
strates de generate.py, puis un complément aléatoire simple de 3 unités : 15 unités.
Sortie : data/tnr/sample.json (identifiants tirés, triés).
"""
import json
import random
from pathlib import Path

SEED = 1213
SIZE = 15
HERE = Path(__file__).parent


def cell(unit):
    """Cellule d'une unité, définie par la structure du document seule."""
    return (unit["format"], unit["taille"], unit["imbrique"])


def draw(units, rng):
    """Identifiants tirés selon le plan, avec le générateur `rng`."""

    # une unité par cellule, dans l'ordre d'apparition des cellules
    cells = {}
    for unit in units:
        cells.setdefault(cell(unit), []).append(unit["id"])
    chosen = [rng.choice(ids) for ids in cells.values()]

    # complément aléatoire simple sans remise
    rest = [unit["id"] for unit in units if unit["id"] not in chosen]
    chosen += rng.sample(rest, SIZE - len(chosen))

    return sorted(chosen)


def main():
    """Écrit sample.json."""

    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    sample = draw(cases["units"], random.Random(SEED))
    (HERE / "sample.json").write_text(json.dumps(sample) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
