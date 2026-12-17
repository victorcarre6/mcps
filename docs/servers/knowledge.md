# Fiche — knowledge

Statut : cours en service sur Mcphost (port `8783`), avec sa propre base depuis le retrait de Chiron (17:12) ; sources `refs` et `projects` en attente
(question n°3). Usage client : [configuration client](knowledge-client.md). Gabarit : [`_FICHE.md`](_FICHE.md).

## But

Un seul serveur de connaissance pour les agents : retrouver un passage de cours, une référence
de travail (guidelines, profil, format de réponse) ou une doc de projet, par une recherche qui
combine sens (dense) et mots exacts (BM25). Il remplace Chiron (cours, dense seul), retiré
le 17:12 une fois la parité prouvée, et reprend l'intention de `refs` (Mnemosyne, archivé).

## Usages

- Un agent répond à une question théorique : il cherche dans les cours et cite le passage.
- Un agent démarre une tâche : il charge les références régulières (guidelines, format attendu).
- Un agent travaille sur un projet : il lit la doc de ce projet sans parcourir tout le NAS.
- Une requête avec un terme rare (nom de lib, sigle) trouve le bon passage, ce que la recherche
  dense seule de Chiron manque parfois.

## Outils pressentis

| Outil | Rôle | Lecture / écriture |
|---|---|---|
| `search` | recherche hybride (dense + BM25, fusion RRF), filtre par source (`cours`, `refs`, `projects`) et par document | lecture |
| `get_passage` | passage par document et position, avec fenêtre de voisins (successeur de `get_chunk`) | lecture |
| `list_documents` | inventaire par source, avec description (successeur de `list_courses`, `list_refs`, `list_projects`) | lecture |
| `read_document` | document entier par source et chemin relatif, chemin confiné à la source (successeur de `get_file`) | lecture |
| `stats` | compte de documents et de passages par source, état de l'index (successeur de `course_stats`) | lecture |

Aucun outil d'écriture : l'indexation passe par un profil `ingest` lancé par l'humain, comme pour
Chiron.

## Données et logique existantes

- **Chiron** (`lab/archive/chiron/serveur/`, archivé) : pgvector, embeddings Ollama, ingestion des `.md`/`.txt`
  avec chemins cachés ignorés et purge des documents absents (L6.1), outils `search_courses`,
  `list_courses`, `get_chunk`, `course_stats`, `/healthz`. Corpus cible : `/srv/nas/Cours` (27 cours).
- **refs** (`lab/archive/mnemosyne/refs-mcp/server.py`, archivé, éteint) : trois sources montées en
  lecture seule, recherche **lexicale** sur le frontmatter (`name`, `description`, `keywords`),
  `get_file(source, path)` protégé contre l'échappement de chemin, ressources MCP `docs://` et
  `projects://`. Corpus relevé le 13:12 dans `Chiron/cards/` hors chemins cachés : `refs` 5,
  `docs` 13, `projects` 54 fichiers `.md`.
- **Boilerplates RAG** : `rag/ingest/hybrid.py` (sections Markdown regroupées, enfants positionnés,
  dense + BM25, manifest, disponibilité vérifiée) et `rag/retrieval/hybrid.py` (fusion RRF, rerank
  injecté, fenêtres parentes, `require_ready`) ; `rag/ingest/pages.py` pour des pages Markdown
  avec `manifest.json`. **Ils reposent sur Qdrant**, pas sur pgvector.

## Hôte, transport et port

- Hôte : Mcphost, près de sa base et du montage NAS.
- Transport : `http`, pile `deploy/<hôte>/` (services `knowledge-db`, `knowledge-mcp`, `knowledge-ingest`).
- Port : `8783`, déclaré dans `config/servers.toml` (`[servers.knowledge]`), hôte `mcphost`.
- Auth : jeton bearer `MCP_AUTH_TOKEN` (C6).

## Garde-fous

- Lecture seule ; sources montées en `:ro`.
- `read_document` confiné à la racine de sa source (reprise de `_safe_path` de refs).
- Ingestion : chemins cachés ignorés, source vide refusée avant toute purge (acquis de L6.1).
- Réponses bornées : `k` plafonné, fenêtre de voisins plafonnée, budget de caractères annoncé
  dans la docstring de l'outil.

## Boilerplate de départ

- Serveur : `agentic/mcp/server_reader.py`, variante en lecture bornée (`Annotated[…, Field(…)]`
  avec bornes, `ToolResult` avec provenance en `structured_content`), plutôt que `server_base.py`
  (stdio, écriture gardée). Écart : transport HTTP, `/healthz` et bearer de la
  [convention](CONVENTION.md) au lieu de stdio.
- Recherche : `rag/retrieval/hybrid.py` et `rag/ingest/hybrid.py`. Écart attendu : stockage
  pgvector au lieu de Qdrant si la question ouverte n°1 le tranche ainsi (BM25 alors calculé
  côté Postgres ou en mémoire), langue française (`STOPWORDS`, `STEMMER`).
- Pages : `rag/ingest/pages.py` si les cours passent en pages OKF.

## Critère de MVP

**Parité avec Chiron sur les cours**, mesurée avec la TNR de Chiron (`data/tnr/`, corpus fictif,
mêmes requêtes) : pour chaque requête, le passage attendu par la référence gelée de Chiron figure
dans le top-k de `search` ; `get_passage`, `list_documents` et `stats` rendent les mêmes
documents. Puis un appel client réel sur `/srv/nas/Cours` : `stats` = 27 documents. Les sources
`refs` et `projects` viennent après, chacune avec son test de lecture.

## Questions ouvertes

1. **Stockage** : ajouter un service Qdrant à la pile d'Mcphost (boilerplate tel quel, un service
   et un volume de plus, `/home` d'Mcphost déjà plein) ou garder pgvector et adapter la partie BM25.
   Tranche : l'humain, après un essai de faisabilité.
2. **Cours en pages OKF** : convertir les cours en pages (`pages.py`) avant indexation, ou indexer
   les `.md` tels quels comme Chiron. Tranche : l'humain.
3. **Sources refs/docs/projects** : leur emplacement actuel (`Chiron/cards/`) reste-t-il la source,
   ou migrent-elles à côté de `/srv/nas/Cours` ? Tranche : l'humain.
4. **Ressources MCP** : garder les ressources `docs://` et `projects://` de refs, ou seulement
   `read_document` ? Tranche : usage réel des clients.
5. **Rerank** : le retrieval accepte un reranker injecté ; en faut-il un au MVP ? Tranche : mesure
   sur la TNR.

## Sources

- `lab/archive/chiron/serveur/` (`server.py`, `ingest.py`), `lab/archive/chiron/chiron-client.md`
- `lab/archive/mnemosyne/refs-mcp/server.py`, `lab/archive/mnemosyne/docker-compose.yml` (montages), `lab/archive/mnemosyne/docs/PROJECT.md`
- `/srv/nas/boilerplates/rag/GUIDELINES.md`, `rag/ingest/hybrid.py`, `rag/retrieval/hybrid.py`
- `/srv/nas/boilerplates/agentic/mcp/server_reader.py`
- Relevé du 13:12 : nombre de `.md` hors chemins cachés dans `/srv/nas/Chiron/cards/{refs,docs,projects}`
