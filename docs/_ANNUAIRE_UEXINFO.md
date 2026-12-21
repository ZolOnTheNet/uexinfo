# 📚 ANNUAIRE UEXINFO
*Guide de référence rapide : où est chaque fichier du projet, et à quoi il sert*

> Cet annuaire répond à « où est le fichier X ». Pour « où en est le chantier Y », voir `docs/ai/NOTES.md`.
> Pour « qu'est-ce qui a été fait et quand », voir `docs/ai/ACTIVITY_LOG.md`. Pour les règles métier validées, voir `docs/ai/DECISIONS.md`.
>
> **Maintenance :** à chaque création, suppression, déplacement ou changement de rôle d'un fichier, mettre à jour la ligne correspondante, puis la date ci-dessous.
> Dernière mise à jour : **2026-12-21** (236 fichiers suivis par git).

**Légende des statuts :**
✅ à jour, c'est une référence · ⚠️ en partie dépassé, à vérifier contre le code · 🗄️ historique (décrit un état passé) · 💀 code mort (jamais importé) · 🔒 local, hors git

---

## 🎯 **ACCÈS RAPIDE PAR BESOIN**

### Vous cherchez...

| Besoin | Fichier |
|---|---|
| **Comprendre le projet en 2 minutes** | `CLAUDE.md`, puis `docs/ai/NOTES.md` |
| **Installer et lancer** | `docs/INSTALLATION.md` ; lanceurs `scripts/uexinfogene.ps1` (Windows), `scripts/uexinfolnx.sh` (Linux) |
| **Démarrage dans le code** | `uexinfo/__main__.py` → `uexinfo/overlay/__init__.py:run_overlay` |
| **Liste de toutes les commandes** | `docs/_ALL_COMMANDS.md` (⚠️ avril) ; source exacte : les `@register` dans `uexinfo/cli/commands/` |
| **Ajouter une commande** | `CLAUDE.md` § « Ajouter une nouvelle commande » |
| **Protocole WebSocket overlay ↔ page** | `uexinfo/overlay/server.py` (`_dispatch`) |
| **L'interface (HTML/JS)** | `uexinfo/overlay/static/index.html` |
| **Reconnaître un nom (lieu, terminal, commodité…)** | `uexinfo/names/resolver.py` — **seul endroit autorisé** (décision D6) |
| **Choisir un objet saisi par le joueur (accepter, lister, proposer)** | `uexinfo/cli/choose.py` (décision D11) ; références `#type:id` : `uexinfo/names/refs.py` |
| **Prix fusionnés UEX + scans joueur** | `uexinfo/cache/data_manager.py` |
| **Règles métier (stock, risque, versions)** | `uexinfo/rules/` + `docs/ai/DECISIONS.md` |
| **Lire le Game.log** | `uexinfo/gamelog/` + `docs/ai/GAMELOG_SPEC.md` |
| **Télémétrie du jeu (5.0+, gRPC)** | `uexinfo/telemetry/` (`/game telemetrie`) |
| **OCR des captures d'écran** | `uexinfo/ocr/engine.py` |
| **Contrats du mobiGlas (`/mission offres`)** | `uexinfo/ocr/contract_list.py` + `uexinfo/cache/contract_catalog.py` |
| **Offres lues au clic (encart Offres)** | `uexinfo/ocr/contract_watch.py` |
| **Solde du joueur (barre d'état)** | `uexinfo/ocr/balance.py` + `uexinfo/gamelog/wallet.py` |
| **Calcul de route (graphe)** | `uexinfo/models/transport_network.py` + `uexinfo/data/transport_network.json` |
| **API UEX Corp (endpoints)** | `uexinfo/api/uex_client.py` + `docs/api-uex.md` |
| **Couleurs d'affichage** | `uexinfo/display/colors.py` |
| **Dette technique, code mort connu** | `docs/ai/NOTES.md` §4, `docs/ai/AUDIT_2026-10-06.md` |
| **Pistes à faire** | `docs/ai/NOTES.md` §6, `docs/TODO_zol.md` |
| **Prochaine grosse évolution d'interface** | `docs/PROPOSITION_MENUS_SOURIS.html` |
| **Documents dépassés** | `docs/archive/` |

---

## 📁 **STRUCTURE DES DOSSIERS**

```
uexinfo/                         (racine du dépôt)
├── CLAUDE.md                    ← consignes pour Claude Code (à jour)
├── README.md                    ← présentation utilisateur
├── pyproject.toml / requirements.txt
├── uexinfo/                     ← le code (package Python)
│   ├── __main__.py              ← point d'entrée
│   ├── overlay/                 ← fenêtre PyWebView + serveur WebSocket + page HTML
│   ├── cli/                     ← routage des commandes, contexte partagé, complétion
│   │   └── commands/            ← une commande par fichier
│   ├── api/                     ← clients UEX Corp et sc-trade.tools
│   ├── cache/                   ← caches disque, scans joueur, missions, voyages
│   ├── names/                   ← résolveur de noms unique (D6)
│   ├── rules/                   ← règles métier pures et testées
│   ├── gamelog/                 ← lecture du Game.log de Star Citizen
│   ├── telemetry/               ← télémétrie du jeu en direct (gRPC local), lecture seule
│   ├── ocr/                     ← Tesseract, log SC-Datarunner, captures
│   ├── models/                  ← dataclasses métier (joueur, voyage, réseau…)
│   ├── location/                ← index des lieux pour la complétion @lieu
│   ├── display/                 ← Rich → HTML, couleurs, formatage
│   ├── config/                  ← config.toml utilisateur
│   └── data/                    ← données embarquées (graphe, grilles cargo)
├── tests/                       ← pytest (+ fixtures réelles)
├── docs/                        ← documentation
│   ├── _ANNUAIRE_UEXINFO.md     ← VOUS ÊTES ICI
│   ├── ai/                      ← notes de travail de Claude (à jour)
│   └── archive/                 ← documents dépassés
├── scripts/                     ← utilitaires (génération du graphe, lanceurs Windows et Linux)
├── extprg/                      ← 🔒 programmes externes, presque tout hors git
└── .claude/                     ← réglages Claude Code du projet
```

---

## 🐍 **CODE — `uexinfo/`**

### Démarrage et overlay

| Fichier | Rôle |
|---|---|
| `__init__.py` | Version du package, `build_id()` (commit git en cours). |
| `__main__.py` | Point d'entrée unique : ouvre le journal, vérifie les dépendances (webview, pynput, websockets), lance l'overlay. |
| `applog.py` | Journal du programme : un fichier par jour dans `<données uexinfo>/logs`, gardé `[log] days` jours (7) ; commandes tapées ou boutons cliqués, réponses en texte, évènements du jeu, lectures du mode scan. |
| `overlay/__init__.py` | Fenêtre PyWebView transparente, raccourcis clavier globaux (Win32 RegisterHotKey avec modificateurs, pynput hors Windows ; `start_hotkey` pour les autres modules), presse-papiers, remplacement d'une instance déjà lancée, `run_overlay()`. |
| `overlay/contracts_view.py` | Fenêtre Contrats : état envoyé à sa page (message `contracts` : offres numérotées comme `/mission offres prendre N`, meilleur lot, chemin des contrats pris) et liste des commandes que la page peut faire exécuter (`allowed`). |
| `overlay/auth.py` | Garde-fous du serveur WebSocket : jeton de connexion de l'instance (aussi écrit dans `overlay.token`, dossier de config), extensions que `open_file` peut ouvrir (images). |
| `overlay/menus.py` | Mode souris : modes (console, mixte, souris) et catalogue des boutons envoyé à la page (message `menus`) ; chaque bouton envoie une commande existante. |
| `overlay/settings_form.py` | Réglages en formulaire : onglets, champs, mots-clés permis avec leur explication ; chaque champ s'enregistre par la commande `/config`, `/auto` ou `/ship` existante (messages `settings_schema`, `settings`, `settings_set`, `settings_ship`). Seuls les réglages lus par le code y figurent. |
| `overlay/server.py` | Serveur WebSocket : reçoit les commandes de la page, les exécute, renvoie le HTML ; complétion, statut, confirmation des scans, suivi Game.log. Importe toutes les commandes. |
| `overlay/static/index.html` | L'interface (HTML + CSS + JS, ~4 400 lignes) : console, complétion, menus, mots cliquables (référence `#type:id` au clic, D11), formulaires de scan. |
| `overlay/static/contracts.html` | Page de la fenêtre Contrats (`/mission fenetre`), fenêtre PyWebView à part et déplaçable : onglets Offres (tri, détail, case du lot ☐ 📌 ✖, bouton Pris), Lot et Chemin ; vaisseau et plafond de destinations. Connectée au serveur avec `w=contracts` ; chaque clic part en commande vers la fenêtre principale (`run_cmd`). |
| `overlay/static/menu.js` | Panneau de boutons du mode souris : thèmes, chemin cliquable, groupes, bouton de mode. Inséré dans la page par `_load_html`. |
| `overlay/static/menu.css` | Styles du panneau de boutons (libellés longs, courts ou icônes selon la largeur). Inséré par `_load_html`. |
| `overlay/static/settings.js` | Tiroir des réglages, qui arrive de la droite (⚙, `/config edit`) : onglets, listes déroulantes mot-clé + explication, flotte (clic : fiche du vaisseau, double-clic : vaisseau actif ; ajout avec liste de suggestions ↑↓/Entrée, sans `<datalist>`), largeur réglée par la poignée du bord gauche (minimum : la rangée d'onglets) et gardée dans `overlay.settings_width`. Inséré par `_load_html`. |
| `overlay/static/settings.css` | Styles du tiroir des réglages et de la fiche d'un vaisseau. Inséré par `_load_html`. |

### Routage des commandes — `cli/`

| Fichier | Rôle |
|---|---|
| `cli/__init__.py` | Docstring du package seulement. |
| `cli/context.py` | `AppContext` : état global partagé (config, cache, joueur, historique de scans…), une seule instance. |
| `cli/runner.py` | Chaîne d'exécution : normalisation → `parser.py` → `dispatch()`. |
| `cli/parser.py` | Découpe `/cmd args` en `(nom, [args])` avec `shlex`. |
| `cli/selector.py` | Sélecteur générique (choix entre homonymes…), affiché par l'overlay via `ctx.select_fn`. |
| `cli/choose.py` | Règle 3 de D11 : un candidat sûr accepté, plusieurs ⇒ liste, faute de frappe ⇒ proposition ; position et destination du joueur retrouvées par identifiant. |
| `cli/circuit.py` | Contrats pris et chemin : offre lue → mission du voyage actif (« Contract Accepted » du Game.log ou bouton « Pris »), « Complete / Failed » la retire ; chemin calculé depuis la position, avancement à l'arrivée au prochain arrêt, prochain arrêt pour la barre d'état. |
| `cli/places.py` | Lieux des missions et voyages (D11) : reliés une fois à l'enregistrement (liste ou proposition sinon), calculs par référence, filtres `--to`/`--exclude` par identité. |
| `cli/completer_data.py` | Données de complétion : sous-commandes et aides par commande. |
| `cli/history.py` | Historique persistant des commandes (`history.jsonl`). |

### Commandes — `cli/commands/`

| Fichier | Commandes (alias) | Rôle |
|---|---|---|
| `__init__.py` | — | Registre : décorateur `@register` et `dispatch()`. |
| `trade.py` | `/trade` (`t`) | Prix d'achat et de vente, cargo simulé, vente multi-commodités. |
| `info.py` | `/info` (`i`, `?`) | Fiche terminal, commodité ou vaisseau ; `/info list`. Le plus gros fichier (~2 600 lignes), point chaud du refactoring. |
| `select.py` | `/select` (`sel`) | Filtres actifs inclusifs/exclusifs par catégorie. |
| `go.py` | `/go` (`g`, `lieu`), `/dest` (`d`), `/arriver` | Position actuelle, destination, arrivée. |
| `nav.py` | `/nav` (`n`, `navigation`, `qt`, `quantum`) | Réseau de transport : routes QT, sauts, `/nav route`, `/nav populate`. |
| `mission.py` | `/mission` (`m`) | Catalogue de missions, groupe actif, `/mission offres` (contrats du mobiGlas). |
| `voyage.py` | `/voyage` (`v`) | Voyages multi-étapes (achat, vente, missions), tableau de bord. |
| `scan.py` | `/scan` (`s`) | Scan des terminaux (log SC-Datarunner, OCR), validation, édition. |
| `sync.py` | `/sync` (`resync`) | Resynchronisation forcée des prix d'un terminal. |
| `undo.py` | `/undo` | Annule le dernier scan. |
| `player.py` | `/player` (`p`) | Joueur, vaisseau, position. |
| `auto.py` | `/auto` | Active ou coupe les automatismes (position auto, suivi…). |
| `game.py` | `/game` (`gamelog`, `jeu`) | Lecteur du Game.log : état, événements, tail, recherche, statistiques, rejeu. |
| `evolution.py` | `/evolution` (`scevolution`) | Changement de version ou d'univers SC (décision D3). |
| `explore.py` | `/explore` (`x`, `exp`) | Navigation hiérarchique : géographie, vaisseaux, commodités. |
| `note.py` | `/note` (`notes`) | Notes personnelles par lieu ; `-e` ouvre le formulaire de l'overlay. |
| `history_cmd.py` | `/history` (`hist`) | Affiche l'historique des commandes. |
| `calc.py` | `/=` (`calc`, `calcul`) | Calculatrice. |
| `config.py` | `/config` (`c`), `/ship` (`sh`) | Configuration (vaisseaux, sc-trade, overlay, cache, `/config cache clear <type>`). |
| `refresh.py` | `/refresh` (`r`, `rf`) | Recharge les caches. |
| `debug.py` | `/debug` | Niveau de trace. |
| `help.py` | `/help` (`h`, `?`) | Aide multi-niveaux. L'alias `?` est écrasé par `info.py`. |

### API — `api/`

| Fichier | Rôle |
|---|---|
| `api/__init__.py` | Docstring du package seulement. |
| `api/uex_client.py` | Client REST UEX Corp 2.0 (11 endpoints : commodités, terminaux, prix, systèmes…). |
| `api/sctrade_client.py` | Client sc-trade.tools (JSON public, sans jeton), données communauté affichées en orange. |

### Caches et données persistantes — `cache/`

| Fichier | Rôle |
|---|---|
| `cache/__init__.py` | Docstring du package seulement. |
| `cache/manager.py` | Données statiques UEX : téléchargement, TTL 24 h, repli sur le disque si le réseau échoue. |
| `cache/models.py` | Dataclasses UEX : `StarSystem`, `Planet`, `Moon`, `Terminal`, `Commodity`, `Vehicle`… |
| `cache/price_cache.py` | Cache des prix UEX sur disque (TTL adaptatif). |
| `cache/data_manager.py` | Accès unifié aux prix : fusion UEX + scans joueur (★ prioritaires). |
| `cache/scan_prices.py` | Prix et stocks relevés par le joueur, persistants. |
| `cache/screenshot_db.py` | Base des captures d'écran déjà analysées. |
| `cache/mission_manager.py` | Groupe de missions actif, synergies. |
| `cache/mission_scan.py` | Outils partagés pour le scan de missions par lot (lieux lus : seulement les sûrs, D11). |
| `cache/place_aliases.py` | Lieux choisis par le joueur pour un texte de mission (même texte → même lieu, sans redemander) ; effacés par `/config cache clear lieux`. |
| `cache/contract_catalog.py` | Catalogue des contrats (copie locale scmdb.net, `contracts` et `legacyContracts`, sinon `global.ini` du jeu) pour reconnaître les cartes lues ; variantes départagées par donneur d'ordre, en-tête de liste et montant. |
| `cache/voyage_manager.py` | Voyages : stockage JSON, session, rétention ; départ d'étape par référence (`get_step_departure_place`). |
| `cache/notes_manager.py` | Notes du joueur par lieu. |
| `cache/evolution.py` | Mémoire des versions SC et des changements d'univers (D3). |

### Noms — `names/` (décision D6)

| Fichier | Rôle |
|---|---|
| `names/__init__.py` | Point d'entrée `resolve()`. Toute recherche par nom passe par ici. |
| `names/normalize.py` | Normalisation unique des noms (saisie, OCR, UEX). |
| `names/resolver.py` | Résolveur : lieux, terminaux, commodités, vaisseaux, nœuds du graphe ; homonymes ; références `#type:id`. |
| `names/refs.py` | Références d'objets `#type:id` et liens `uex:type:id` (décision D11). |
| `names/places.py` | Texte de lieu de mission → nœud du graphe : tournures de contrat retirées, lieu sûr ou candidats (D11). |

### Règles métier — `rules/` (pures, sans I/O, chacune testée)

| Fichier | Rôle |
|---|---|
| `rules/__init__.py` | Présentation du package. |
| `rules/stock.py` | Quantités achetables/vendables selon le statut de stock UEX (D1, D5). |
| `rules/risk.py` | Risque de ne pas écouler au terminal de vente, demi-vie 1 h (D2). |
| `rules/route_plan.py` | Chemin le plus rapide pour des livraisons : charger avant de livrer, soute jamais dépassée, temps = vol quantique + temps fixe par arrêt + manutention (8 SCU / 25 s) ; un lieu peut revenir ; ordre de chargement. |
| `rules/cargo_lot.py` | Meilleur lot de contrats de transport pour une soute : gain maximal, SCU ≤ capacité, plafond de lieux de livraison distincts, 10 contrats au plus (jeu), taille des caisses (sac à dos par groupe de destinations) ; offres gardées ou exclues par le joueur. |
| `rules/version.py` | Versions SC et changements d'univers (D3). |
| `rules/scan_match.py` | Quel terminal homonyme a été scanné (Pyro Gateway côté Stanton ou Nyx). |

### Game.log — `gamelog/`

| Fichier | Rôle |
|---|---|
| `gamelog/__init__.py` | Présentation : lecture seule du Game.log. |
| `gamelog/__main__.py` | `python -m uexinfo.gamelog` : rejouer un Game.log sans le jeu ni l'overlay. |
| `gamelog/lines.py` | Découpage d'une ligne brute (pur). |
| `gamelog/events.py` | Reconnaissance des événements (pur). |
| `gamelog/state.py` | État du joueur déduit des événements : position, système, morts, menu (pur). |
| `gamelog/places.py` | Codes de lieu internes → nom affiché et système ; noms des avant-postes (`outpost_label`). Table **unique** (pur). |
| `gamelog/follow.py` | Lecture du fichier : dernières lignes, suivi incrémental, chemin. |
| `gamelog/parser.py` | Ancien extracteur d'événements : lieu de départ de route, zone, shard (statut de l'overlay). |
| `gamelog/reader.py` | Ancien suivi incrémental, utilisé par le serveur overlay ; codes de lieu appris par zone (`game_log_zone_codes.json`). |
| `gamelog/wallet.py` | Mouvements d'argent lus dans le Game.log (récompenses, amendes, achats et ventes non refusés, achats d'objets), solde estimé depuis la dernière lecture à l'écran, gain de la session (pur). |
| `gamelog/presence.py` | Arrivée, hangar ou pad attribué, posé, départ d'une station, d'une ville ou d'un avant-poste, mort et réveil, déduits des événements (zone `Landing`) ; dans l'overlay, la position suit l'arrivée et le réveil (`[gamelog] position`) (pur). |

