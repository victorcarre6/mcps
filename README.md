# Serveurs MCP — miroir local

Le code des serveurs MCP du réseau, réuni ici pour être lu au même endroit. **Aucun serveur ne
tourne depuis ce dossier** : les vrais tournent sur Crawlhost et sur Mcphost.

| Dossier | Serveur | Où il tourne | Sens de la synchronisation |
|---|---|---|---|
| `servers/webcrawler/` | Webcrawler | Crawlhost, pile `firecrawl` | **source** → poussée vers Crawlhost |
| `servers/chiron/` | Chiron | Mcphost | **source** → livraison vers Mcphost à venir |
| `lab/archive/mnemosyne/` | refs-mcp, memory-mcp, graphrag-mcp | aucun ne tourne | **archivé** (voir `lab/archive/INVENTAIRE.md`) |

## Sens de la synchronisation

Ce dépôt est la source de tous les serveurs : rien n'est plus tiré d'Mcphost. Le dernier tirage
(13 décembre 2026) a été contrôlé à blanc : Chiron et `mnemosyne/` étaient identiques à
`~/ancienne-copie/mcps/` sur Mcphost. L'ancien script de tirage est archivé dans
[`lab/archive/pull.sh`](lab/archive/pull.sh), pour mémoire : ne plus le lancer, il écraserait la
source.

Mcphost fait encore tourner sa propre copie de Chiron. Tant que la livraison depuis ce dépôt
(`deploy/<hôte>/`) n'est pas en place, rien n'est envoyé vers Mcphost.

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
