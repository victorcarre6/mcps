# Fiche — alexandria

Statut : cadrage, aucune implémentation. Gabarit : [`_FICHE.md`](_FICHE.md).

## But

Donner aux agents hors d'Alexandria (clients MCP) l'accès en lecture aux graphes de connaissances
GraphRAG qu'Alexandria construit à partir d'articles scientifiques : retrouver une entité nommée et
son voisinage, ou une vue d'ensemble d'un thème par les résumés de communautés. Reprend l'intention
de `graphrag-mcp` (Mnemosyne, archivé), qui n'a jamais été fonctionnel.

## Usages

- Un agent répond à une question précise (organisme, molécule, méthode) : recherche locale, entités
  et relations directes, avec leurs sources.
- Un agent prépare une synthèse thématique : recherche globale sur les résumés de communautés.
- Un agent choisit le bon graphe : liste des projets avec leurs comptes et leur description.
- Un agent creuse une communauté repérée : détail de la communauté et de ses entités.

## Outils pressentis

| Outil | Rôle | Lecture / écriture |
|---|---|---|
| `list_graphs` | projets GraphRAG disponibles, comptes d'entités, de relations et de communautés | lecture |
| `local_search` | entités pertinentes et contexte à un saut (relations, voisins), `top_k` plafonné | lecture |
| `global_search` | résumés de communautés les plus pertinents pour un thème | lecture |
| `get_community` | détail d'une communauté (résumé, concepts clés, entités) | lecture |

Exclus : construction et mise à jour des graphes (pipeline PDF → graphe, téléversement, jobs), qui
restent dans l'interface d'Alexandria.

## Données et logique existantes

- **Alexandria** (`../alexandria-web/`, dépôt public, FastAPI + React) : bibliographie en SQLite,
  embeddings ChromaDB, graphes GraphRAG en JSON sous `data/graphrag/` (ignoré par git ; relevé du
  13:12 : 42 Mo, 5 graphes bruts dans `raw_graphrags/`, plus `communities/`, `summaries/`,
  `metadatas/`).
- **Moteur de recherche** : `backend/knowledge/graphrag/retriever.py`, `GraphRAGRetriever` —
  `list_projects`, `local_search` (sémantique si un index ChromaDB du projet existe, sinon mots-clés ;
  contexte à un saut), `global_search` (score des résumés de communautés), `get_project_summaries`.
  Rend du contexte brut, **sans appel LLM** : directement exploitable par un outil MCP.
- **Outils d'agent** : `backend/tools/graphrag.py`, `graphrag_local_search` et
  `graphrag_global_search` (LangChain `StructuredTool`, `top_k` borné à 20), modèle direct des deux
  outils de recherche.
- **API HTTP** : `backend/api/graphrag.py` (`/api/graphrag/projects`, `stats/{doc_id}`,
  `community/{doc_id}/{community_id}`, `graph/{doc_id}`, `summaries/{doc_id}`) ; **aucune route de
  recherche** locale ou globale : elles n'existent qu'en Python.
- **`graphrag-mcp` archivé** (`lab/archive/mnemosyne/graphrag-mcp/server.py`) : `list_graphs` sans
  comptes, `query_graph` et `get_entity` en `NotImplementedError` ; lisait un autre dossier de
  graphes sur le NAS, port 8768.

## Hôte, transport et port

- Hôte : celui qui sert Alexandria et ses données `data/graphrag/` (à relever ; aucun hôte n'est
  écrit dans le dépôt public).
- Transport : `http`, dans la pile Compose d'Alexandria si le serveur vit dans son dépôt (question
  ouverte n°1), sinon dans `deploy/<hôte>/` de ce monorepo.
- Port : `8785`, réservé dans `config/servers.toml` (`[reserved.alexandria]`), hôte pressenti `crawlhost`.
- Auth : jeton bearer `MCP_AUTH_TOKEN` (C6).

## Garde-fous

- Lecture seule ; `data/graphrag/` monté en `:ro`. Aucun outil ne lance le pipeline ni n'écrit.
- `project` validé contre la liste des projets (pas de chemin construit depuis l'entrée).
- Réponses bornées : `top_k` plafonné (20 comme les outils d'agent), résumés tronqués à un budget
  de caractères annoncé dans la docstring.
- Contenu des graphes rendu comme donnée, jamais comme instruction (extraits d'articles).
- Pas d'appel LLM dans le serveur : coût et latence prévisibles.

## Boilerplate de départ

- Si le serveur vit dans ce monorepo : `agentic/mcp/server_reader.py` (lecture bornée, provenance en
  `structured_content`), passé en HTTP selon la [convention](CONVENTION.md).
- Si le serveur vit dans Alexandria (modèle de Webcrawler dans firecrawl) : un module `mcp/` à côté
  du backend, qui importe `GraphRAGRetriever` ; relié ici par symlink sous `servers/`, comme
  Webcrawler.
- Le boilerplate `rag/ingest/graphrag.py` / `rag/retrieval/graphrag.py` est un placeholder
  (`rag/GUIDELINES.md`) : il ne remplace pas le retriever d'Alexandria.

## Critère de MVP

Sur un graphe synthétique (les tests d'Alexandria n'utilisent que des articles fictifs) :
`list_graphs` rend les comptes réels, `local_search` et `global_search` rendent le même contexte
que `GraphRAGRetriever` pour les mêmes requêtes, `project` inconnu → erreur claire. Puis un appel
client réel sur un vrai graphe.

## Questions ouvertes

1. **Où vit le code** : dans le dépôt public d'Alexandria (réutilise `GraphRAGRetriever` sans le
   copier, comme Webcrawler dans firecrawl), ou dans ce monorepo (copie ou dépendance du backend
   d'Alexandria, contraire à « uniformité par convention, pas par import partagé »). Proposition :
   dans Alexandria. Tranche : l'humain.
2. **Dossiers de graphes** : `graphrag-mcp` lisait des graphes sur le NAS, Alexandria les garde dans
   son `data/`. Une seule source ? Tranche : l'humain.
3. **Recherche sémantique** : `local_search` passe en sémantique si un index ChromaDB du projet
   existe (embeddings Ollama) ; le serveur doit-il joindre Ollama, ou s'en tenir aux mots-clés ?
   Tranche : mesure sur le MVP.

## Sources

- `../alexandria-web/README.md` (couches, magasins, diagrammes)
- `../alexandria-web/backend/knowledge/graphrag/retriever.py`, `backend/tools/graphrag.py`
- `../alexandria-web/backend/api/graphrag.py`, `backend/api/graphrag_pipeline_router.py` (routes)
- `lab/archive/mnemosyne/graphrag-mcp/server.py`
- `/srv/nas/boilerplates/rag/GUIDELINES.md`, `agentic/mcp/server_reader.py`
- Relevé du 13:12 : `du` et liste de `../alexandria-web/data/graphrag/` (noms de fichiers seulement)