### Télémétrie du jeu — `telemetry/`

| Fichier | Rôle |
|---|---|
| `telemetry/__init__.py` | Présentation : flux gRPC local du jeu (127.0.0.1:2942), lecture seule, phrase secrète relue dans le profil du jeu et jamais affichée. |
| `telemetry/client.py` | Fil d'arrière-plan qui suit `TelemetryStream` (seul appel fait au jeu), se reconnecte, garde la dernière trame ; `ensure_client(ctx)` → `ctx.telemetry` ; réglage `[gamelog] telemetry`. |
| `telemetry/snapshot.py` | Trame → dictionnaire : lieu, juridiction, oxygène, air respirable, solde, contrat suivi, saut quantique, événements (pur). |
| `telemetry/proto/__init__.py` | Origine du schéma (SDK officiel CIG sc-5.0.4, somme SHA-256), commande de génération, changement fait à la main. |
| `telemetry/proto/api.proto`, `types.proto` | Schéma officiel `sc.game.telemetry.v1`, copié sans changement du SDK. |
| `telemetry/proto/api_pb2.py`, `types_pb2.py` | Code Python généré depuis le schéma (protobuf 6.33). |
| `telemetry/proto/LICENSE.txt` | Star Citizen Developer Terms and Licence, à garder avec le schéma et le code généré. |

