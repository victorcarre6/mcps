"""Découpage sémantique des documents, sous un plafond de tokens (repris de servers/chiron/chunking.py).

Même découpage que Chiron : les passages sont comparables un à un pendant la phase de parité.
Le splitter embedde des groupes de phrases (Ollama) et coupe aux ruptures de sens ; un fragment
trop long pour le modèle d'embedding est redécoupé en phrases.

Réglages (env, lus au premier découpage) : `OLLAMA_BASE_URL`, `EMBED_MODEL`,
`SEMANTIC_BUFFER_SIZE` (défaut 1), `SEMANTIC_BREAKPOINT_PCT` (défaut 95).
"""
import os
from functools import lru_cache

from llama_index.core import Document
from llama_index.core.node_parser import SemanticSplitterNodeParser, SentenceSplitter
from llama_index.embeddings.ollama import OllamaEmbedding

# plafond d'un passage (tokens tiktoken) : nomic a 512 tokens de contexte et compte plus de
# tokens sur le français ; 300 n'en dépasse aucun sur le corpus réel (relevé de Chiron, 14:12)
MAX_TOKENS = 300


@lru_cache
def semantic_splitter():
    """Splitter mémoïsé : un seul client d'embedding vers Ollama."""

    embed = OllamaEmbedding(
        model_name=os.environ.get("EMBED_MODEL", "nomic-embed-text-v2-moe"),
        base_url=os.environ.get("OLLAMA_BASE_URL", "http://gpuhost:11434"),
    )

    return SemanticSplitterNodeParser(
        buffer_size=int(os.environ.get("SEMANTIC_BUFFER_SIZE", "1")),
        breakpoint_percentile_threshold=int(os.environ.get("SEMANTIC_BREAKPOINT_PCT", "95")),
        embed_model=embed,
    )


def split(text):
    """Passages non vides de `text`, de MAX_TOKENS tokens au plus ; [] si le texte est vide ou blanc."""

    if not text.strip():
        return []

    # coupures sémantiques
    nodes = semantic_splitter().get_nodes_from_documents([Document(text=text)])
    contents = (node.get_content().strip() for node in nodes)
    semantic = [content for content in contents if content]

    # un fragment trop long pour le modèle est redécoupé en phrases sous le plafond
    capped = SentenceSplitter(chunk_size=MAX_TOKENS, chunk_overlap=0)
    pieces = [piece.strip() for chunk in semantic for piece in capped.split_text(chunk)]

    return [piece for piece in pieces if piece]
