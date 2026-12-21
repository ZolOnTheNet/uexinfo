# Notes de travail Claude — uexinfo

> Mémo de navigation rapide, maintenu par Claude. À relire en début de session.
> Source de vérité = le code. Vérifié le 2026-10-06 (commit `fd5089e`).

## 1. Objectifs du projet (ma lecture)

**But :** un overlay Star Citizen qui aide le joueur à **gagner de l'aUEC sans quitter le jeu**.

| # | Objectif principal | Commandes / modules |
|---|---|---|
| O1 | **Trading** : où acheter, où vendre, quel profit, combien de SCU | `/trade`, `/info`, `/select`, `cache/data_manager.py`, `cache/price_cache.py` |
| O2 | **Position & navigation** : savoir où est le joueur et calculer la route | `/go`, `/dest`, `/arriver`, `@lieu`, `/nav`, `models/transport_network.py`, `location/index.py` |
| O3 | **Missions & tournées** : enchaîner plusieurs étapes d'achat/vente ou missions | `/mission`, `/voyage`, `cache/mission_*.py`, `cache/voyage_manager.py`, `models/voyage.py` |
| O4 | **Collecte auto des données terrain** : prix/stock lus dans le jeu, prioritaires sur UEX | `/scan`, `/sync`, `/auto`, `ocr/`, `gamelog/`, `cache/scan_prices.py`, `cache/screenshot_db.py` |
| O5 | **Ergonomie in-game** : CLI émulé, complétion, mots cliquables, boutons | `overlay/server.py`, `overlay/static/index.html`, `cli/completer_data.py` |

**Contraintes transverses :**
- Données multi-sources fiables : scan joueur ★ > UEX (cyan) > sc-trade.tools (orange). Fonctionne hors ligne (cache périmé).
- Noms approximatifs acceptés partout (`new_babbage` = `New Babbage` = `stanton.microtech.new_babbage`).
- **Une seule implémentation par règle métier.** Les bugs passés venaient de calculs dupliqués.

## 2. Où trouver quoi (carte rapide)

