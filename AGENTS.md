# AGENTS.md — Serveurs MCP Pantone

## But et chemins canoniques

Ce dossier regroupe les serveurs MCP du réseau. Il devient le **monorepo canonique** des serveurs MCP (décision du 13:12, cf. [PROJECT](lab/docs/PROJECT.md)). Les serveurs qui ont leur source dans un sous-projet public restent canoniques là-bas et sont reliés ici par symlink (`webcrawler/` → `../firecrawl/mcp`).

| Chemin | Rôle |
|---|---|
| `README.md` | Rôle de chaque dossier et sens de synchronisation |
| `lab/docs/` | Suivi : PROJECT, ROADMAP, QUICK_CATCH, EXPLANATIONS, ELN, HUMAN-TODO, AGENT-TODO |
| `lab/docs/wiki/` | Wiki OKF du projet (savoir durable sourcé) |
| `lab/docs/LOOP_PROMPT*.md` | Prompts de boucle des chantiers |
| `lab/backups/` | Sauvegardes des consignes avant modification |

> **Sens de synchronisation** : tant que `pull.sh` existe, `chiron/` et `mnemosyne/` sont des miroirs écrasables par `rsync --delete` depuis Mcphost. Ne pas y écrire avant que le chantier de bascule ait retiré `pull.sh` (voir ROADMAP).

## Routine de tâche

- **Début** : lire `lab/docs/AGENT-TODO.md`, `lab/docs/HUMAN-TODO.md`, `lab/docs/wiki/index.md` et les pages liées ; consulter le wiki master (skill wiki-master) si le NAS est monté.
- **Fin** : cocher et ajouter dans les deux TODO ; mettre à jour ROADMAP, ELN et QUICK_CATCH si concernés ; capitaliser le savoir durable avec project-wiki puis wiki-master ; PROJECT.md seulement si le périmètre change.
- Tout blocage humain va dans `HUMAN-TODO.md`, jamais seulement dans la réponse.

## Règles de travail

- Examiner l'existant avant de modifier ; exprimer les hypothèses qui changent la solution ; demander si une ambiguïté bloque.
- Définir un résultat observable et sa vérification ; plan bref étape → contrôle pour une tâche multi-étapes.
- Solution minimale : pas de fonctionnalité spéculative, pas d'abstraction à usage unique, pas de refactor adjacent non demandé. Signaler le code mort hors périmètre sans le supprimer.
- Rapporter les contrôles réellement exécutés et leurs limites ; ne jamais présenter une commande repérée comme exécutée.

## Code

- Python ≥ 3.11 (cible des images) ; FastMCP. Style : une intention par ligne, variables intermédiaires nommées, helper seulement pour ≥ 2 appelants, pas de booléen qui sélectionne deux comportements.
- Docstring suivie d'une ligne vide ; blocs logiques introduits par un commentaire court en minuscules ; `# logging` avant les appels de log, contenu construit dans une variable ; ligne vide avant le `return` final non trivial ; dicts à plusieurs clés en vertical.
- Contrat MCP : la docstring d'un outil est la description vue par le LLM ; `Annotated[…, Field(description=…)]` pour les entrées. Référence : boilerplates `agentic/mcp/` (skill boilerplates).
- Config : TOML pour ce qu'un humain édite, JSON pour ce qu'une machine produit. Secrets dans `.env`, jamais commités ni rsyncés.
- Tests en deux étages : `tests/tdd/` (rapides, mockés, `make test`) et `tests/tnr/` (non-régression sur `data/tnr/`, données fictives ou publiques seulement, `make tnr`). Méthode : skill tdd-tnr. Les tests existants (`chiron/tests/`, `mnemosyne/tests/`, `firecrawl/tests/`) ne sont pas déplacés sans table de correspondance.

## Clôture et activation Pantone

Après les vérifications et avant la réponse finale, exécuter un `rsync` vers la destination de déploiement vérifiée pour les fichiers du travail. Utiliser le script du projet si son périmètre convient. Faire un `rsync` ciblé pour préserver les modifications hors tâche et les fichiers propres à l’hôte. Vérifier les exclusions, les suppressions éventuelles et le résultat de la copie.

Dans la réponse finale, indiquer la destination et donner la commande à lancer sur l’hôte pour reconstruire uniquement les services touchés ou activer leurs changements. L’utilisateur lance cette commande. Toute reconstruction ou relance par l’agent requiert une demande distincte. Si le transfert est bloqué ou sans objet, indiquer le motif et le prochain point de reprise.

Webcrawler part vers Crawlhost via `../firecrawl/rsync.sh`. La commande correspondante est `ssh -T crawlhost 'cd ~/stacks/firecrawl && docker compose up -d --no-deps --build mcp'`. Chiron et Mnemosyne ont leurs sources de référence sur Mcphost sous `~/ancienne-copie/mcps/`. Leurs dossiers locaux sont des miroirs tirés par `pull.sh`. Pour y livrer un changement, identifier une copie de travail de la source de référence et le service Compose avant le `rsync`. Une modification du suivi à la racine de ce catalogue n’a pas de cible de déploiement dédiée. [Sources et miroirs](README.md).

## Communication

Français, termes techniques anglais conservés ; pair technique direct. En fin de tâche, une phrase sur les wikis réellement mis à jour ou l'absence d'ajout durable.
