"""Génère le jeu complet TNR de Chiron : des cours **fictifs** (lexique inventé), graine fixe.

Sortie : data/tnr/cases.json, stable d'une exécution à l'autre.
- `units` : 60 documents, 10 par strate (format .md/.txt × taille vide/court/long),
  chacun avec sa version raccourcie (`text_v2`) et ses requêtes ;
- `corpus` : 6 documents (un par strate) pour les cas globaux take-all.
"""
import json
import random
from pathlib import Path

SEED = 1312
OUT = Path(__file__).with_name("cases.json")

SYLLABES = ["bro", "va", "tel", "qui", "zor", "ni", "pla", "mu", "dré", "ko", "sel", "fa", "gu", "rin", "té", "lo"]
VERBES = ["transforme", "stabilise", "précède", "absorbe", "module", "compense", "dissout", "réfléchit"]
LIAISONS = ["sous contrainte", "par paliers", "en régime lent", "au voisinage du seuil", "sans perte notable"]


def mot(rng):
    """Un mot inventé de 2 à 4 syllabes."""
    syllabes = rng.choices(SYLLABES, k=rng.randint(2, 4))

    return "".join(syllabes)


def phrase(rng, termes):
    """Une phrase de cours sur deux termes du thème, plus un mot inventé qui la rend unique."""
    sujet, objet = rng.sample(termes, 2)
    verbe = rng.choice(VERBES)
    liaison = rng.choice(LIAISONS)

    return f"Le {sujet} {verbe} le {objet} {liaison}, selon la règle de {mot(rng)}."


def sections(rng, n_sections, n_phrases):
    """Sections thématiques : chaque section a son propre lexique, d'où des ruptures de sens."""
    blocs = []
    for _ in range(n_sections):
        termes = [mot(rng) for _ in range(5)]
        titre = f"{termes[0].capitalize()} et {termes[1]}"
        corps = [phrase(rng, termes) for _ in range(rng.randint(*n_phrases))]
        blocs.append((titre, corps))

    return blocs


def rendre(blocs, fmt, titre_doc):
    """Texte du document : titres Markdown pour .md, paragraphes nus pour .txt."""
    lignes = [f"# {titre_doc}", ""] if fmt == "md" else [titre_doc.upper(), ""]
    for titre, corps in blocs:
        lignes += [f"## {titre}" if fmt == "md" else titre, ""]
        lignes += [" ".join(corps), ""]

    return "\n".join(lignes)


def document(rng, doc_id, fmt, taille, imbrique):
    """Un document avec sa version raccourcie et ses requêtes."""

    # chemin relatif, à la racine ou dans un sous-dossier
    nom = f"{doc_id}-{mot(rng)}.{fmt}"
    doc_path = f"module-{mot(rng)}/partie-{rng.randint(1, 3)}/{nom}" if imbrique else nom

    # vide : chaîne vide ou blancs seuls
    if taille == "vide":
        texte = rng.choice(["", "   \n\n  ", "\n"])
        return {
            "id": doc_id,
            "doc_path": doc_path,
            "format": fmt,
            "taille": taille,
            "imbrique": imbrique,
            "text": texte,
            "text_v2": texte,
            "queries": [f"{mot(rng)} {mot(rng)}"],
        }

    # court : une section ; long : plusieurs sections
    plan = ((1, 1), (2, 4)) if taille == "court" else ((rng.randint(3, 5), 0), (6, 10))
    blocs = sections(rng, plan[0][0], plan[1])
    titre_doc = f"Cours de {mot(rng)}"
    texte = rendre(blocs, fmt, titre_doc)

    # version raccourcie : première section seule, moitié des phrases
    premier_titre, premier_corps = blocs[0]
    moitie = premier_corps[: max(1, len(premier_corps) // 2)]
    texte_v2 = rendre([(premier_titre, moitie)], fmt, titre_doc)

    # requêtes : des mots d'une phrase du document
    phrase_cible = rng.choice(rng.choice(blocs)[1])
    mots = phrase_cible.rstrip(".").split()
    requete = " ".join(rng.sample(mots, 4))

    return {
        "id": doc_id,
        "doc_path": doc_path,
        "format": fmt,
        "taille": taille,
        "imbrique": imbrique,
        "text": texte,
        "text_v2": texte_v2,
        "queries": [requete],
    }


def main():
    """Écrit cases.json."""

    rng = random.Random(SEED)
    strates = [(fmt, taille) for fmt in ("md", "txt") for taille in ("vide", "court", "long")]

    # 10 unités par strate, une sur deux en sous-dossier
    units = []
    for fmt, taille in strates:
        for i in range(10):
            doc_id = f"u{len(units) + 1:02d}"
            units.append(document(rng, doc_id, fmt, taille, imbrique=i % 2 == 1))

    # corpus global : un document par strate
    corpus = [document(rng, f"g{n + 1:02d}", fmt, taille, imbrique=n % 2 == 1) for n, (fmt, taille) in enumerate(strates)]
    global_queries = [doc["queries"][0] for doc in corpus if doc["taille"] != "vide"]

    data = {
        "seed": SEED,
        "units": units,
        "corpus": corpus,
        "global_queries": global_queries,
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