| Je cherche… | Aller à |
|---|---|
| Boot / dépendances | `uexinfo/__main__.py` → `overlay/__init__.py:run_overlay` |
| Protocole WebSocket (types `cmd`, `complete`, `status`, `scan_confirm`…) | `overlay/server.py:_dispatch` (l.~300) |
| Exécution d'une commande | `server._handle_cmd` → `cli/runner.py` → `cli/commands/__init__.py:dispatch` |
| Complétion côté serveur | `server._complete_impl`, `_dyn_typed`, `_complete_dotted` + `cli/completer_data.py` |
| État global | `cli/context.py:AppContext` (`_price_cache`, `_overlay_send_fn`, `select_fn` injectés par le serveur) |
| Rendu Rich → HTML | `display/capturing_console.py`, `display/render_html.py` |
| Règles métier pures (testées) | `uexinfo/rules/` (`stock.py` quantités, `risk.py` risque D2, `version.py` versions D3) — décisions dans `docs/ai/DECISIONS.md` |
| Formatage (prix, SCU, distance, nom court terminal) | `display/formatter.py` (`fmt_distance_gm`, `terminal_short_name`) — **réutiliser** |
| **Reconnaissance de noms (UNIQUE)** | `uexinfo/names/` : `resolve(ctx, query, kinds, profile, min_level)` → `.best`, `.ambiguous`, `.candidates`. Ne jamais réécrire de recherche floue ailleurs |
| **Lieux des missions et voyages (D11)** | `uexinfo/cli/places.py` : `ensure_mission_places` (à l'enregistrement), `mission_node_map` (calculs), `place_link` (affichage), `area_ref`/`place_area` (filtres) ; lecture d'un texte : `names/places.py` ; choix mémorisés : `cache/place_aliases.py` |
| **Choisir un objet saisi (D11)** | `uexinfo/cli/choose.py` : `choose`/`decide` (un candidat sûr, sinon liste ; faute de frappe proposée) ; position/destination : `position_terminal(ctx)`, jamais `player.location` relu. Lien cliquable : `uexinfo.names.link(type, id, texte)` ; référence tapée `#type:id` |
| Classement des routes de vente | `info._route_rank_key` (prix puis distance) |
| Prix fusionnés UEX + scans | `cache/data_manager.py:terminal_prices`, `fetch_prices` (fallback : cache → API → périmé → vide) ; toute autre lecture UEX avec cache : `DataManager.cached` ; client unique : `uex_client.shared_client()` |
| TTL prix / version SC | `cache/price_cache.py` ; versions et univers : `cache/evolution.py`, `/evolution` |
| Graphe de transport | `uexinfo/data/transport_network.json` + `models/transport_network.py` |
| Logs Datarunner | `ocr/log_parser.py` |
| **Liste des contrats du mobiGlas** (OCR) | `ocr/contract_list.py` (capture → cartes) + `cache/contract_catalog.py` (reconnaissance : scmdb.net en cache local, sinon global.ini du jeu) ; `/mission offres` |
| Tesseract | copie stable `extprg/tesseract/` (cherchée en premier par `ocr/engine.py`, voir LISEZMOI.txt) |
| **Game.log** | `gamelog/` : `lines.py` + `events.py` (parseur pur), `state.py` (position, système, morts, menu), `places.py` (codes de lieu → nom + système, **unique**), `follow.py` (tail), `/game`, `python -m uexinfo.gamelog` ; spec `docs/ai/GAMELOG_SPEC.md` ; ancien `parser.py`/`reader.py`/`arrival.py` (auto-position) |
| Données utilisateur | `~/.uexinfo/` (JSON caches, `config.toml`, `scan_prices.json`, `missions.json`, `voyages.json`) |
| **Télémétrie du jeu** (5.0+) | `telemetry/` : `client.py` (fil, `ensure_client(ctx)` → `ctx.telemetry`, démarré par `server._start_telemetry`), `snapshot.py` (trame → dict, pur), `proto/` (schéma officiel CIG + code généré) ; `/game telemetrie` ; lecture seule, jamais `TriggerGameAction` |
| **Fenêtre Contrats** | `/mission fenetre` : seconde fenêtre PyWebView (`overlay/__init__.py:contracts_window`), page `static/contracts.html` connectée avec `w=contracts` (`server._contracts_session`), état `overlay/contracts_view.state` (offres, lot `mission.lot_for`, chemin `circuit.compute`) poussé après chaque commande, lecture d'offre ou événement de contrat du Game.log ; ses clics → `run_cmd` vers la fenêtre principale (commandes permises : `contracts_view.allowed`) |
| **Réglages en formulaire** | ⚙ ou `/config edit [onglet]` : tiroir à onglets (Vaisseaux, Overlay, Commerce, Scan, Affichage et traitement), `overlay/settings_form.py` (schéma, une commande existante par champ) + `static/settings.js`/`settings.css` ; testé par `tests/test_settings_form.py` |
| **Interface souris** | Proposition `docs/PROPOSITION_MENUS_SOURIS.html` (2026-10-21). Commencé le 2026-10-30 : modes console / mixte / souris (bouton à côté de ⚙, `/config mode`), panneau en colonne à droite de la sortie, catalogue des boutons `overlay/menus.py` (testé par `tests/test_menus.py`), panneau `static/menu.js` + `menu.css` insérés par `_load_html`. Reste : boutons à paramètre (listes tirées de `vocab`, saisie libre via un filtre), clic/double-clic, minage, « Remplir la ligne » |

## 3. Taille des fichiers (points chauds du refactoring)

| Fichier | Lignes | Remarque |
|---|---|---|
| `cli/commands/info.py` | 2826 | fourre-tout : résolution terminaux, formatage, routes, fetch API |
| `cli/commands/voyage.py` | 2473 | |
| `overlay/server.py` | 1925 | protocole WS + logique métier (scan_confirm, sell_calc, complétion) |
| `cli/commands/scan.py` | 1908 | |
| `cli/commands/nav.py` | 1607 | |
| `cli/commands/config.py` | 1195 | |
| `overlay/static/index.html` | 4385 | ~140 fonctions JS (CLAUDE.md disait ~20 000 lignes : faux) |

Total Python : ~28 000 lignes.

## 4. Dette connue (état vérifié)

Mission en cours : `docs/ai/MISSION_STELLIVERSE.md` · Audit complet : `docs/ai/AUDIT_2026-10-06.md`.
Plan existant : `docs/REFACTORING_PLAN.md`. État au 2026-10-06 :
- **A1** : 3 `find_terminal` différents (`cache/manager.py:491`, `info.py:2284`, `sync.py:18`). **Pas fait.**
- **A2** : `sync.py:43` accède à `ctx._price_cache._mem`. **Pas fait.**
- **B1** : `_price_fmt`/`_price_short` toujours dans `info.py`. **Pas fait.**
- **B2** : `trade.py`, `explore.py`, `scan.py` importent des fonctions privées de `info.py`. **Pas fait.**
- ~~**B3**~~ — fait le 2026-10-29 : un seul client (`uex_client.shared_client()`), lecture unique avec cache et repli `DataManager.cached` (prix des vaisseaux, scans). Les caches de résultats transformés (`rd_`, `cs_`, `tcs_` dans `info.py`) restent tels quels, avec le client partagé.
- Fait (commit `fd5089e`) : dédup du nom court de terminal, du classement de routes et de la distance Gm.
- Fait : nettoyage (`scripts/dev/`, code mort retiré), A2 (`PriceCache.delete_keys`).
- Fait le 2026-10-29 : plus de code mort connu. Supprimés : `cli/opts.py`, `cli/commands/route.py` (jamais chargé, `/nav route` suffit), `display/result.py`, `cli/commands/select_editor.py` (et `/select edit`), l'éditeur terminal de `note.py` (`/note -e` passe toujours par le formulaire de l'overlay), `scripts/dev/`, les dossiers vides `data/`, la dépendance optionnelle `playwright`.
- Vérifié le 2026-10-21 (commit `31b8d6a`, détail dans `docs/PROPOSITION_MENUS_SOURIS.html`) :
  - 25 handlers chargés par le serveur (59 noms). ~~`/route` jamais importé~~ — `route.py` supprimé le 2026-10-29 ; passer par `/nav route`.
  - Alias `?` déclaré par `help.py:964` puis écrasé par `info.py:2523`.
  - Menu contextuel au clic gauche refermé dans le même clic (`index.html:2436` + `:2547`, pas de `stopPropagation`).
  - ~~Serveur WS sans jeton ; `open_file` → `os.startfile` sur tout chemin~~ — **corrigé le 2026-10-30** (`overlay/auth.py`) : connexion refusée sans le jeton de l'instance, `open_file` limité aux images existantes.
  - ~~`/config cache clear` fait `rmtree` de tout `user_data_dir`~~ — **corrigé le 2026-10-22** : `/config cache clear <type>` (api, missions, voyages, scans, notes, historique), sans type la liste des choix.
  - ~~`/mission view` sans id appelle `input()`~~ — corrigé le 2026-10-29 : sélecteur de l'overlay.
  - ~~`display/result.py` jamais importé~~ — supprimé le 2026-10-29. Messages orphelins : `voyage_dashboard`, `opacity` (non traités par la page), `hint`, `scan_edit`, `mission_list_actions` (jamais émis).
  - État propre à une commande stocké en global (`ctx.select_fn`, `_overlay_send_fn`, `_select_event`, console de capture sans verrou) : bloque les fenêtres multiples.
  - Minage : aucune commande ; endpoints UEX existants non utilisés : `refineries_methods`, `refineries_yields`, `refineries_capacities`, `commodities_raw_prices`.

