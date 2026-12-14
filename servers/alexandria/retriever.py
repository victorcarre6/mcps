"""Recherche locale et globale dans un graphe GraphRAG, par mots-clés, sans appel LLM.

Copie minimale du GraphRAGRetriever d'Alexandria, sans import :
    source : alexandria-web, backend/knowledge/graphrag/retriever.py, commit 80d7b63
    à resynchroniser à la main si Alexandria change ses sorties.
Écarts volontaires à l'origine :
- voie par mots-clés seulement : l'index sémantique (ChromaDB, embeddings Ollama) n'est pas copié ;
- `networkx.Graph` remplacé par deux dicts de même sémantique (`graphs.load_graph`) ;
- chemins résolus par `graphs.resolve` (projet validé, inconnu → ValueError) au lieu du registre ;
- fonctions synchrones, `project` requis, pas de cache : les fichiers sont relus à chaque appel.
Les textes rendus sont identiques à ceux de l'origine (références figées dans les tests).
"""
import json
import re

import graphs


def local_search(graphs_dir, project, query, top_k):
    """Entités du graphe les mieux notées pour `query` et leur contexte à un saut, en texte."""

    paths = graphs.resolve(graphs_dir, project)
    # ponytail: relit le graphe à chaque appel ; cache par chemin et mtime si la latence gêne
    nodes, adjacency = graphs.load_graph(paths["graphrag"])

    # ── Keyword search ────────────────────────────────────────────────────
    terms = _tokenize(query)
    if not terms:
        return f"GraphRAG Local Search — projet : {project}\nQuery vide ou invalide."

    scored: list[tuple[float, str]] = []
    for node_id, attrs in nodes.items():
        s = _score_node(node_id, attrs.get("description", ""), terms)
        if s > 0:
            scored.append((s, node_id))

    if not scored:
        return (
            f"GraphRAG Local Search — projet : {project}\n"
            f'Query : "{query}"\n'
            "Aucune entité correspondante trouvée dans le graphe de connaissances."
        )

    scored.sort(reverse=True)
    top_node_ids = [nid for _, nid in scored[:top_k]]

    # ── Construction du contexte 1-hop ────────────────────────────────────
    lines = [
        f"GraphRAG Local Search — projet : {project} [mots-clés]",
        f'Query : "{query}"',
        f"{len(top_node_ids)} entité(s) affichée(s) :\n",
    ]
    for rank, node_id in enumerate(top_node_ids, 1):
        attrs = nodes[node_id]
        neighbors: list[str] = []
        for nb in list(adjacency[node_id])[:6]:
            ed = adjacency[node_id][nb]
            rel = ed.get("relation", "?")
            w = ed.get("weight", 1.0)
            neighbors.append(f"→ {nb} [{rel}, w={w:.1f}]")

        lines.append(f"[{rank}] {node_id} ({attrs.get('type', '?')})")
        if attrs.get("description"):
            lines.append(f"    {attrs['description']}")
        if attrs.get("source_doc"):
            lines.append(f"    Source : {attrs['source_doc']}")
        if neighbors:
            lines.append(f"    Relations : {', '.join(neighbors)}")
        lines.append("")

    return "\n".join(lines).rstrip()


def global_search(graphs_dir, project, query):
    """Résumés de communautés notés pour `query`, du plus au moins pertinent, en texte.

    Scoring par résumé :
    - +3 par terme dans le titre (champ le plus discriminant)
    - +2 par terme dans un key_concept (substring bidirectionnel)
    - +1 par occurrence dans le corps du résumé

    Fallback : si aucun résumé ne score, retourne tous les résumés.
    """

    paths = graphs.resolve(graphs_dir, project)

    # résumés : fichier absent → aucun
    summaries: list[dict] = []
    if paths["summaries"].is_file():
        summaries = json.loads(paths["summaries"].read_text(encoding="utf-8"))

    if not summaries:
        return (
            f"GraphRAG Global Search — projet : {project}\n"
            "Aucun résumé de communauté disponible pour ce projet."
        )

    terms = _tokenize(query)
    scored = sorted(
        [(s, _score_summary(s, terms)) for s in summaries],
        key=lambda x: x[1],
        reverse=True,
    )
    relevant = [(s, sc) for s, sc in scored if sc > 0]
    if not relevant:
        relevant = [(s, 0) for s, _ in scored]  # fallback : tout retourner

    total = len(summaries)
    lines = [
        f"GraphRAG Global Search — projet : {project}",
        f'Query : "{query}"',
        f"{len(relevant)} résumé(s) de communauté pertinent(s) (sur {total} total) :\n",
    ]
    for summary, score in relevant:
        cid = summary.get("community_id", "?")
        title = summary.get("title", "Communauté sans titre")
        size = summary.get("size", "?")
        kc = summary.get("key_concepts", [])
        text = summary.get("summary", "")
        sc_label = f" (score : {score})" if score > 0 else ""

        lines.append(f"Communauté #{cid} : {title} ({size} concepts){sc_label}")
        if kc:
            lines.append(f"Concepts clés : {', '.join(kc)}")
        if text:
            lines.append(f"Résumé : {text}")
        lines.append("")

    return "\n".join(lines).rstrip()


# ── Helpers de scoring (copiés tels quels) ────────────────────────────────────


def _tokenize(text: str) -> list[str]:
    """Extrait les termes significatifs (lowercase, sans ponctuation, longueur ≥ 2)."""
    return [t for t in re.split(r"[\s,;.!?]+", text.lower()) if len(t) >= 2]


def _score_node(node_id: str, description: str, terms: list[str]) -> float:
    """Score un nœud : +2 si terme dans l'id, +1 si terme dans la description."""
    id_l = node_id.lower()
    desc_l = description.lower()
    return sum(2.0 * (t in id_l) + 1.0 * (t in desc_l) for t in terms)


def _score_summary(summary: dict, terms: list[str]) -> int:
    """Score un résumé de communauté pour la global_search."""
    title = summary.get("title", "").lower()
    text = summary.get("summary", "").lower()
    kcs = [kc.lower() for kc in summary.get("key_concepts", [])]
    score = 0
    for t in terms:
        score += 3 * (t in title)
        score += 2 * sum(t in kc or kc in t for kc in kcs)
        score += text.count(t)
    return score
