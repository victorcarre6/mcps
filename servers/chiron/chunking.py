"""Découpage **sémantique** via LlamaIndex (`SemanticSplitterNodeParser`).

Au lieu de couper à taille fixe, on coupe aux **ruptures de sens** : le splitter embedde des
groupes de phrases et place une frontière là où la distance sémantique entre groupes adjacents
dépasse un percentile. Boundaries plus naturelles → meilleurs chunks pour le retrieval.

⚠️ **Ce module n'est plus pur** : il dépend d'un modèle d'embedding (Ollama Gpuhost). Le découpage
fait donc des appels réseau (Gpuhost) et échoue si Gpuhost est éteint. (L'embedding de *stockage* reste
dans `embed.py`, avec ses préfixes nomic — ici on embedde juste pour trouver les frontières.)

Réglages (env) :
- `SEMANTIC_BUFFER_SIZE`    : nb de phrases regroupées avant comparaison (défaut 1).
- `SEMANTIC_BREAKPOINT_PCT` : percentile de distance déclenchant une coupe (défaut 95 ;
  plus bas = chunks plus petits/nombreux).
"""
from __future__ import annotations

import os
from functools import lru_cache

from llama_index.core import Document
from llama_index.core.node_parser import SemanticSplitterNodeParser, SentenceSplitter
from llama_index.embeddings.ollama import OllamaEmbedding

_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://gpuhost:11434")
_MODEL = os.environ.get("EMBED_MODEL", "nomic-embed-text-v2-moe")
_BUFFER = int(os.environ.get("SEMANTIC_BUFFER_SIZE", "1"))
_THRESHOLD = int(os.environ.get("SEMANTIC_BREAKPOINT_PCT", "95"))
# plafond d'un fragment (tokens tiktoken) : nomic a 512 tokens de contexte et compte plus de
# tokens sur le français ; 300 n'en dépasse aucun sur le corpus réel (relevé du 14:12)
_MAX_TOKENS = 300


@lru_cache
def _splitter() -> SemanticSplitterNodeParser:
    """Splitter mémoïsé (réutilise un seul client embed vers Gpuhost)."""
    embed = OllamaEmbedding(model_name=_MODEL, base_url=_BASE_URL)
    return SemanticSplitterNodeParser(
        buffer_size=_BUFFER,
        breakpoint_percentile_threshold=_THRESHOLD,
        embed_model=embed,
    )


def chunk_text(text: str) -> list[str]:
    """Découpe `text` en chunks sémantiques (non vides) de `_MAX_TOKENS` tokens au plus. ``[]`` si vide/blanc.

    Les embeddings de découpage sont calculés sur Gpuhost (≠ embeddings de stockage de `embed.py`).
    """
    if not text or not text.strip():
        return []
    # coupures sémantiques
    nodes = _splitter().get_nodes_from_documents([Document(text=text)])
    semantic = [c for c in (n.get_content().strip() for n in nodes) if c]

    # un fragment trop long pour le modèle est redécoupé en phrases sous le plafond
    capped = SentenceSplitter(chunk_size=_MAX_TOKENS, chunk_overlap=0)
    pieces = [piece.strip() for chunk in semantic for piece in capped.split_text(chunk)]

    return [piece for piece in pieces if piece]
