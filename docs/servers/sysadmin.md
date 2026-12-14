# Fiche — sysadmin

Statut : cadrage, aucune implémentation. Gabarit : [`_FICHE.md`](_FICHE.md).

## But

Donner à un agent une vue fiable de l'état des machines du réseau pour trois usages : **santé**
(charge, mémoire, disques, conteneurs), **mises à jour** (paquets en attente, redémarrage requis) et
**sauvegardes** (dernière sauvegarde, âge, emplacement). Lecture seule d'abord ; toute action qui
modifie une machine reste humaine tant qu'une validation explicite n'est pas en place.

## Usages

- Santé : « quel disque se remplit ? » ; l'agent repère un `/home` plein avant qu'un build échoue.
- Santé : « quels conteneurs sont arrêtés ou en redémarrage en boucle ? ».
- Mises à jour : « combien de paquets en attente sur chaque machine, dont noyau ? » ; l'agent
  prépare la commande que l'humain lance.
- Sauvegardes : « la sauvegarde hebdomadaire a-t-elle tourné ? de quand date le dernier dump ? ».
- Rapport : un état du parc en une page, envoyé par `telegram` si l'humain le veut.

## Outils pressentis

| Outil | Rôle | Lecture / écriture |
|---|---|---|
| `fleet_status` | par machine : joignable, uptime, charge, mémoire, disques (métriques fastfetch) | lecture |
| `disk_usage` | occupation par point de montage, au-delà d'un seuil | lecture |
| `containers` | conteneurs, état, redémarrages, santé | lecture |
| `pending_updates` | paquets en attente par machine (gestionnaire de paquets de l'OS), noyau, redémarrage requis | lecture |
| `backup_status` | dernière sauvegarde connue par cible : date, taille, âge par rapport à la rétention | lecture |

Pas d'outil d'écriture au MVP. Plus tard, une mise à jour ou une relance passerait par une
validation humaine (boilerplate `agentic/hitl/`).

## Données et logique existantes

- **Omphalos** (`../omphalos/`, page d'accueil du LAN) :
  - `backend/remote_metrics.py`, `collect_remote(host)` : métriques `fastfetch` d'un alias SSH,
    réponse bornée à 1 Mio, normalisée.
  - `machine-control.py` : relais HTTP qui sert ces métriques (`/metrics/<id>`) avec un bearer
    comparé en temps constant ; cibles = alias SSH listés dans l'environnement. **Port par défaut
    8766.**
  - `config/machines.example.toml` : catalogue des machines, source `local`, `relay` ou `mount`.
  - API du backend : `/api/status`, `/api/health`, `/api/containers` (socket Docker en lecture seule
    via proxy), `/api/mcps`.
- **Boilerplate** `agentic/mcp/ssh/` (`server.py`, `channel.py`, `identity.py`,
  `request_identity.py`) : outils exécutés par SSH sous l'identité signée de chaque requête, liste
  blanche des sujets, refus sans jeton en HTTP, arguments quotés (`shlex`), erreurs en `ToolError`.
- **Wiki master** (pages personnelles d'infrastructure) : rôles des machines ; mise à jour d'une
  workstation Arch (`checkupdates`, `pacman -Qm`, puis `pacman -Syu` par l'humain) ; sauvegardes
  décrites (dump hebdomadaire avec rétention de 28 jours d'une pile d'observabilité, copies
  nocturnes vers le NAS) et leurs limites (même disque, restauration complète non éprouvée).

## Hôte, transport et port

- Hôte : la machine de supervision (celle d'Omphalos), qui joint les autres par SSH.
- Transport : `http`.
- Port : `8787`, réservé dans `config/servers.toml` (`[reserved.sysadmin]`), hôte pressenti `crawlhost`.
- Auth : jeton bearer `MCP_AUTH_TOKEN` (C6) ; côté SSH, un compte dédié par machine.

## Garde-fous

- Lecture seule : commandes fixes par outil, aucune commande libre, arguments du modèle validés
  (machine dans la liste, seuils bornés) puis quotés.
- Compte SSH dédié, clé restreinte (`command=` ou `sudo` limité aux lectures nécessaires) : le
  serveur ne peut pas modifier une machine même s'il est compromis.
- Machines figées par la configuration (alias SSH), jamais un hôte passé en argument.
- Ni secret ni contenu de `.env` en sortie ; jamais de lecture de `.env` distant.
- Délais et tailles de réponse bornés (reprise de la limite de 1 Mio d'Omphalos).

## Boilerplate de départ

`agentic/mcp/ssh/` (transport streamable-http, identité par requête, liste blanche) ; outils
d'écriture du boilerplate retirés. Pour la santé, réutiliser l'API d'Omphalos plutôt que refaire la
collecte (question ouverte n°1).

## Critère de MVP

`fleet_status`, `disk_usage` et `pending_updates` rendent l'état réel de toutes les machines du
catalogue ; une machine éteinte rend « injoignable » sans faire échouer les autres ;
`backup_status` signale une sauvegarde plus vieille que sa rétention. Tests `tdd` avec un SSH
simulé (sorties `fastfetch`, gestionnaire de paquets, `df` fictives), puis un appel réel.

## Questions ouvertes

1. **Santé via Omphalos ou SSH direct** : l'API d'Omphalos expose déjà état, santé et conteneurs ;
   le serveur peut la lire (une dépendance HTTP) ou refaire la collecte par SSH (autonome). Tranche :
   l'humain.
2. **Source de vérité des sauvegardes** : où lire la date de la dernière sauvegarde de chaque cible
   (fichiers datés, journaux de cron, marqueurs écrits par les scripts) ? Il n'existe pas encore de
   marqueur commun. Tranche : l'humain, avec un inventaire des sauvegardes.
3. **Écriture** : quand et sous quelle validation autoriser une mise à jour ou une relance ?
   Tranche : l'humain, après usage du MVP.
4. **Catalogue** : Omphalos a son propre catalogue de MCP (`/api/mcps`, `config/mcps.*.toml`) ;
   l'aligner sur `config/servers.toml` ou le générer depuis lui. Tranche : l'humain.

## Sources

- `../omphalos/AGENTS.md`, `machine-control.py`, `backend/remote_metrics.py` (`collect_remote`),
  `config/machines.example.toml`, routes `/api/*` de `backend/server.py`
- `/srv/nas/boilerplates/agentic/mcp/ssh/server.py` (en-tête et contrats)
- Wiki master : `personnel/infrastructure/` — `parc-et-reseau.md`, `stockage-et-sauvegardes.md`,
  `services-mcphost.md`, `installation-linux.md` (extraits lus)
