# Serveurs MCP — miroir local

Le code des serveurs MCP du réseau, réuni ici pour être lu au même endroit. **Aucun serveur ne
tourne depuis ce dossier** : les vrais tournent sur Crawlhost et sur Mcphost.

| Dossier | Serveur | Où il tourne | Sens de la synchronisation |
|---|---|---|---|
| `webcrawler/` | Webcrawler | Crawlhost, pile `firecrawl` | **source** → poussée vers Crawlhost |
| `chiron/` | Chiron | Mcphost | miroir ← tiré d'Mcphost |
| `mnemosyne/` | refs-mcp, memory-mcp, graphrag-mcp | Mcphost | miroir ← tiré d'Mcphost |

Le sens diffère et c'est la seule chose à retenir. `webcrawler/` est la source : ce qui est écrit
ici part sur Crawlhost au prochain déploiement. `chiron/` et `mnemosyne/` sont des miroirs en
lecture : y modifier un fichier ne change rien sur Mcphost, et le prochain `./pull.sh` écrasera la
modification.

## Tirer les miroirs d'Mcphost

```bash
./pull.sh
```

Le script rapatrie `~/ancienne-copie/mcps/{chiron,mnemosyne}` avec `--delete`, pour que le miroir
reflète l'état réel plutôt qu'un état cumulé. Les `.env` sont exclus : les secrets restent sur
Mcphost. Les artefacts de build — `.venv`, `__pycache__`, caches pytest et ruff — le sont aussi.

## Déployer Webcrawler

Le transfert se fait depuis `pantone/firecrawl`. L’agent exécute la première commande et remet la reconstruction du service `mcp` à l’utilisateur.

```bash
cd ../firecrawl && ./rsync.sh
ssh crawlhost 'cd ~/stacks/firecrawl && docker compose build mcp && docker compose up -d mcp'
```

`firecrawl/rsync.sh` exclut `mcp/` de son miroir principal puis pousse `mcps/webcrawler/` vers
`~/stacks/firecrawl/mcp/` : Compose garde son contexte de construction `build: mcp` sans
savoir que le code a déménagé.

## Mnemosyne

Les trois serveurs de Mnemosyne partagent un dépôt, un `docker-compose.yml`, un dossier `common/`
et un pipeline d'ingestion. Les séparer en trois dossiers ici aurait cassé ces liens : le miroir
garde la forme du dépôt distant. Seul `refs-mcp` tourne au dernier relevé.

## Voir aussi

[`omphalos/mcps.md`](../omphalos/mcps.md) décrit ce que chaque serveur expose — outils, ressources,
sondes, limites — et alimente l'onglet « Serveurs MCPs » d'Omphalos.
