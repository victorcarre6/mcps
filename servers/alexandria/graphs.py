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


def load_graph(graph_file):
    """Nœuds et adjacence d'un fichier de graphe, avec la sémantique de `networkx.Graph` qu'Alexandria charge.

    Rend `(nodes, adjacency)` : `nodes[id]` = attributs, `adjacency[id][voisin]` = attributs de
    l'arête, partagés dans les deux sens. Un nœud ou une arête en double garde sa première
    position et prend les attributs de la dernière occurrence ; une arête vers un nœud absent
    est ignorée. Ordres d'itération = ordres de première insertion, comme networkx.
    """

    raw = json.loads(Path(graph_file).read_text(encoding="utf-8"))

    # nœuds : attributs mis à jour par les doublons, position de la première occurrence
    nodes = {}
    adjacency = {}
    for node in raw.get("nodes", []):
        attrs = {
            "type": node.get("type", ""),
            "description": node.get("description", ""),
            "source_doc": node.get("source_doc", ""),
        }
        nodes.setdefault(node["id"], {}).update(attrs)
        adjacency.setdefault(node["id"], {})

    # arêtes non orientées : un seul dict d'attributs pour les deux sens
    for edge in raw.get("edges", []):
        source, target = edge.get("source"), edge.get("target")
        if source not in nodes or target not in nodes:
            continue
        attrs = adjacency[source].get(target, {})
        attrs.update(relation=edge.get("relation", ""), weight=float(edge.get("weight", 1.0)))
        adjacency[source][target] = attrs
        adjacency[target][source] = attrs

    return nodes, adjacency


def counts(root, project):
    """Comptes d'entités, de relations et de communautés du graphe tel qu'Alexandria le charge."""

    paths = resolve(root, project)
    nodes, adjacency = load_graph(paths["graphrag"])
    relations = {frozenset((node, neighbor)) for node, neighbors in adjacency.items() for neighbor in neighbors}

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
