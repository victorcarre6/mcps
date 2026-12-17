# Serveurs MCP — monorepo

La source des serveurs MCP du réseau. On les édite et on les teste ici, puis on les livre aux hôtes
où ils tournent. Le sens est unique : **ce dépôt → les hôtes**. Rien n'est tiré d'un hôte.

## Disposition

| Chemin | Contenu |
|---|---|
| `servers/knowledge/` | Knowledge : recherche hybride (sens + mots exacts) sur les cours (pgvector). Tourne sur Mcphost. Successeur de Chiron, retiré le 17 décembre 2026. |
| `servers/webcrawler` | Symlink vers `../../firecrawl/mcp`. Webcrawler reste canonique dans le dépôt public firecrawl et tourne dans sa pile, sur Crawlhost. |
| `tests/tdd/`, `tests/tnr/` | Tests rapides et mockés (`make test`) ; non-régression qualité sur des données fictives (`make tnr`). |
| `data/tnr/` | Corpus fictif et références gelées de la non-régression. |
| `lab/archive/` | Ce qui est sorti du dépôt actif, avec son [inventaire](lab/archive/INVENTAIRE.md) : Chiron (serveur et tests), Mnemosyne, l'ancien script de tirage. |
| `lab/docs/` | Suivi du projet et wiki. |

**Locaux à l'hôte, jamais versionnés** (`.gitignore`) : `lab/`, `deploy/` et `config/servers.toml`
(modèle versionné : [`config/servers.example.toml`](config/servers.example.toml)). Les tests qui les
lisent sont sautés dans un clone où ils manquent. Les noms d'hôtes et chemins écrits ici sont génériques
(`mcphost`, `crawlhost`, `gpuhost`, `/srv/nas`) ; les vrais vivent dans `config/servers.toml`.

Prévu par le chantier en cours : `config/servers.toml` (ports et hôtes, rendus en variables
d'environnement), `deploy/<hôte>/` (une pile Compose par hôte) et `docs/servers/` (usage et fiches
des futurs serveurs).

## Tests

```bash
make test             # tests/tdd/, quelques secondes, ni réseau ni Docker
make tnr              # tests/tnr/, ~10 s, Docker requis (pgvector jetable)
```

Les références gelées sont les sorties de Chiron, qui n'existe plus : elles ne se régénèrent pas.
Une différence se corrige dans le code.

## Livrer

### Webcrawler

Il part avec le dépôt firecrawl, depuis `../firecrawl`. Le transfert précède la reconstruction du
seul service `mcp`, lancée sur l'hôte :

```bash
cd ../firecrawl && ./rsync.sh
ssh -T crawlhost 'cd ~/stacks/firecrawl && docker compose up -d --no-deps --build mcp'
```

`servers/webcrawler` n'est jamais transféré depuis ce dépôt : c'est un lien vers la source firecrawl.

### Knowledge

La livraison passe par `deploy/<hôte>/`. Le transfert précède les commandes, lancées sur l'hôte :

```bash
deploy/rsync.sh -n --itemize-changes   # dry-run ; cible dans deploy/rsync.local.conf (ignoré)
deploy/rsync.sh
ssh -T mcphost 'cd <destination>/deploy/<hôte> && docker compose --env-file servers.env --env-file .env --profile ingest run --rm --build knowledge-ingest'
ssh -T mcphost 'cd <destination>/deploy/<hôte> && docker compose --env-file servers.env --env-file .env up -d --no-deps --build knowledge-mcp'
```

Le `.env` de l'hôte (secrets, voir `deploy/<hôte>/.env.example`) n'est jamais transféré. Il ne
reprend aucune clé de `servers.env` : lu en second, il primerait sur `config/servers.toml`.

Sur un hôte neuf, créer d'abord le volume de la base (`docker volume create <volume>`, nom dans
`config/servers.toml`) : la pile le déclare externe et refuse de démarrer sans lui. L'index se
remplit ensuite par le profil `ingest`, avant le démarrage du service.

L'ingestion se relance après un changement des cours ; la reconstruction du service, après un
changement de son code.

## Voir aussi

- [Convention des serveurs](docs/servers/CONVENTION.md) : checklist commune et état de chaque serveur.
- [Knowledge](docs/servers/knowledge-client.md) : entrée client, jeton, base et index.
- [Webcrawler](docs/servers/webcrawler.md) : URL client via la gateway, jeton, livraison.

Le catalogue « Serveurs MCPs » d'Omphalos décrivait ce que chaque serveur expose. Son emplacement
actuel reste à confirmer.
