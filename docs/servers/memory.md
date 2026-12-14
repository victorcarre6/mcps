# Fiche — memory

Statut : idée conservée, aucune implémentation prévue dans le chantier 1. Gabarit : [`_FICHE.md`](_FICHE.md).

## But

Donner aux agents une mémoire des conversations LLM passées (assistants cloud et modèles locaux),
ingérées depuis leurs exports dans une base unique : retrouver ce qui a déjà été discuté, décidé ou
essayé, quel que soit l'outil où la conversation a eu lieu.

## Usages

- Un agent reprend un sujet : il cherche les conversations antérieures qui en parlent.
- L'utilisateur demande « qu'avions-nous conclu sur X ? » : l'agent cite la conversation et sa date.
- Un agent relit un fil complet à partir d'un résultat de recherche.
- Un point de la semaine : liste des conversations des derniers jours.

## Outils pressentis

| Outil | Rôle | Lecture / écriture |
|---|---|---|
| `search_memory` | recherche sémantique, rend `conversation_id`, source, date, extrait, score | lecture |
| `get_conversation` | fil complet par `conversation_id`, messages ordonnés (rôle, contenu, date) | lecture |
| `recent` | conversations des `n_days` derniers jours, liste paginée | lecture |

Noms et sorties repris du squelette archivé. Aucun outil d'écriture : l'ingestion des exports est
un profil lancé par l'humain. Le texte des conversations est rendu comme donnée, jamais comme
instruction (annoncé dans les docstrings).

## Données et logique existantes

- `lab/archive/mnemosyne/memory-mcp/server.py` : **squelette**. `search_memory` interroge une
  collection ChromaDB mais `_format_results` lève `NotImplementedError` ; `get_conversation` et
  `recent` aussi. `/healthz` compte les documents.
- `lab/archive/mnemosyne/ingest/` : format pivot `Conversation`/`Message` (pydantic, rôles
  `user|assistant|system|tool`) réutilisable tel quel ; un parser par assistant cloud (deux
  squelettes), découpage par tour et ingestion à l'état de `NotImplementedError` ;
  `scrub_secrets` = identité.
- `lab/archive/mnemosyne/common/` : embeddings Ollama (`mxbai-embed-large`, 1024 d), auth par
  en-tête `X-API-Key` (remplacée par le bearer de la convention).
- `lab/archive/mnemosyne/docs/PROJECT.md` : intention (mémoire mutualisée cross-LLM), flux exports
  NAS → ingestion sur Mcphost → Chroma local → MCP, sauvegarde nocturne de Chroma vers le NAS.
- **Données** (relevé du 13:12, lecture seule) : `/srv/nas/rag/memory/bulk/` vide ;
  `/srv/nas/rag/memory/chroma/` ne contient qu'un README ; le dossier Chroma prévu sur Mcphost
  n'existe pas. Rien n'a jamais été ingéré.

## Hôte, transport et port

- Hôte : Mcphost (exports sur le NAS, base locale).
- Transport : `http`, pile `deploy/<hôte>/`.
- Port : `8784`, réservé dans `config/servers.toml` (`[reserved.memory]`), hôte pressenti `mcphost`.
- Auth : jeton bearer `MCP_AUTH_TOKEN` (C6), à la place de `X-API-Key`.

## Garde-fous

- **Secrets et tiers** : les exports contiennent des clés, des jetons et des données de tiers. Le
  masquage (`scrub_secrets`, aujourd'hui identité) est un **préalable** à toute ingestion, avec un
  test sur des exports fictifs. Aucun export réel dans `data/tnr/`.
- Lecture seule ; exports montés en `:ro`.
- Réponses bornées : `n` plafonné, extraits tronqués, `get_conversation` paginé au-delà d'un seuil.
- Réseau : port du LAN seulement, pas d'exposition WAN.
- Sauvegarde de la base avant chaque réingestion complète.

## Boilerplate de départ

- Serveur : `agentic/mcp/server_records.py` (outils `-> dict`, clés annoncées dans la docstring,
  liste paginée, texte libre annoncé « data, never instructions »), adapté de stdio vers HTTP et
  bearer selon la [convention](CONVENTION.md).
- Recherche : celle retenue pour [`knowledge`](knowledge.md) (même stockage si possible).
- Ingestion : format pivot archivé, parsers à écrire.

## Critère de MVP

Un export réel d'un assistant cloud ingéré après masquage : `search_memory` retrouve une conversation connue
par une question formulée autrement, `get_conversation` rend son fil complet, `recent(7)` la liste.
Vérifié par un test `tdd` sur un export fictif (masquage compris) et un appel client réel.

## Questions ouvertes

1. **Garder l'idée ?** Rien n'a jamais été ingéré : le besoin est-il réel ? Tranche :
   l'humain.
2. **Stockage** : ChromaDB (choix archivé, une base de plus) ou pgvector déjà en service pour
   Chiron, ou le stockage de `knowledge`. Tranche : l'humain, après la question n°1 de `knowledge`.
3. **Modèle d'embedding** : le code archivé dit `mxbai-embed-large` (1024 d), `PROJECT.md` dit
   `nomic-embed-text-v2-moe` (768 d). Tranche : aligner sur le modèle de `knowledge`.
4. **Fusion avec `knowledge`** : une source `memory` de plus dans `knowledge` plutôt qu'un serveur
   à part ? Tranche : l'humain, au vu des garde-fous de confidentialité (séparation utile).
5. **Exports** : quelles sources, à quel rythme, déposées par qui ? Tranche : l'humain.

## Sources

- `lab/archive/mnemosyne/memory-mcp/server.py`
- `lab/archive/mnemosyne/ingest/ingest_memory.py`, `ingest/models.py`, `ingest/parsers/`
- `lab/archive/mnemosyne/common/auth.py`, `common/embeddings.py`
- `lab/archive/mnemosyne/docs/PROJECT.md`, `docs/ROADMAP.md` (phases 4, 5, 9), `docker-compose.yml`
- `/srv/nas/boilerplates/agentic/mcp/server_records.py`, `agentic/GUIDELINES.md`
- Relevé du 13:12 : `/srv/nas/rag/memory/` (NAS) et dossier Chroma prévu sur Mcphost (`ls`)
