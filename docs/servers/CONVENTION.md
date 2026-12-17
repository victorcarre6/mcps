# Convention des serveurs MCP

Checklist commune aux serveurs de ce dépôt. Elle est tirée du boilerplate MCP du catalogue personnel
(`agentic/GUIDELINES.md` et `agentic/mcp/ssh/server.py`, variante HTTP) et adaptée à des services
HTTP déployés en conteneur. L'uniformité vient de la convention, pas d'un import partagé :
Webcrawler reste autonome dans le dépôt public `firecrawl`.

Chaque règle se vérifie par un test (`tests/tdd/`, ou ceux du dépôt `firecrawl`) ou par lecture du
fichier cité. État relevé le 13:12, mis à jour à la fin de L3.2 ; un écart renvoie à l'item de la [ROADMAP](../../lab/docs/ROADMAP.md)
qui le traite.

## Versions

| Serveur | fastmcp en service | fastmcp verrouillé (testé) |
|---|---|---|
| Chiron | 3.4.4 (image du 2026-07-09) ; 3.4.15 dans l'image construite depuis ce dépôt | 3.4.15 (`uv.lock` racine, `requirements.lock`) |
| Webcrawler | 4.0.3 | 4.0.3 (`firecrawl/mcp/uv.lock`) |
| Alexandria | non déployé | 3.4.15 (`uv.lock` racine, tests seulement ; lock d'image → L2.2 / L4) |
| Knowledge | livré, activation par l'humain (3.4.15 dans l'image construite depuis ce dépôt) | 3.4.15 (`uv.lock` racine, `requirements.lock`) |

Deux versions majeures coexistent. Les règles qui dépendent d'une API de fastmcp valent sur les deux :
C8 (`StaticTokenVerifier(tokens, required_scopes)`, `custom_route` non protégées) est testée dans
chaque dépôt ; C4 est testée en 3.4.15 et seulement essayée en 4.0.3 (même forme de message).

## Checklist

