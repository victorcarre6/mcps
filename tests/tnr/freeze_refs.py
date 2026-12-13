"""Régénère les références TNR gelées de Chiron : data/tnr/full.json et data/tnr/refs.json.

Commande unique : `make tnr-refs`. Jamais appelée par une autre cible : une régression se
corrige dans le code, pas dans la référence.
- full.json : sortie du harnais sur le jeu complet (code de $CHIRON_DIR) ;
- refs.json : sha256 des données (cases.json, sample.json) et métriques du jeu complet et de
  l'échantillon.
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TNR = ROOT / "data" / "tnr"
sys.path.insert(0, str(Path(__file__).parent))

from metrics import aggregate  # noqa: E402


def sha256(path):
    """sha256 d'un fichier."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    """Rejoue le jeu complet, puis écrit full.json et refs.json."""

    # jeu complet sur le code courant
    full_path = TNR / "full.json"
    command = [sys.executable, str(Path(__file__).with_name("harness.py")), "--out", str(full_path)]
    subprocess.run(command, check=True, stderr=subprocess.DEVNULL)
    full = json.loads(full_path.read_text(encoding="utf-8"))

    # empreintes des données et métriques gelées
    sample_ids = json.loads((TNR / "sample.json").read_text(encoding="utf-8"))
    refs = {
        "cases_sha256": sha256(TNR / "cases.json"),
        "sample_sha256": sha256(TNR / "sample.json"),
        "full": aggregate(full, full, sorted(full["units"])),
        "sample": aggregate(full, full, sample_ids),
    }
    (TNR / "refs.json").write_text(json.dumps(refs, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
