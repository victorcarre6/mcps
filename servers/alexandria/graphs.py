"""Dossier des graphes GraphRAG d'Alexandria : découverte, résolution des fichiers et comptes.

`artifact_paths` est copié d'Alexandria, sans import :
    source : alexandria-web, backend/knowledge/graphrag/artifacts.py, commit 80d7b63
    à resynchroniser à la main si Alexandria change sa disposition.

Deux dispositions coexistent sous le dossier des graphes :
- plate (legacy) : raw_graphrags/graphrag_<projet>.json, communities/, summaries/, metadatas/ ;
- publiée : .published/<projet>/<génération>/…, génération courante dans .published/<projet>/current.json.
Un nom de projet ne sert à construire un chemin qu'après validation contre `list_projects`.
"""
import json
import re
from pathlib import Path


def artifact_paths(
    root: Path, doc_id: str, version: str | None = None
) -> dict[str, Path]:
    """Pin all artifact paths to the generation announced by the metadata file."""

    paths = {
        "metadata": root / "metadatas" / f"metadata_{doc_id}.json",
        "graphrag": root / "raw_graphrags" / f"graphrag_{doc_id}.json",
        "communities": root / "communities" / f"communities_{doc_id}.json",
        "summaries": root / "summaries" / f"summaries_{doc_id}.json",
        "html": root / "html_graphs" / f"graph_{doc_id}.html",
    }
    if version is None:
        marker = root / ".published" / doc_id / "current.json"
        try:
            version = json.loads(marker.read_text(encoding="utf-8"))[
                "artifact_generation"
            ]
        except FileNotFoundError:
            version = "legacy"

    if version == "legacy":
        return paths
    if not isinstance(version, str) or not re.fullmatch(r"[a-f0-9]{32}", version):
        raise ValueError("Invalid GraphRAG publication version")

    generation = root / ".published" / doc_id / version
    return {key: generation / path.name for key, path in paths.items()}


def _servable(root, project):
    """Vrai si le fichier de graphe de la publication courante de `project` existe."""

    try:
        graph_file = artifact_paths(root, project)["graphrag"]
    except ValueError:
        return False

    return graph_file.is_file()


def list_projects(root):
    """Noms triés des projets dont le graphe courant est lisible, plats ou publiés."""

    root = Path(root)

    # candidats : fichiers plats et marqueurs de publication
    flat = [path.name.removeprefix("graphrag_").removesuffix(".json") for path in root.glob("raw_graphrags/graphrag_*.json")]
    published = [path.parent.name for path in root.glob(".published/*/current.json")]
    candidates = sorted(set(flat) | set(published))

    return [project for project in candidates if _servable(root, project)]


def resolve(root, project):
    """Chemins des fichiers de `project` ; ValueError si le projet n'est pas listé."""

    available = list_projects(root)
    if project not in available:
        raise ValueError(f"graphe inconnu : '{project}' ; graphes disponibles : {', '.join(available)}")

    return artifact_paths(Path(root), project)


def counts(root, project):
    """Comptes d'entités, de relations et de communautés, comme le graphe chargé par Alexandria.

    Les entités sont les identifiants distincts ; une relation est une paire non orientée de
    nœuds présents (sémantique de `networkx.Graph`) ; les communautés viennent de leur fichier.
    """

    paths = resolve(root, project)
    raw = json.loads(paths["graphrag"].read_text(encoding="utf-8"))

    # graphe non orienté : doublons et arêtes vers un nœud absent ignorés
    nodes = {node["id"] for node in raw.get("nodes", [])}
    present = [edge for edge in raw.get("edges", []) if edge.get("source") in nodes and edge.get("target") in nodes]
    relations = {frozenset((edge["source"], edge["target"])) for edge in present}

    # communautés : fichier absent → 0
    communities = []
    if paths["communities"].is_file():
        communities = json.loads(paths["communities"].read_text(encoding="utf-8"))

    return {
        "project": project,
        "entities": len(nodes),
        "relations": len(relations),
        "communities": len(communities),
    }