| # | Règle | Vérification | Chiron | Webcrawler | Alexandria | Knowledge |
|---|---|---|---|---|---|---|
| C1 | La docstring d'un outil est la description vue par le LLM : sa première phrase dit quand l'appeler ; les clés d'une sortie `dict`/`list[dict]` y sont annoncées dans l'ordre. | lecture | oui | oui | oui (`list_graphs`, `local_search`, `global_search`, `get_community`) | oui (`search`, `get_passage`, `list_documents`, `read_document`, `stats`) |
| C2 | Chaque argument d'outil est typé `Annotated[…, Field(description=…)]`. Une borne (`ge`, `le`, `min_length`) n'est permise que si elle n'exclut aucune valeur acceptée en service : les sentinelles restent valides (Chiron : `k=0` → `CHIRON_TOP_K`, `doc=""` → tout le corpus, `window` sans borne). Noms, types et défauts inchangés. | test tdd du schéma par `fastmcp.Client` en mémoire (`list_tools` : noms, types, défauts, `required`, `outputSchema`, hors descriptions) et appel avec les sentinelles ; la TNR appelle les fonctions Python et ne voit pas ce schéma | oui (`test_schema.py`) | oui | oui (schéma figé par `test_alexandria.py` ; `top_k` borné 1–20, sans sentinelle à préserver : nouveau serveur) | oui (schéma figé par `test_knowledge.py` ; nouveaux outils sans sentinelle à préserver : `k` 1–20, `window` 0–5, `chunk_idx` et `offset` ≥ 0 ; `source` et `doc` vides = tout) |
| C3 | Le type de retour fixe le schéma de sortie : `-> str` texte, `-> dict`/`list[dict]` JSON structuré. | lecture ; `outputSchema` figé par le test de C2 | oui (`list[dict]`, `dict`) | oui (`str`) | oui (`list_graphs` en `list[dict]`, `get_community` en `dict` ; recherches en `str`, texte même du retriever d'Alexandria) | oui (`search`, `get_passage`, `list_documents` en `list[dict]`, `read_document` et `stats` en `dict` ; pas le `ToolResult` du boilerplate, comme Alexandria) |
| C4 | Une erreur arrive au client en `is_error`, au message court, sans trace ni corps brut d'une réponse amont. fastmcp le fait déjà : une exception d'outil devient « Error calling tool '<nom>': <message> » (`mask_error_details` laissé à faux), un argument mal typé est rejeté par le schéma avant l'outil. `ToolError` sert à choisir le message (erreur d'usage, corps amont à résumer). | test tdd par `Client` en mémoire | oui, par fastmcp (`test_schema.py`) | oui, par fastmcp (essai sur 4.0.3 : « Error calling tool 'check_services': [Errno 111] Connection refused », mauvais type → `is_error` ; non figé par un test) | oui, par fastmcp (`test_alexandria.py` : graphe ou communauté inconnus, `top_k` hors bornes) | oui, par fastmcp (`test_knowledge.py` : base injoignable, source inconnue, passage inconnu, chemin hors source, bornes → `is_error`) |
| C5 | Transport choisi par `MCP_TRANSPORT` : `http` (alias de `streamable-http` dans fastmcp 3.4, défaut en conteneur) ou `stdio`. | test tdd ou lecture de `main` | oui (`main()`, `test_tools.py`) | oui | oui (`main()`, `test_alexandria.py`) | oui (`main()`, `test_knowledge.py`) |
| C6 | Écoute HTTP par `MCP_HTTP_HOST` et `MCP_HTTP_PORT` (noms du boilerplate). Dans un conteneur, l'hôte vaut `0.0.0.0` et l'exposition se règle par la publication Compose. | lecture ; `servers.env` rendu | oui ; défaut du port : `CHIRON_PORT` (8782), pour le compose en service | oui (`MCP_HTTP_HOST`, `MCP_HTTP_PORT` ; anciens `MCP_HOST`, `MCP_PORT` encore lus, `MCP_PATH` gardé ; `tests/tdd/test_mcp.py`) | oui ; défaut du port : 8785 (`test_alexandria.py`) | oui ; défaut du port : 8783 (`test_knowledge.py`) |
| C7 | Route de santé `GET /healthz` par `custom_route`, ouverte même avec auth, 200 si le service et sa dépendance répondent, 503 sinon. | test tdd (200, 503) | oui | écart assumé : `/health` (voir plus bas), ouverte avec auth (test) | oui : 200 si le dossier des graphes est lisible, 503 sinon (`test_alexandria.py`) | oui : 200 si la base répond à `SELECT 1`, 503 sinon, sans le message de la base (`test_knowledge.py`) |
| C8 | Auth bearer optionnelle : `MCP_AUTH_TOKEN` vide → serveur ouvert ; défini → `StaticTokenVerifier` de fastmcp, jeton absent ou faux → 401. Les `custom_route` ne sont jamais protégées par fastmcp. Le jeton ne remplace pas une frontière réseau. | tests tdd (sans clé, bon jeton, jeton absent ou faux) | oui (`bearer_auth()`, `test_auth.py` sur l'application HTTP) | oui (même motif ; 401/200 et `/health` ouverte testés sur l'application HTTP) | oui (`bearer_auth()`, `test_alexandria.py` sur l'application HTTP) | oui (`bearer_auth()`, `test_knowledge.py` sur l'application HTTP) |
| C9 | Journaux sur stderr : stdout appartient au protocole en `stdio`. Un journal d'audit d'appels d'outil tronque les arguments longs. | test tdd (capture de stderr ; `docker logs` capte les deux flux) | oui (audit JSON sur stderr) | aucun journal d'outil | aucun journal d'outil (stdio : `show_banner=False`) | aucun journal d'outil (stdio : `show_banner=False`) |
| C10 | Config lue de l'environnement ; valeurs non secrètes rendues depuis `config/servers.toml` (`deploy/<hôte>/servers.env`), secrets dans le `.env` de l'hôte, jamais commités. | test tdd (`test_render_env`, `test_config`) | oui | hors rendu (pile `firecrawl`) | à faire → L4 (dossier des graphes par `ALEXANDRIA_GRAPHS_DIR`) | oui (`[servers.knowledge]` rendu en `KNOWLEDGE_*` ; base par les variables libpq `PG*` du compose, mot de passe du `.env`, aucun DSN rendu ; `test_deploy_mcphost.py`) |
| C11 | Dépendances figées aux versions testées : l'image installe les versions du lock. | test tdd (`test_lock`) ; lecture du Dockerfile | oui (`requirements.lock` = `uv export`) ; l'image en service reste l'ancienne jusqu'à L4.3 | oui (`fastmcp==4.0.3`, `httpx==0.28.1`) | à faire → L2.2 / L4 (lock propre, `networkx`) | oui (`requirements.lock` = `uv export` racine, partagé avec Chiron ; `test_lock.py`) |
| C12 | Dockerfile : `python:3.1x-slim`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONUNBUFFERED=1`, copie explicite des modules, utilisateur non root dont l'UID peut lire les montages de données, `EXPOSE` du port du serveur. | lecture ; `ls -ln` du dossier monté | oui (`USER nobody` ; cours montés lisibles par les autres, relevé du 13:12) | oui (`USER nobody`) | à faire → L4 | oui (`USER nobody`, `EXPOSE 8783`, COPY de chaque module et de `schema.sql` vérifié par `test_lock.py` ; image essayée en local) |
| C13 | Port publié unique par hôte, déclaré dans `config/servers.toml`. | test tdd (`test_servers_config`) | oui (8782) | non publié (gateway 3002) | à faire → L4 (8785 réservé) | oui (8783, libre sur l'hôte au relevé du 14:12) |
| C14 | Données Compose : un volume existant est déclaré `external: true` avec son `name:` relevé ; aucun volume vide ne le remplace. | lecture de `deploy/<hôte>/` | à faire → L4.1 | sans objet (pile `firecrawl`) | à faire → L4 | oui (base de Chiron partagée, aucun volume neuf ; `test_deploy_mcphost.py`) |

## Écarts assumés au boilerplate

- **HTTP par défaut, pas stdio** : les serveurs sont des services partagés, joints par le réseau.
  `stdio` reste possible par `MCP_TRANSPORT` pour un usage local.
- **Port publié** : chaque serveur publié est joignable depuis le LAN, sur toutes les interfaces de
  l'hôte, pour qu'un modèle puisse recevoir l'adresse de n'importe lequel (décision L3.4, base de
  Chiron comprise ; `test_published_services_reachable_from_lan`). Le boilerplate garde le port non
  publié derrière un alias réseau. La protection repose sur le jeton bearer (L7), pas sur l'interface.
- **Docstrings en français** : le boilerplate écrit en anglais ce que lit le LLM. Les deux serveurs
  sont en français, comme leurs utilisateurs et le corpus de Chiron ; une traduction changerait les
  descriptions sans gain établi.
- **Pas d'identité signée par requête** : la variante SSH du boilerplate (HMAC, liste blanche) sert à
  agir sous l'identité de l'appelant. Ces serveurs sont en lecture seule : un jeton bearer partagé suffit.
- **Webcrawler garde `/health`** (C7) : la gateway (`/mcp/health`), le healthcheck Compose et le tableau
  de bord de la pile firecrawl la lisent, avec une forme propre (`mcp`, `searxng`, `firecrawl`, `ollama`,
  `tools`). La renommer casserait ces lecteurs sans gain ; elle reste ouverte quand un jeton est exigé.
