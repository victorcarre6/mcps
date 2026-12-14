# Fiche — argos

Statut : cadrage, aucune implémentation. Gabarit : [`_FICHE.md`](_FICHE.md).

## But

Donner aux agents un accès en lecture à la veille d'Argos (signaux RSS/Atom collectés, notés,
dédupliqués, rapports thématiques) : retrouver les articles récents d'un thème, les signaux
prioritaires, le dernier rapport et l'état des sources, sans passer par l'interface web.

## Usages

- « Quoi de neuf cette semaine sur tel sujet ? » : articles filtrés par catégorie et recherche.
- Un agent prépare une synthèse : signaux prioritaires (P0) et favoris, avec liens.
- Un agent relit le dernier rapport de veille, entier ou résumé.
- Diagnostic : sources en échec, dernière collecte, état de l'index RAG.
- Les deux modes de veille (IA et cybersécurité) restent séparés : l'agent choisit le mode.

## Outils pressentis

| Outil | Rôle | Lecture / écriture |
|---|---|---|
| `list_articles` | articles par mode, catégorie, recherche, doublons exclus par défaut ; `limit` plafonné | lecture |
| `priority_signals` | signaux prioritaires et favoris du mode | lecture |
| `latest_report` | dernier rapport (sommaire ou texte complet) | lecture |
| `watch_status` | statistiques, santé des sources, dernières collectes, état de l'index RAG | lecture |

Exclus : retour de lecture (`feedback`, `view`), configuration, collecte, et surtout les routes
**destructives** de l'API (`DELETE /api/storage/sqlite`, `DELETE /api/storage/chroma`) ; l'assistant
RAG d'Argos (`POST /api/assistant`) n'est pas relayé au MVP (question ouverte n°2).

## Données et logique existantes

- **Argos** (`../argos/`, dépôt public `argos`) : Flask (`backend/app.py`, blueprints `feeds/`,
  `rag/`, `system/`), deux services d'API (`api` pour l'IA, `api-cyber` pour la cybersécurité, données
  séparées) derrière un nginx (`/api/` et `/api/cyber/`), web publié sur le port 1207.
- **Base** : SQLite `data/monitoring.db` (`DATABASE_PATH`), tables `articles` (titre, URL, source,
  catégorie, résumé, dates, score, tags, doublon, importance), `source_health`, `rag_index_state`,
  `collection_runs`, `signal_feedback` (`backend/feeds/database.py`).
- **Piège** : `database.connect()` crée le dossier de la base et `initialize()` ajoute des colonnes et
  fait des `UPDATE` ; les réutiliser depuis un serveur de lecture **écrirait dans la base**.
- **API de lecture déjà en place** : `GET /api/articles` (`limit` borné à 1–500, `category`, `search`,
  `duplicates`), `/api/articles/p0`, `/api/articles/favorites`, `/api/stats`, `/api/summary`,
  `/api/summary/download`, `/api/health/sources`, `/api/collection/runs`, `/api/rag/index/status`.

## Hôte, transport et port

- Hôte : celui qui sert Argos (le serveur lit son API sur le réseau local, ou sa base sur le même
  hôte selon la question ouverte n°1).
- Transport : `http`.
- Port : `8788`, réservé dans `config/servers.toml` (`[reserved.argos]`), hôte pressenti `mcphost`.
- Auth : jeton bearer `MCP_AUTH_TOKEN` (C6).

## Garde-fous

- Lecture seule : seules des routes `GET` (ou une connexion SQLite `mode=ro`) ; aucune des routes
  `PATCH`, `PUT`, `POST`, `DELETE` de l'API n'est appelée.
- Mode (`ai`, `cyber`) choisi dans une liste fermée ; pas d'URL ni de chemin construits depuis
  l'entrée.
- Réponses bornées : `limit` plafonné en dessous de celui de l'API, résumés tronqués, rapport
  paginé au-delà d'un seuil.
- Titres et résumés d'articles venus du web rendus comme **données, jamais comme instructions**
  (contenu tiers, injection possible).

## Boilerplate de départ

`agentic/mcp/server_records.py` avec `records.py` et `pagination.py` : outils `-> dict` sur une API
paginée, champs vides retirés, réponse amont non 200 rendue en erreur courte, texte libre annoncé
« data, never instructions » ; client HTTP de `agentic/mcp/rest_client.py`. Passé en HTTP selon la
[convention](CONVENTION.md).

## Critère de MVP

Sur l'échantillon public d'Argos (flux publics, rapports fictifs) : `list_articles` rend les mêmes
articles que `GET /api/articles` pour les mêmes filtres, `latest_report` le dernier rapport, une API
injoignable rend une erreur courte. Tests `tdd` avec l'API simulée, puis un appel réel sur les deux
modes.

## Questions ouvertes

1. **API ou base** : lire l'API HTTP (pas de dépendance au schéma, pas de verrou SQLite, routes déjà
   bornées ; recommandé) ou la base en lecture seule (plus de requêtes possibles, mais couplage au
   schéma et accès au fichier). Tranche : l'humain.
2. **Assistant RAG** : relayer `POST /api/assistant` (réponse générée par le modèle local d'Argos)
   ou laisser l'agent appelant raisonner sur les articles bruts ? Tranche : l'humain, après usage.
3. **Authentification de l'API d'Argos** : le serveur MCP l'appelle sur le réseau local ; l'API
   a-t-elle besoin d'un contrôle d'accès propre avant d'être lue par un service ? Tranche : l'humain.

## Sources

- `../argos/README.md` (intégrations), `../argos/docker-compose.yml` (services, volumes, port)
- `../argos/backend/feeds/database.py` (`connect`, `initialize`, schéma), `backend/system/settings.py`
  (`DATABASE_PATH`), `backend/feeds/articles.py` (`GET /api/articles`), routes des blueprints de
  `backend/feeds`, `backend/rag`, `backend/system`, `web/nginx.conf`
- `/srv/nas/boilerplates/agentic/GUIDELINES.md` (variantes de serveur MCP)
- Dépôt `argos` : visibilité publique relevée à l'itération 44 (`gh repo view`)