- **Réglages jamais lus** (vérifié le 2026-11-24, hors de leur affichage dans `/config`) : `trade.min_profit_per_scu`, `trade.min_margin_percent`, `trade.max_distance`, `trade.illegal_commodities` (`/config trade profit|margin|illegal` n'a aucun effet), `sctrade.ttl`, `dev.enabled`, `dev.skip_processed`, `profile.username`, `voyage.calc.favoris` (rappelé dans le récapitulatif, pas utilisé par le calcul ; `--favoris` et `--com` annoncés « non implémentés »). Sections héritées `ships`, `cargo`, `position` : repli seulement. Absents du formulaire. À décider : les brancher dans `/trade` (filtre) ou les retirer.

## 5. Environnement de test (session cloud)

```bash
pip install rich requests appdirs tomli-w rapidfuzz websockets   # pywebview ne s'installe pas ici
python -m pytest -q tests        # 160 tests OK au 2026-10-06 (pytest seul suffit : testpaths)
```
Impossible de lancer l'overlay graphique dans le conteneur. Valider par les tests et l'import des modules.

## 6. Pistes retenues (hors dette)

Repris de `docs/archive/leChat_propositionAmelioration.md` (2026-04-02), vérifiés contre le code le 2026-10-29 :
- ~~Script d'installation~~ — fait le 2026-10-29 : `scripts/uexinfogene.ps1` (Windows) et `scripts/uexinfolnx.sh` (Linux) créent `.venv`, installent les dépendances (réinstallation si `.venv` cassé ou `pyproject.toml` modifié) et lancent l'overlay. Sous Linux, `.venv` doit voir les paquets système (`gi`, WebKitGTK).
- **CI GitHub Actions** : pas de `.github/workflows/`. Lancer `pytest` à chaque push, avec les dépendances de la section 5 (pywebview ne s'installe pas sans affichage).
- **`/trade best`** : tri global des meilleures routes, toutes commodités confondues. Pas implémenté.

Demandés par le joueur le 2026-10-31 (signaux vérifiés en jeu, détail dans `docs/ai/GAMELOG_SPEC.md`), pas encore codés :
- ~~**Arrivée et départ automatiques**~~ — **fait le 2026-10-31** (`gamelog/presence.py`, branché dans `overlay/server.py:_presence_update`) : messages « Arrivée / Apparition », « Hangar attribué (taille) », « Posé », « Départ » ; la position devient le terminal de commerce principal du lieu (`names.place_trade_terminal`, règle c), réglage `[gamelog] position = auto|propose|off`. Validé sur 6 sessions réelles (19 au 31/10), toutes les arrivées nommées. Complété le 2026-10-31 : mort et réveil (position suivie), avant-postes nommés, lieu gris de la barre d'état à jour. Restent : pad (texte de notification jamais vu), destination déduite de la cible QT, « destination atteinte », terminal précis quand le joueur achète (shopName + lieu), avant-postes de Pyro et `Outpost_OLP_*` (noms non relevés).
- ~~**Déconnexion (erreur 30000 et autres)**~~ — **fait le 2026-10-31** (`error_popup` + raison lue juste avant ; changement de shard déjà signalé).
- **Offres de contrats sans capture** — **codé le 2026-10-31** (`ocr/contract_watch.py`), à tester en jeu ; reste le tri choisi par le joueur et l'association aux missions acceptées : uexinfo capture lui-même l'écran (jeu en fenêtré sans bordure, `WindowMode=2`) après chaque clic ou coup de molette dans l'écran Contrats (pynput ; seulement si Star Citizen est au premier plan et l'onglet OFFERS lu), lit la liste et le panneau de droite (destination, cargaison), et remplit un encart « Offres » : montant, SCU, caisses, rang, [BP], expiration. Tri dès la liste (scmdb). Le joueur a jugé 20 captures pour 20 contrats inacceptables.
- **Missions acceptées depuis le Game.log** : « Contract Accepted » + « New Objective: Deliver 0/96 SCU of X to Y » → mission créée sans capture, cochée dans les offres.
- **Encart soute** : contenu estimé du vaisseau piloté, calculé avec les achats et les ventes réussis (le log ne donne jamais l'inventaire ni le solde). ~~Bilan aUEC de la session~~ — **fait le 2026-11-01** : solde lu sur le terminal (OCR), estimé (≈) avec le Game.log entre deux lectures, gain de la session dans la barre d'état.
- **Transactions réussies ou refusées** : un achat suivi de `Commodity Transaction Response Error - result[…]` a échoué ; un achat ou une vente sans erreur a réussi. Nom de la marchandise : apprendre `resourceGUID` → nom avec le terminal ouvert juste avant. Aujourd'hui, `commodity_buy` compte aussi les achats refusés.
- **Lecture de la fenêtre SC-Datarunner** (UI Automation, Windows) : valeurs corrigées par le joueur, que `app.log` n'a pas. Un scan = en-tête « <Lieu> (buy|sell) : CODES », Situé à, Terminal, Type, puis nom / stock / SCU / prix. Envoi : `POST /2.0/data_submit` 200 + « Data successfully sent » + `Deleted N transient images of <capture>` dans `app.log`. La même ligne « Deleted » sans `data_submit` = scan supprimé. Dans la fenêtre, un scan envoyé se replie (titre gardé, peut être redéplié), un scan supprimé disparaît. Le clic n'est pas visible (pas d'événement UIA Invoked) : inutile.

**Techniques vérifiées le 2026-10-31, à réutiliser pour ces chantiers :**
- *UI Automation (Windows)* : `AutomationElement.FromHandle(MainWindowHandle)` puis `FindAll(Descendants, TrueCondition)` ; pour chaque élément, `ControlType`, `Name` et `ValuePattern.Value` (champs Edit et ComboBox). En Python : `comtypes` (UIAutomationCore) ou `pywinauto`/`uiautomation` ; essai fait en PowerShell (`UIAutomationClient`). Une lecture complète de Datarunner (≈ 400 éléments) prend moins d'une seconde.
- *Datarunner* : lire le processus `SC-Datarunner-UEX` ; en-tête d'un scan = élément Text qui contient `(buy)` ou `(sell)` ; dans l'ordre ensuite : ComboBox lieu, ComboBox terminal, Text environnement, ComboBox type, puis par ligne ComboBox nom, ComboBox stock, Edit SCU, Edit prix. Barre d'état = élément StatusBar (« Traitement de N capture(s) », « Données envoyées avec succès ! », affichés ~4 s). Fenêtres secondaires (confirmation « Confirmer Tout envoyer », « Envoi du rapport ») : fenêtres du même processus, enfants du bureau. Une correction n'apparaît qu'à la sortie du champ (pas chiffre par chiffre).
- *Méthode d'enregistrement* : relire la fenêtre toutes les 1,5 s ; garder le dernier état déplié de chaque scan ; suivre `app.log` ; à `data_submit` 200 + `Deleted N transient images of <capture>`, enregistrer le scan correspondant (ordre d'apparition, capture faite ~11 s avant son affichage) ; « Deleted » seul = supprimé ; deux scans identiques peuvent coexister. `app.log` tourne (fichiers `app.log.<date>`) : suivre le fichier par son nom.
- *Overlay uexinfo* : lisible de la même façon par le Pane « UEXInfo - contenu Web » (WebView2) ; le premier niveau ne montre qu'un cadre. Utile pour vérifier un rendu sans capture d'écran.
- *Game.log en direct* : `tail -F` + `grep --line-buffered` ; tout étage du tube doit vider sa sortie par ligne (`awk … fflush()`, jamais `cut`). Filtrer les lignes répétitives (`Update bubble`, `light group`, `ObstructionCheckBounds`, « Entering Armistice Zone »).
- *Script local* : `scripts/dev/watch_gamelog.py` (non suivi par git, voulu).

