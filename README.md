# Serveurs MCP — monorepo

La source des serveurs MCP du réseau. On les édite et on les teste ici, puis on les livre aux hôtes
où ils tournent. Le sens est unique : **ce dépôt → les hôtes**. Rien n'est tiré d'un hôte.

## Disposition

| Chemin | Contenu |
|---|---|
| `servers/chiron/` | Chiron : recherche sémantique sur les cours (pgvector). Tourne sur Mcphost. |
| `servers/knowledge/` | Knowledge : recherche hybride (sens + mots exacts) sur les cours, dans la base de Chiron. Tourne sur Mcphost. |
| `servers/webcrawler` | Symlink vers `../../firecrawl/mcp`. Webcrawler reste canonique dans le dépôt public firecrawl et tourne dans sa pile, sur Crawlhost. |
| `tests/tdd/`, `tests/tnr/` | Tests rapides et mockés (`make test`) ; non-régression qualité et latence sur des données fictives (`make tnr`). |
| `data/tnr/` | Corpus fictif, échantillon et références gelées de la non-régression. |
| `lab/archive/` | Ce qui est sorti du dépôt actif, avec son [inventaire](lab/archive/INVENTAIRE.md) : Mnemosyne, l'ancien script de tirage, les anciens tests de Chiron. |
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
make tnr              # tests/tnr/, ~35 s, Docker requis (pgvector jetable)
make tnr-latence      # contrôle de latence alterné, ~2 min
```

`make tnr-refs` régénère les références gelées. Il ne se lance qu'à la main, jamais pour faire
passer un changement.

## Livrer

### Webcrawler

Il part avec le dépôt firecrawl, depuis `../firecrawl`. Le transfert précède la reconstruction du
seul service `mcp`, lancée sur l'hôte :

```bash
cd ../firecrawl && ./rsync.sh
ssh -T crawlhost 'cd ~/stacks/firecrawl && docker compose up -d --no-deps --build mcp'
```

`servers/webcrawler` n'est jamais transféré depuis ce dépôt : c'est un lien vers la source firecrawl.

### Chiron

Jusqu'à la première bascule (14 décembre 2026), Mcphost faisait tourner sa propre copie, `~/ancienne-copie/mcps/chiron`. Jusqu'au 13 décembre 2026,
ce dossier en était un miroir. Un contrôle à blanc a montré les deux copies identiques au moment de
la bascule ; l'ancien script de tirage est archivé dans
[`lab/archive/pull.sh`](lab/archive/pull.sh). Ne plus le lancer : il écraserait la source.

Depuis cette bascule, la livraison depuis ce dépôt passe par `deploy/<hôte>/`. Le transfert
précède la reconstruction du seul service `chiron-mcp`, lancée sur l'hôte :

```bash
deploy/rsync.sh -n --itemize-changes   # dry-run ; cible dans deploy/rsync.local.conf (ignoré)
deploy/rsync.sh
ssh -T mcphost 'cd <destination>/deploy/<hôte> && docker compose --env-file servers.env --env-file .env up -d --no-deps --build chiron-mcp'
```

Le `.env` de l'hôte (secrets, voir `deploy/<hôte>/.env.example`) n'est jamais transféré. Il ne
reprend aucune clé de `servers.env` : lu en second, il primerait sur `config/servers.toml`.

### Knowledge

Même pile et même transfert que Chiron (`deploy/rsync.sh`). L'index se remplit d'abord par le
profil `ingest`, puis le service démarre ; les deux commandes se lancent sur l'hôte :

```bash
ssh -T mcphost 'cd <destination>/deploy/<hôte> && docker compose --env-file servers.env --env-file .env --profile ingest run --rm --build knowledge-ingest'
ssh -T mcphost 'cd <destination>/deploy/<hôte> && docker compose --env-file servers.env --env-file .env up -d --no-deps --build knowledge-mcp'
```

L'ingestion se relance après un changement des cours ; la reconstruction du service, après un
changement de son code.

## Voir aussi

- [Convention des serveurs](docs/servers/CONVENTION.md) : checklist commune et état de chaque serveur.
- [Chiron](docs/servers/chiron.md) : entrée client, jeton, entrées à retirer.
- [Knowledge](docs/servers/knowledge-client.md) : entrée client, jeton partagé avec Chiron, index.
- [Webcrawler](docs/servers/webcrawler.md) : URL client via la gateway, jeton, livraison.

Le catalogue « Serveurs MCPs » d'Omphalos décrivait ce que chaque serveur expose. Son emplacement
actuel reste à confirmer.
