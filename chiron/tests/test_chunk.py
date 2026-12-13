"""Tests du découpage sémantique (chunking.py).

⚠️ Depuis le passage au SemanticSplitterNodeParser (LlamaIndex), le découpage **dépend d'un modèle
d'embedding (Ollama Gpuhost)** : plus de test unitaire pur. On vérifie ici :
- l'import du module (skip si llama-index absent) ;
- le court-circuit sur texte vide (aucun appel réseau) ;
- le découpage réel = test d'**intégration** (skip par défaut : nécessite Gpuhost + modèle nomic).
"""
import pytest

pytest.importorskip("llama_index.core", reason="llama-index non installé")

from chunking import chunk_text  # noqa: E402


def test_empty_returns_no_chunks():
    # court-circuit avant tout appel embed → exécutable hors-ligne
    assert chunk_text("") == []
    assert chunk_text("   \n\n  ") == []


@pytest.mark.skip(reason="intégration : nécessite Ollama Gpuhost + modèle nomic-embed-text-v2-moe")
def test_semantic_split_live():
    texte = (
        "La photosynthèse convertit la lumière en énergie chimique. "
        "Les chloroplastes captent les photons. "
        "Passons à un sujet sans rapport : la fiscalité des entreprises au Luxembourg. "
        "Le taux d'imposition y est compétitif."
    )
    chunks = chunk_text(texte)
    assert len(chunks) >= 1
    assert all(c.strip() for c in chunks)
