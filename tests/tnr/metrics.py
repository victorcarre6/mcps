"""Métriques TNR de Chiron, par unité puis agrégées, sur une sortie de harness.py.

Usage : python tests/tnr/metrics.py SORTIE_HARNAIS [REFERENCE]
- sans REFERENCE, `identique` compare la sortie à elle-même (100 %) ;
- imprime les métriques agrégées du jeu (JSON).
"""
import json
import sys
from pathlib import Path

# métriques par unité ; None = non applicable (document vide pour les scores)
GET_CHUNK_CASES = ("get_chunk_first", "get_chunk_last", "get_chunk_mid_w2")


def unit_metrics(result):
    """Métriques d'une unité à partir de son résultat normalisé."""

    hits = result["search_default_k"]
    window_rows = [len(result[case]) for case in GET_CHUNK_CASES]
    metrics = {
        "chunks_v1": len(result["ingest_v1"]),
        "chunks_v2": len(result["ingest_v2"]),
        "hits_defaut": len(hits),
        "score_top1": hits[0]["score"] if hits else None,
        "fenetre": sum(window_rows) / len(window_rows),
    }

    return metrics


def mean(values):
    """Moyenne des valeurs applicables, None si aucune."""
    applicable = [v for v in values if v is not None]

    return sum(applicable) / len(applicable) if applicable else None


def aggregate(output, reference, ids):
    """Métriques du jeu `ids` : moyennes des métriques unitaires, % d'empreintes identiques, healthz."""

    units = [output["units"][uid] for uid in ids]
    per_unit = [unit_metrics(unit["result"]) for unit in units]
    same = [output["units"][uid]["sha"] == reference["units"][uid]["sha"] for uid in ids]

    # une valeur par métrique unitaire, plus les métriques globales (take-all)
    values = {name: mean([m[name] for m in per_unit]) for name in per_unit[0]}
    values["identique"] = 100 * sum(same) / len(same)
    values["global_identique"] = 100.0 if output["global"]["sha"] == reference["global"]["sha"] else 0.0
    values["healthz_down_503"] = 100.0 if output["global"]["result"]["healthz_down"]["status_code"] == 503 else 0.0

    return values


def main():
    """Imprime les métriques agrégées d'une sortie de harnais."""

    output = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    reference_path = sys.argv[2] if len(sys.argv) > 2 else sys.argv[1]
    reference = json.loads(Path(reference_path).read_text(encoding="utf-8"))
    values = aggregate(output, reference, sorted(output["units"]))

    print(json.dumps(values, indent=1))


if __name__ == "__main__":
    main()