### OCR et SC-Datarunner — `ocr/`

| Fichier | Rôle |
|---|---|
| `ocr/__init__.py` | Docstring du package seulement. |
| `ocr/engine.py` | Moteur Tesseract : lecture des terminaux et des écrans de mission. Cherche Tesseract d'abord dans `extprg/tesseract/`. |
| `ocr/contract_list.py` | Panneau des contrats du mobiGlas → cartes (titre, XP, donneur d'ordre, récompense, préfixe `[BP]`). |
| `ocr/balance.py` | Solde « CURRENT BALANCE » lu en haut à droite du terminal de marchandises ; lecture incertaine (¤ lu comme un chiffre) départagée par le solde connu. |
| `ocr/contract_watch.py` | Offres de contrats sans capture du joueur : image de l'écran prise par uexinfo après chaque clic ou coup de molette dans l'écran Contrats (Star Citizen actif, onglet OFFERS), liste et détail lus, tableau des offres (`OffersBoard`) affiché dans l'encart Offres ; mode scan lancé par bouton ou `/mission offres on|off`, image lue quand la liste et la colonne de droite ne bougent plus (le halo du titre est ignoré), liste relue après la molette seulement, liste et détail lus en parallèle, détail rattaché à la carte surlignée en vert, tableau des offres → candidates du meilleur lot (`lot_items`), boutons Meilleur lot et Vider dans l'encart ; raccourci `[contracts] hotkey` (F9, écoute bas niveau qui laisse la touche au jeu, n'agit que dans l'écran Contrats) qui lit l'offre affichée tout de suite, bip aigu si reconnue, grave sinon, clics lus ou non (`read_on_click`), bip quand la page est lue (`[contracts] beep`) ; bouton bascule « Scan Mis. » dans la barre d'état. |
| `ocr/log_parser.py` | Lecture du log de SC-Datarunner (mode A). |
| `ocr/watcher.py` | Surveillance du dossier de captures (mode B). |
| `ocr/ocr_worker.py` | OCR en arrière-plan des captures. |

### Modèles — `models/`

| Fichier | Rôle |
|---|---|
| `models/__init__.py` | Docstring du package seulement. |
| `models/player.py` | `Player` (dont le solde lu à l'écran et son heure) et `Ship`. |
| `models/scan_result.py` | `ScanResult`, `ScannedCommodity`. |
| `models/mission.py` | Mission. |
| `models/mission_result.py` | Résultat du scan de l'écran Contrats. |
| `models/voyage.py` | `Voyage` et `VoyageStep`. |
| `models/transport_network.py` | Graphe de transport (Dijkstra, cache de chemins) : Stanton, Pyro, Nyx. |

### Lieux, affichage, config, données

| Fichier | Rôle |
|---|---|
| `location/__init__.py` | Docstring du package seulement. |
| `location/index.py` | `LocationIndex` : complétion `@lieu` par chemins pointés. |
| `display/__init__.py` | Docstring du package seulement. |
| `display/colors.py` | Palette Rich (UEX cyan, sc-trade orange, profit/perte). **Seule source des couleurs.** |
| `display/formatter.py` | Console partagée, formatage des prix, SCU, distances, nom court de terminal. |
| `display/capturing_console.py` | Console Rich qui capture les rendus au lieu d'écrire dans un terminal. |
| `display/render_html.py` | Rendu natif des objets Rich en HTML structuré ; liens `uex:type:id` → mots cliquables qui portent la référence de l'objet. |
| `display/ansi_html.py` | Conversion des codes ANSI en HTML (ancienne voie, encore utilisée par le serveur). |
| `display/adaptive.py` | Tableaux à colonnes proportionnelles (missions, voyages). |
| `display/loc.py` | Forme courte des noms de lieux (affichage seulement ; plus de registre d'abréviations). |
| `config/__init__.py` | Docstring du package seulement. |
| `config/settings.py` | Lecture/écriture de `config.toml`. |
| `data/transport_network.json` | Graphe de transport (nœuds, arêtes), enrichi par `/nav populate` et `scripts/generate_locations.py`. |
| `data/cargo_grids.py` | Grilles cargo des vaisseaux (tailles de conteneurs) ; saisie et affichage `<nombre>x<taille>` (`4x32` = 4 conteneurs de 32 SCU, affiché `4×32□` comme `/trade`). |

---

## 🧪 **TESTS — `tests/`**

Lancer : `pytest` (536 tests réussis au 2026-12-20).

| Fichier | Ce qui est testé |
|---|---|
| `__init__.py`, `*/__init__.py` | Packages vides. |
| `conftest.py` | Fixtures partagées : sous-ensemble réel des données UEX (octobre 2026). |
| `test_circuit.py` | Contrats pris (offres fictives, vrai réseau) : notification du Game.log, voyage « Circuit du jour », lieux reliés, arrêt fait à l'arrivée, contrat terminé, soute, commandes `/mission offres prendre`, `pris`, `route`. |
| `test_config_cache_clear.py` | `/config cache clear <type>` n'efface qu'un type à la fois. |
| `test_dashboard.py` | Fonctions du tableau de bord `/voyage tb`. |
| `test_overlay_auth.py` | Serveur WebSocket : connexion refusée (403) sans le jeton ; `open_file` limité aux images existantes. |
| `test_contracts_window.py` | Fenêtre Contrats (offres fictives) : état envoyé à la page, offres gardées ou exclues du lot, chemin d'un contrat pris, commandes permises et refusées, session WebSocket réelle (état reçu, clic relayé à la fenêtre principale). |
| `test_telemetry.py` | Télémétrie (trames fictives, sans réseau) : lieu, vitals, saut quantique, contrat suivi gardé par révision, événements, phrase secrète lue dans le profil et jamais montrée, commande `/game telemetrie`. |
| `test_settings_form.py` | Réglages en formulaire : chaque champ s'enregistre par sa commande, valeurs non permises refusées, actions sur la flotte. |
| `test_menus.py` | Catalogue du mode souris : chaque bouton vise une commande et une sous-commande connues. |
| `test_voyage_manager.py` | `VoyageManager` : gestion des étapes. |
| `test_mission_list_filter.py` | `/mission list` suit le filtre de systèmes de `/select`. |
| `test_voyage_model.py` | Modèles `Voyage` et `VoyageStep`. |
| `cache/test_cleanup.py` | Nettoyage de la base sans trou entre versions (D10). |
| `cache/test_contract_catalog.py` | Reconnaissance des contrats (catalogue **fictif**, aucune donnée scmdb). |
| `cache/test_evolution.py` | Mémoire des versions et surveillance (D3). |
| `cache/test_cached_read.py` | Lecture UEX unique avec cache et repli (`DataManager.cached`). |
| `gamelog/test_events.py` | Reconnaissance des événements. |
| `gamelog/test_places.py` | Codes de lieu → nom et système. |
| `gamelog/test_live_crash.py` | Vrai Game.log LIVE 4.10 : crash au hangar, mort. |
| `gamelog/test_live_extract.py` | Vrai Game.log LIVE 4.10 : Seraphim → Nyx. |
| `gamelog/test_wallet.py` | Solde : textes OCR réels du terminal, mouvements d'argent sur de vraies lignes (achat refusé retiré, vente, récompense, amende, objet), estimation, session. |
| `gamelog/test_presence.py` | Arrivée, hangar, posé, départ, mort et réveil sur de vrais Game.log (Baijini Point → Terra Gateway ; deux morts le 19/10) ; terminal du lieu ; position et lieu affiché suivis par l'overlay. |
| `names/test_resolver.py` | Résolveur unique sur données UEX réelles (D6). |
| `names/test_callers.py` | Les anciennes fonctions de recherche délèguent toutes au résolveur. |
| `names/test_graph.py` | Nœuds du vrai graphe de navigation. |
| `names/test_places.py` | Lieux des missions et voyages : sûrs, proposés, mémorisés, filtres par identité (D11). |
| `ocr/test_contract_list.py` | Liste des contrats sur des mots OCR réels (20/10). |
| `ocr/test_scan_log_clear.py` | `/scan log clear` : voyant ScanLog éteint, gardé dans la config. |
| `ocr/test_contract_watch.py` | Offres lues au clic : onglet actif, empreintes, minuteurs, tableau des offres, objectifs coupés sur deux lignes. |
| `ocr/test_datarunner_log.py` | Vrai log SC-Datarunner (Pyro Gateway côté Nyx). |
| `ocr/test_engine_paths.py` | Ordre de recherche de Tesseract. |
| `rules/test_stock.py` | D1 : quantités selon le statut de stock. |
| `rules/test_risk.py` | D2 : risque de stock, demi-vie 1 h. |
| `rules/test_cargo_lot.py` | Meilleur lot sur les offres du 05/11 : soute pleine, petite soute, limite de 10, caisses trop grandes, SCU inconnus, offres gardées ou exclues. |
| `rules/test_route_plan.py` | Chemin sur des lieux fictifs alignés : collecte avant livraison, temps des arrêts, soute en deux allers, lieu repris, cargaison à bord, lieu d'arrivée, écartées, trajet inconnu. |
| `rules/test_lot_command.py` | `/mission offres lot` s'affiche (balisage des couleurs, titres à crochets « [TARGET] »), avec et sans limite de destinations. |
| `rules/test_version.py` | D3 : versions et changements d'univers. |
| `rules/test_scan_match.py` | Quel Pyro Gateway a été scanné. |

### Fixtures — `tests/fixtures/` (données réelles)

| Fichier | Contenu |
|---|---|
| `uex/cities.json`, `uex/commodities.json`, `uex/planets.json`, `uex/space_stations.json`, `uex/star_systems.json`, `uex/terminals.json`, `uex/vehicles.json` | Extraits réels de l'API UEX (octobre 2026), chargés par `conftest.py`. |
| `gamelog/format_reference.log` | Lignes de référence du format Game.log. |
| `gamelog/live_4.10_crash_cru_l1.log` | Game.log réel du 2026-10-19. |
| `gamelog/live_4.10_seraphim_nyx.log` | Game.log réel du 2026-10-07. |
| `gamelog/live_4.10_baijini_terra.log` | Game.log réel du 2026-10-30 (extrait anonymisé : zones, hangars, transactions). |
| `gamelog/live_4.10_morts_seraphim.log` | Game.log réel du 2026-10-19 (extrait anonymisé : vaisseau détruit au hangar, mort à pied, réveils à Seraphim, reconnexion). |
| `datarunner/app_2026-10-07_pyro_gateway_nyx.log` | Log SC-Datarunner réel. |
| `ocr/contract_list_words_2026-10-20.json` | Mots OCR d'une vraie capture de la liste des contrats. |

---

## 📖 **DOCUMENTATION — `docs/`**

### Référence actuelle

| Fichier | Date | Statut | Contenu |
|---|---|---|---|
| `_ANNUAIRE_UEXINFO.md` | 2026-10-29 | ✅ | Ce fichier. |
| `PLAN_DE_TEST.md` | 2026-11-05 | ✅ | Plan de test en jeu : position, morts, déconnexions, solde, mode scan des offres (bouton, raccourci, clic), meilleur lot, journal ; attendu et trace du journal pour chaque essai. |
| `INSTALL_LLAMA_SERVER.md` | 2026-11-24 | ✅ | Installer llama-server (llama.cpp) et le modèle LFM2.5-8B-A1B, Windows et Linux ; lancer, vérifier les appels d'outils. Chantier IA. |
| `INSTALLATION.md` | 2026-10-29 | ✅ | Installer et lancer sous Windows et Linux (scripts, options, OCR, Game.log, données, dépannage). |
| `ai/PLAN_IA.md` | 2026-11-24 | ✅ | Plan du chantier IA : architecture MVC, format canonique `Resultat`/`Ref`, couche `uexinfo/ai/` (moteur d'inférence, outils, MCP, agent), configuration `[ia]`, étapes 0 à 9. |
| `ai/PROMPT_CLAUDE_CODE` | 2026-11-24 | ⚠️ | Vide pour l'instant (réservé au prompt du chantier IA). |
| `ai/NOTES.md` | 2026-10-29 | ✅ | **À lire en premier** : objectifs, carte du code, dette vérifiée, pistes. |
| `ai/ACTIVITY_LOG.md` | 2026-10-29 | ✅ | Journal de chaque étape notable. |
| `ai/DECISIONS.md` | 2026-10-07 | ✅ | Décisions métier validées (D1 à D10). |
| `ai/AUDIT_2026-10-06.md` | 2026-10-06 | ✅ | Audit complet en lecture seule. |
| `ai/ETUDES_RISQUE_VERSION.md` | 2026-10-06 | ✅ | Études préalables aux décisions D2 (risque) et D3 (versions). |
| `ai/GAMELOG_SPEC.md` | 2026-10-19 | ✅ | Lignes du Game.log exploitées, formats confirmés. |
| `ai/MISSION_STELLIVERSE.md` | 2026-10-06 | ✅ | Consignes de la mission « s'inspirer de Stelliverse ». |
| `PROPOSITION_MENUS_SOURIS.html` | 2026-10-21 | ✅ | Proposition d'interface souris v2 (menus, fenêtres multiples, minage). Mise en œuvre commencée le 2026-10-30 : modes et premiers boutons (`overlay/menus.py`). |
| `scmdb_demande_autorisation.md` | 2026-10-22 | ✅ | Demande d'autorisation envoyée à scmdb.net, et suivi. |
| `TODO_zol.md` | 2026-08-03 | ✅ | Liste de choses à faire tenue par Zol. |
| `api-uex.md` | 2026-03-02 | ✅ | Référence de l'API UEX Corp 2.0 (endpoints, champs). |

### Utile mais en partie dépassé

| Fichier | Date | Statut | Contenu |
|---|---|---|---|
| `_ALL_COMMANDS.md` | 2026-04-26 | ⚠️ | Liste exhaustive des commandes ; manque `/game`, `/evolution`, `/mission offres`… |
| `bilan1_analyseFonctionnement.md` | 2026-05-20 | ⚠️ | Bilan : résolution de noms, cycle de vie des données, parallélisation. Une partie est corrigée depuis (résolveur D6). |
| `REFACTORING_PLAN.md` | 2026-04-06 | ⚠️ | Plan de refactoring ; son état est suivi dans `ai/NOTES.md` §4. |
| `route_commande_prg.md` | 2026-04-22 | ⚠️ | Plan d'une future commande `/route` (routes commerciales sc-trade.tools, sauts, SCU multi-taille). Pas implémentée. |
| `scan-ocr.md` | 2026-03-14 | ⚠️ | Décisions OCR : modes A (log Datarunner) et B (dossier de captures), toujours en place. |
| `etudes_missions.md` | 2026-03-22 | ⚠️ | Étude du système missions et voyages, implémenté depuis. |
| `grids_ships_study.md` | 2026-03-10 | ⚠️ | Étude des grilles cargo, implémentée dans `data/cargo_grids.py`. |
| `locations-stanton.md` | 2026-03-27 | ⚠️ | Catalogue des lieux de Stanton. |
| `COMPLETION_OVERLAY.md` | 2026-03-31 | ⚠️ | Spécification de la complétion Tab dans l'overlay. |
| `api-sctrade.md` | 2026-02-27 | ⚠️ | Stratégie de scraping (Playwright) ; aujourd'hui le client utilise un JSON public. |

### Archives — `docs/archive/`

| Fichier | Contenu |
|---|---|
| `README.md` | Pourquoi chaque fichier a été archivé. |
| `leChat_propositionAmelioration.md` | 20 pistes d'amélioration de Le Chat (Mistral), 2026-04-02. |
| `lechat_interface_simplifier.md` | Mode simplifié sous Textual par Le Chat, 2026-04-02. |
| `Suppr_ANSI_cli.md` | Plan de suppression de l'ANSI exécuté par Vibe (Mistral), remplacé par `CapturingConsole`. |
| `architecture.md` | Architecture du REPL d'origine (2026-02-27). |
| `commands.md` | Manuel des commandes du REPL (2026-03-14). |
| `TEXTUAL_MIGRATION.md` | Migration vers Textual, abandonnée et retirée (2026-03-09). |
| `DUAL_MODE_OVERLAY.md` | Mode dual CLI/TUI/overlay ; seul l'overlay reste (2026-03-09). |
| `OVERLAY_GRAPHIQUE_PLAN.md` | Plan « TUI v2 » de la console graphique (2026-03-17). |
| `scan-editor.md` | Éditeur de scan de l'époque REPL (2026-03-02). |
| `INFO_DIAG.md` | Transcription de la conversation de lancement du projet (2026-02-27). |
| `CONSIGNES_Sonnet_FinMars.md` | Consignes données à Claude Sonnet fin mars 2026. |
| `CONSIGNES_Sonnet_17Avril26.md` | Consignes de revue de code et plan de tests (17 avril 2026). |
| `command_result_schema.md` | Schéma `CommandResult` (2026-04-29), jamais adopté. |

---

## 🛠️ **SCRIPTS ET PROGRAMMES EXTERNES**

| Fichier | Rôle |
|---|---|
| `scripts/generate_locations.py` | Régénère `uexinfo/data/transport_network.json` depuis l'API UEX. |
| `scripts/uexinfogene.ps1` | ✅ Lanceur Windows portable : crée `.venv`, installe les dépendances au besoin, lance l'overlay. |
| `scripts/uexinfolnx.sh` | ✅ Lanceur Linux : même rôle ; vérifie WebKitGTK et Tesseract, force XWayland sous Wayland. |
| `scripts/uexinfo.ps1` | Lanceur Windows du poste personnel (`python -m uexinfo`), chemin de Python écrit en dur. |
| `extprg/SC-images/Mission_remisajour.ps1` | Recopie des captures de missions avec la date du jour, pour les tests. Seul fichier suivi de `extprg/SC-images/`. |

---

## ⚙️ **FICHIERS RACINE ET CONFIGURATION**

| Fichier | Rôle |
|---|---|
| `CLAUDE.md` | Consignes pour Claude Code : architecture actuelle, commandes, règles. ✅ |
| `README.md` | Présentation utilisateur (refonte « overlay uniquement » du 2026-04-17). ⚠️ |
| `pyproject.toml` | Paquet, dépendances, point d'entrée `uexinfo`, `testpaths = tests`. |
| `requirements.txt` | Dépendances pour `pip install -r` (dont `grpcio` et `protobuf` pour la télémétrie). |
| `.gitignore` | Exclut caches, venv, logs, `extprg/` (sauf exceptions), données utilisateur, fichiers temporaires NFS `.nfs*`. |
| `.claude/settings.json` | Permissions Claude Code du projet. |

---

## 🔒 **HORS DÉPÔT (LOCAL)**

| Emplacement | Contenu |
|---|---|
| `extprg/SC-Datarunner-UEX/` | Programme SC-Datarunner (exécutable, DLL, ~230 Mo) et son log lu par `/scan`. |
| `extprg/tesseract/` | Copie stable de Tesseract (~105 Mo), cherchée en premier par `ocr/engine.py`. Présente sur le poste Windows. |
| `extprg/SC-images/` | Captures d'écran de test. |
| `extprg/gamelogs/` | Sauvegardes datées de Game.log. |
| `.venv/` | Environnement virtuel Python. |
| `.claude/settings.local.json` | Réglages Claude Code personnels. |
| Dossier de données utilisateur (`~/.uexinfo/`, via `appdirs`) | `config.toml`, caches JSON UEX, `scan_prices.json`, `missions.json`, `voyages.json`, `history.jsonl`, notes, base des captures. |

---

## ⚠️ **ANOMALIES RELEVÉES PENDANT L'INVENTAIRE**

- Aucune en cours. Le code mort et les scripts de débogage relevés ont été supprimés le 2026-10-29.

---

## 📊 **STATISTIQUES (2026-10-30)**

| Élément | Nombre |
|---|---|
| Fichiers suivis par git | 195 |
| Fichiers Python du package `uexinfo/` | 101 |
| Commandes (`@register`) | 25, toutes chargées |
| Fichiers de tests | 34 (536 tests réussis au 2026-12-20) |
| Documents `docs/` | 37 (dont 14 dans `archive/`, 7 dans `ai/`) |

---

## 📝 **HISTORIQUE DE CET ANNUAIRE**

- **2026-10-29** : création. Inventaire complet des fichiers suivis par git, statut de chaque document, anomalies.
- **2026-10-29** (suite) : 9 documents historiques déplacés dans `docs/archive/`, `.claude/.nfs*` retirés de git, `cli/opts.py` supprimé.
- **2026-10-29** (suite) : docstrings ajoutées dans tout le code Python ; descriptions des `__init__.py` mises à jour.
- **2026-10-29** (suite) : code mort supprimé (`route.py`, `display/result.py`, `select_editor.py`), `scripts/dev/` et dossiers vides `data/` retirés, `command_result_schema.md` archivé.
- **2026-10-29** (suite) : lanceurs `scripts/uexinfogene.ps1` (Windows) et `scripts/uexinfolnx.sh` (Linux) ajoutés.
- **2026-10-29** (suite) : `docs/INSTALLATION.md` créé.
- **2026-10-29** (suite) : `names/refs.py` et `cli/choose.py` ajoutés (décision D11).
- **2026-10-29** (suite) : `tests/cache/test_cached_read.py` ; D11 missions et voyages : `names/places.py`, `cli/places.py`, `cache/place_aliases.py`, `tests/names/test_places.py`.
- **2026-10-30** : mode souris — `overlay/menus.py`, `overlay/static/menu.js`, `overlay/static/menu.css`, `tests/test_menus.py` ajoutés.
- **2026-10-30** (suite) : sécurité de l'overlay — `overlay/auth.py`, `tests/test_overlay_auth.py` ajoutés.
- **2026-10-31** : arrivée et départ automatiques — `gamelog/presence.py`, `tests/gamelog/test_presence.py`, `tests/fixtures/gamelog/live_4.10_baijini_terra.log` ajoutés ; `gamelog/arrival.py` supprimé.
- **2026-10-31** (suite) : mort et réveil, avant-postes — `tests/fixtures/gamelog/live_4.10_morts_seraphim.log` ajouté ; rôles de `presence.py`, `places.py`, `contract_catalog.py`, `contract_list.py` étendus.
- **2026-10-31** (suite) : offres au clic et déconnexions — `ocr/contract_watch.py`, `tests/ocr/test_contract_watch.py` ajoutés.
- **2026-11-01** : solde du joueur — `ocr/balance.py`, `gamelog/wallet.py`, `tests/gamelog/test_wallet.py` ajoutés ; rôle de `models/player.py` étendu.
- **2026-11-01** (suite) : journal du programme — `applog.py` ajouté ; rôles de `__main__.py` et `ocr/contract_watch.py` étendus.
- **2026-11-05** : `/scan log clear` — `tests/ocr/test_scan_log_clear.py` ajouté.
- **2026-11-05** (suite) : meilleur lot et plan de test — `rules/cargo_lot.py`, `tests/rules/test_cargo_lot.py`, `docs/PLAN_DE_TEST.md` ajoutés ; version 0.0.1-<commit>.
- **2026-11-05** (suite) : contrats pris et chemin — `rules/route_plan.py`, `cli/circuit.py`, `tests/rules/test_route_plan.py`, `tests/test_circuit.py` ajoutés.
- **2026-11-24** : réglages en formulaire — `overlay/settings_form.py`, `overlay/static/settings.js`, `overlay/static/settings.css`, `tests/test_settings_form.py` ; chantier IA — `docs/INSTALL_LLAMA_SERVER.md`, `docs/ai/PLAN_IA.md`, `docs/ai/PROMPT_CLAUDE_CODE` (rangés depuis `uexinfo/docs/`).
- **2026-12-20** : fenêtre Contrats — `overlay/contracts_view.py`, `overlay/static/contracts.html`, `tests/test_contracts_window.py` ajoutés ; rôle de `rules/cargo_lot.py` étendu (offres gardées ou exclues).
- **2026-12-21** : télémétrie du jeu — `telemetry/` (`__init__.py`, `client.py`, `snapshot.py`, `proto/` : schéma, code généré, licence) et `tests/test_telemetry.py` ajoutés ; `/game telemetrie`.
