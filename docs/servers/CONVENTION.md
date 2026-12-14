# Convention des serveurs MCP

Checklist commune aux serveurs de ce dépôt. Elle est tirée du boilerplate MCP du catalogue personnel
(`agentic/GUIDELINES.md` et `agentic/mcp/ssh/server.py`, variante HTTP) et adaptée à des services
HTTP déployés en conteneur. L'uniformité vient de la convention, pas d'un import partagé :
Webcrawler reste autonome dans le dépôt public `firecrawl`.

Chaque règle se vérifie par un test (`tests/tdd/`, ou ceux du dépôt `firecrawl`) ou par lecture du
fichier cité. État relevé le 13:12 ; un écart renvoie à l'item de la [ROADMAP](../../lab/docs/ROADMAP.md)
qui le traite.

## Versions

| Serveur | fastmcp en service | fastmcp verrouillé (testé) |
|---|---|---|
| Chiron | 3.4.4 (image du 2026-07-09) | 3.4.15 (`uv.lock` racine) |
| Webcrawler | 4.0.3 | 4.0.3 (`firecrawl/mcp/uv.lock`) |

Deux versions majeures coexistent. Une règle ci-dessous qui dépend d'une API de fastmcp a été
vérifiée sur 3.4.15 seulement ; elle se revérifie sur 4.0.3 en L5.2.

## Checklist

| # | Règle | Vérification | Chiron | Webcrawler |
|---|---|---|---|---|
| C1 | La docstring d'un outil est la description vue par le LLM : sa première phrase dit quand l'appeler ; les clés d'une sortie `dict`/`list[dict]` y sont annoncées dans l'ordre. | lecture | oui | oui |
| C2 | Chaque argument d'outil est typé `Annotated[…, Field(description=…)]`. Une borne (`ge`, `le`, `min_length`) n'est permise que si elle n'exclut aucune valeur acceptée en service : les sentinelles restent valides (Chiron : `k=0` → `CHIRON_TOP_K`, `doc=""` → tout le corpus, `window` sans borne). Noms, types et défauts inchangés. | test tdd du schéma par `fastmcp.Client` en mémoire (`list_tools` : noms, types, défauts, `required`, `outputSchema`, hors descriptions) et appel avec les sentinelles ; la TNR appelle les fonctions Python et ne voit pas ce schéma | non : arguments nus, décrits dans `Args:` → L3.2 | oui |
| C3 | Le type de retour fixe le schéma de sortie : `-> str` texte, `-> dict`/`list[dict]` JSON structuré. | lecture ; `outputSchema` figé par le test de C2 | oui (`list[dict]`, `dict`) | oui (`str`) |
| C4 | Erreur d'usage → `ToolError` au message court, sans trace ; échec amont → `ToolError` sans corps brut. | test tdd | à vérifier → L3.2 | à vérifier → L5.2 |
| C5 | Transport choisi par `MCP_TRANSPORT` : `http` (alias de `streamable-http` dans fastmcp 3.4, défaut en conteneur) ou `stdio`. | test tdd ou lecture de `main` | non : `http` codé en dur → L3.2 | oui |
| C6 | Écoute HTTP par `MCP_HTTP_HOST` et `MCP_HTTP_PORT` (noms du boilerplate). Dans un conteneur, l'hôte vaut `0.0.0.0` et l'exposition se règle par la publication Compose. | lecture ; `servers.env` rendu | non : hôte codé en dur, port `CHIRON_PORT` → L3.2 | écart : `MCP_HOST`, `MCP_PORT`, `MCP_PATH` → L5.2 |
| C7 | Route de santé `GET /healthz` par `custom_route`, ouverte même avec auth, 200 si le service et sa dépendance répondent, 503 sinon. | test tdd (200, 503) | oui | écart : `/health`, joint par le healthcheck Compose → L5.2 |
| C8 | Auth bearer optionnelle : `MCP_AUTH_TOKEN` vide → serveur ouvert ; défini → `StaticTokenVerifier` de fastmcp, jeton absent ou faux → 401. Les `custom_route` ne sont jamais protégées par fastmcp. Le jeton ne remplace pas une frontière réseau. | tests tdd (sans clé, bon jeton, jeton absent ou faux) | absente → L3.3 | absente → L5.2 |
| C9 | Journaux sur stderr : stdout appartient au protocole en `stdio`. Un journal d'audit d'appels d'outil tronque les arguments longs. | test tdd (capture de stderr ; `docker logs` capte les deux flux) | non : audit JSON sur stdout → L3.2 | aucun journal d'outil |
| C10 | Config lue de l'environnement ; valeurs non secrètes rendues depuis `config/servers.toml` (`deploy/<hôte>/servers.env`), secrets dans le `.env` de l'hôte, jamais commités. | test tdd (`test_render_env`, `test_config`) | oui | hors rendu (pile `firecrawl`) |
| C11 | Dépendances figées aux versions testées : l'image installe les versions du lock. | test tdd (`test_lock`) ; lecture du Dockerfile | non : `requirements.txt` flottant, l'image en service diffère du lock → L3.2 | oui (`fastmcp==4.0.3`, `httpx==0.28.1`) |
| C12 | Dockerfile : `python:3.1x-slim`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONUNBUFFERED=1`, copie explicite des modules, utilisateur non root dont l'UID peut lire les montages de données, `EXPOSE` du port du serveur. | lecture ; `ls -ln` du dossier monté | non : root, sans variables Python → L3.2 (la même image sert `chiron-ingest`, qui lit le montage des cours) | oui (`USER nobody`) |
| C13 | Port publié unique par hôte, déclaré dans `config/servers.toml`. | test tdd (`test_servers_config`) | oui (8782) | non publié (gateway 3002) |
| C14 | Données Compose : un volume existant est déclaré `external: true` avec son `name:` relevé ; aucun volume vide ne le remplace. | lecture de `deploy/<hôte>/` | à faire → L4.1 | sans objet (pile `firecrawl`) |

## Écarts assumés au boilerplate

- **HTTP par défaut, pas stdio** : les serveurs sont des services partagés, joints par le réseau.
  `stdio` reste possible par `MCP_TRANSPORT` pour un usage local.
- **Port publié** : Chiron est joint directement depuis le LAN (8782) ; le boilerplate garde le port
  non publié derrière un alias réseau. À revoir quand l'auth deviendra obligatoire (L7).
- **Docstrings en français** : le boilerplate écrit en anglais ce que lit le LLM. Les deux serveurs
  sont en français, comme leurs utilisateurs et le corpus de Chiron ; une traduction changerait les
  descriptions sans gain établi.
- **Pas d'identité signée par requête** : la variante SSH du boilerplate (HMAC, liste blanche) sert à
  agir sous l'identité de l'appelant. Ces serveurs sont en lecture seule : un jeton bearer partagé suffit.
