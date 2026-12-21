# Journal d'activité — Claude

> Une entrée par session ou étape notable, la plus récente en haut.
> Format : date — branche — ce qui a été fait — état des tests — suite prévue.

## 2026-11-26 — main — Réglages : ajout d'un vaisseau, largeur du tiroir
- Ajout d'un vaisseau : sous WebKitGTK, Entrée sur une suggestion de `<datalist>` envoyait le texte tapé (« HULL ») au lieu de « MISC Hull C ». Remplacé par une liste de suggestions maison dans `settings.js` (↑↓ puis Entrée, ou clic ; Échap la ferme).
- Tiroir des réglages : poignée sur le bord gauche, largeur gardée dans `config.toml` (`overlay.settings_width`, 560 par défaut, message `settings_width` sans commande affichée) ; minimum = la rangée d'onglets, qui ne passe plus sur une 2e ligne.
- Captures : Chromium sans tête fige les transitions CSS ; un `focus()` pendant l'ouverture fait défiler `body`. Injecter `*{transition:none}` dans la page de test.
- Fiche d'un vaisseau : « Enregistrer » ferme la fiche (retour à la flotte), nouveau bouton « Fermer » (sans enregistrer).
- Conteneurs non enregistrés pour « C.O. Nomad » (« Vaisseau introuvable ») : `NameIndex.resolve` découpait le nom sur ses points (notation pointée). Le nom entier est maintenant essayé d'abord (exact ou début de nom). Le journal `logs/uexinfo.log` a donné la cause.
- Liste de la flotte : la combinaison de conteneurs suit les SCU (« 24 SCU · 16×1 2×4 »).
- Grilles : saisie `<nombre>x<taille>` (`4x32` = 4 conteneurs de 32 SCU, suffixe `scu` permis), affichage `4×32□` comme le chargement de `/trade`. Pas de reprise de données (`config.toml` garde `{taille = nombre}`). Aide (`/help ship`, `/help config`), `_ALL_COMMANDS.md`, commande de la fiche et note dans `grids_ships_study.md` mises à jour. Changement d'habitude : un ancien `32x4` est lu « 32 conteneurs de 4 SCU » ; le message de confirmation montre la grille et le total.
- Tests : 531 passent.

## 2026-10-21 — Proposition d'interface souris, version 2 (réponses de l'utilisateur)

- Décisions : libellé « Trade », format long privilégié ; des groupes de boutons (pas de menu déroulant) avec chemin cliquable qui construit la commande et filtre quand il y a trop de boutons ; clic = exécute (sans paramètre) ou ouvre, double-clic = exécute sans paramètre ; minage par minerai et par lieu (ouvert sur le lieu le plus proche, raffinerie la plus proche) ; une seule fenêtre pour l'instant ; `/config cache clear` par type (clic = confirmation, double-clic = immédiat) ; jeton de sécurité accepté.
- `docs/PROPOSITION_MENUS_SOURIS.html` refait (maquette en boutons, valeurs de minage fictives), republié au même lien.
- Questions ouvertes : rangement nav/scan, source des % de minage (absente de l'API UEX), prix brut ou raffiné, sens de « remettre à zéro », ordre lots 0 et 1.
- Rien n'est codé. Tests : inchangés (267).

## 2026-10-21 — Analyse de l'interface, proposition de menus souris

**Demande :** analyser le code et proposer, dans un artefact rangé dans `docs/`, une interface souris (barre de menus et sous-menus par thème : info, commerce, missions, minage, vaisseaux, avec abréviations). Le projet peut-il ouvrir plusieurs fenêtres ?

- Livrable : `docs/PROPOSITION_MENUS_SOURIS.html` (publié en artefact) : maquette cliquable de l'overlay, arborescence (catalogue unique), abréviations, fenêtres multiples, bugs trouvés, plan par lots, 7 questions.
- Plusieurs fenêtres : pywebview ≥ 5 le permet (vérifié dans son code source 5.0.5 et 6.2.1) et le serveur accepte déjà plusieurs connexions. Mais l'état d'une commande est global (sélecteur, envoi, annulation, capture) et la fenêtre est retrouvée par son titre : à faire après les menus.
- Trouvés en passant (non corrigés, en attente d'accord) : `/route` non chargé, alias `?` en double, menu du clic gauche refermé aussitôt, WebSocket sans jeton et `open_file` sans limite, `/config cache clear` qui efface tout, `/mission view` sans id bloquant, messages orphelins, `CommandResult` mort.
- Minage : aucune commande. Endpoints UEX vérifiés par GET : `refineries_methods` (9), `refineries_yields` (215), `refineries_capacities` (20), `commodities_raw_prices` (12 lignes pour le Quantainium brut).
- Rien n'est codé. Tests : inchangés (267).

## 2026-10-08 — Game.log réel (LIVE 4.10) : formats confirmés, robustesse

**Entrée :** Game.log du 2026-10-07 (Seraphim Station → Stanton Gateway → Pyro Gateway, Nyx). Extrait anonymisé : `tests/fixtures/gamelog/live_4.10_seraphim_nyx.log`.

- Confirmés (V) : pseudo `Handle[…]`, cible QT + vaisseau, arrivée QT, `ClearDriver`, `RequestLocationInventory`, `<SystemQuit>`.
- **Bug corrigé** : l'arrivée QT ne capturait jamais le vaisseau (groupe optionnel avalé par `.*`). Le vaisseau est maintenant lu à part (`_vehicle_in`).
- Nouveaux : version (`FileVersion`), build, environnement (`PUB`) depuis l'en-tête, dans `GameState`. Aucune décision métier dessus (D3/D7 à discuter).
- Encodage : lignes cp1252 dans le log ; lecture UTF-8 puis repli cp1252 (`follow.decode`).
- Résistance : marqueurs multiples par reconnaisseur, `events.audit` + `/game stats` signalent un marqueur vu mais jamais reconnu.
- **Fixtures `.log` jamais versionnées** (règle `*.log*`) : exception `!tests/fixtures/**/*.log` ajoutée.
- Non observés : achats/ventes, missions, changement de système. Attendu : log du 2026-10-06 (achat d'aluminium).

## 2026-10-08 — .gitignore : versions de SC-Datarunner-UEX et worktrees

Ajout de `extprg/SC-Datarunner-UEX*` (archives `.7z` et dossiers `-vX.Y.Z/`) et `.claude/worktrees/`. Aucun fichier supprimé ni désuivi : seules des règles d'exclusion sont ajoutées. Tests : inchangés.

## 2026-10-08 — log SC-Datarunner réel : lecture cassée, homonymes, corrections non journalisées

**Entrée :** un vrai log Datarunner (Pyro Gateway côté Nyx, 2 scans d'achat et 2 de vente), plus des captures de l'interface de Datarunner. Extrait anonymisé dans `tests/fixtures/datarunner/`.

**Constats et corrections :**
- **Aucune marchandise n'était lue.** Datarunner a ajouté le champ `uex_name=` entre `id` et `quantity`, et la regex à ordre fixe ne correspondait plus. Remplacée par `parse_commodity_fields`, qui lit champ par champ, sans ordre ni liste fermée. `uex_name` est préféré quand il est présent. L'ancien format (dict) reste lu.
- **Terminal mal découpé** (« Pyro Gateway' - ») sur `Matched terminal: 'X' -> Y`. Corrigé par `parse_terminal_line`, qui prend le nom canonique après `->`.
- **Homonymes** (« Pyro Gateway » existe côté Stanton et côté Nyx) : `_resolve_autopos_terminal` passe par le résolveur unique (profil OCR), puis :
  1. `rules/scan_match` compare marchandises et prix avec UEX ;
  2. `_resolve_scan_batch` aligne les scans indécis sur un scan décisif de la même série ;
  3. `_gamelog_system` prend le système lu dans le Game.log ;
  4. sinon, le système du joueur.
  Sur données réelles : la vente désigne Nyx (3 correspondances contre 2), l'achat est indécidable par les prix (identiques des deux côtés) et s'aligne sur la vente.
- **Corrections faites dans Datarunner** (ajout de Waste, Tin, Organics, Gold ; quantités ; « Ship Ammunition ») : elles **ne sont pas journalisées**. `reported_count` compte les `ids_reports` des réponses UEX (8 envoyés contre 4 lus) et `_display_scan` avertit que le scan est incomplet.
- **Aucune trace dans le log du terminal choisi par l'utilisateur dans Datarunner.** UEX n'a pas encore publié les envois (encore en attente).

**Tests :** 193 réussis.

**Suite :** de vrais extraits du Game.log à l'arrivée (`/game extract`) pour fiabiliser « où on arrive », comme Stelliverse.

## 2026-10-07 (suite 4) — D10 : nettoyer la base sans trou

**Décision :** nettoyer à la source, mais toujours afficher un prix. Au pire, celui de la version précédente.

**Fait :**
- Bug : `int(is_available or 1)` changeait 0 en 1. Aucun terminal n'apparaissait jamais comme fermé. Corrigé par `_flag`.
- `CacheManager._split_closed_terminals` : 56 terminaux fermés sur 826 sont mis de côté (`closed_terminals`) et absents des recherches, de la complétion, de `/info` et de `/trade`.
- `rules/version.kept_versions` et `keep_recent_rows` : la version courante, plus la plus récente version présente juste en dessous.
- `data_manager.clean_price_rows` : point unique, appliqué dans `fetch_prices` (cache, API et cache périmé).
- `ScanPriceStore.get_rows` : les scans de la version précédente restent visibles. Avant, seule la version exacte passait.

**Vérifié :** `/info RMC` sur données réelles ne contient plus aucune ligne à 10 710 (Platinum Bay et Dumper's Depot, 4.8.3, fermés).

**Reste :** des appels directs à `UEXClient.get_prices` dans `voyage`, `scan` et `sync` (B3) ne passent pas encore par ce nettoyage.

**Tests :** 179 réussis.

## 2026-10-07 (suite 3) — pull refusé, instance masquée, filtre de `/info`

- Le `git pull` de l'utilisateur échouait à cause de modifications locales non commitées. Il tournait donc toujours sur `fd5089e` : d'où « Seraphim Station » et l'absence de trade. Je lui ai indiqué `git stash` puis `git pull`.
- PR #5 : une nouvelle instance ferme l'ancienne, restée masquée en arrière-plan. La version (commit) est affichée.
- PR #6 : plus de « Pyro Gateway (Stanton) (Stanton) ».
- **D9** : le filtre système de `/info` ne vient plus que de `/select`. Avant, le système du joueur servait de filtre par défaut. Vérifié sur données réelles : `/info RMC` montre Pyro Gateway (Nyx).
- À arbitrer : les terminaux fermés chez UEX (`is_available=0`, Platinum Bay / Dumper's Depot) apparaissent dans `/info` avec des prix vieux de plusieurs mois.

**Tests :** 173 réussis.

## 2026-10-07 (suite 2) — « je choisis Seraphim Station, il doit comprendre »

**Cause :**
- `LocationIndex` regroupait les terminaux par nom court. « Seraphim » (Admin) et « Seraphim Station » (Landing Services, Hot Dogs…) étaient donc deux lieux distincts.
- Choisir « Seraphim Station » enregistrait une boutique, sans aucun prix de marchandise.
- `/trade` réutilisait cet ID : « Aucune commodité commune ».

**Fait :**
- `names.terminal_group` (clé du lieu) et `names.trading_terminal` (terminal de commerce du même lieu, règle c).
- `LocationIndex` : une seule entrée par lieu, portée par le terminal de commerce principal.
- `@lieu` (player) et `/go`/`/dest` enregistrent toujours le terminal de commerce du lieu.
- `/trade` remplace une position ou destination déjà enregistrée sur une boutique par le terminal de commerce du lieu, et l'affiche.

**Vérifié :** sur les données UEX réelles, position « Landing Services - Seraphim Station » puis `/trade cargo 512` donnent Waste +87 % et RMC −6 %.

**Tests :** 170 réussis.

## 2026-10-07 (suite) — sortie : « Déconnecté — reconnexion dans 2s »

**Cause :** à la sortie (`/quit`, double-clic ✕), le serveur s'arrête, ce qui ferme le WebSocket. La page ne savait pas que la fermeture était voulue : elle affichait « Déconnecté » et tentait de se reconnecter.

**Fait :**
- `_quitting`, mis à vrai dès qu'une sortie est demandée ou que le message `quit` arrive : plus d'annonce ni de reconnexion.
- `_shutdown` : un minuteur de 3 s garantit `os._exit` même si la sauvegarde bloque.

**Non vérifié en vrai :** l'overlay graphique ne peut pas être lancé dans le cloud.

## 2026-10-07 — PR #1 fusionnée, port occupé, « aucun trade Seraphim → Pyro Gateway (Nyx) »

**Fait :**
- PR [ZolOnTheNet/uexinfo#1](https://github.com/ZolOnTheNet/uexinfo/pull/1) fusionnée dans `main`. La branche est repartie de `main`.
- **Port 8090 occupé** (`OSError 10048`) : l'overlay s'arrête maintenant avec un message clair. Avant, la nouvelle fenêtre se connectait à l'ancienne instance.
- **Trade Seraphim → Pyro Gateway (Nyx)** :
  - avec le nom correct, `/trade` trouve bien Waste (+87 %) et RMC (−6 %) ;
  - cause : « Pyro Gateway(Nyx) », sans espace avant la parenthèse, n'était reconnu nulle part ;
  - correction : `norm` remet un espace avant `(` ;
  - « pyro gateway » seul : ambiguïté entre Stanton et Nyx (le système du joueur est préféré), au lieu du terminal fermé « INS Jericho ».

**Valeurs modifiées (signalées) :** un terminal fermé chez UEX (`is_available=0`) passe après tous les terminaux ouverts dans la règle c.

**Tests :** 164 réussis.

## 2026-10-06 (suite 7) — statut 6, `/game`, migration des noms

**Décisions reçues :**
- Statut 6 : 85 % à l'achat, 15 % à la vente.
- Continuer la migration des noms.
- Le scan via log Datarunner n'est pas prioritaire (Datarunner lui-même a beaucoup de trous).
- Envie d'un lecteur de Game.log (`/game`) avec une touche ou un bouton pour sortir du suivi en direct.

**Fait :**
- **D5 :** statut 6 pris en compte partout : quantités, libellés, couleurs, barres. Avant, `/trade` affichait le niveau 6 comme une rupture (○○○○). La quantité de `/info` passe aussi par `rules/stock.buy_quantity`.
- **`/game` :**
  - `gamelog/lines.py`, `events.py` (parseur pur, pré-filtre puis regex), `state.py`, `follow.py` (tail incrémental) ;
  - `python -m uexinfo.gamelog <fichier> [--debug] [--all]` pour rejouer un log ;
  - `/game live` : panneau dans l'overlay, bouton ■ Arrêter, Échap ;
  - spécification clean-room dans `docs/ai/GAMELOG_SPEC.md` (faits relevés dans Stelliverse, aucun code repris) ;
  - fixture **synthétique** en attendant de vrais extraits.
- **Migration des noms (D6)** : `/nav`, `/route`, `/voyage`, missions, `/explore`, `/config`, `/player`. Ajout de `prefer_system`.

**Valeurs modifiées (signalées) :**
- `/nav` et les missions : en cas d'égalité, c'est maintenant le nom le plus court qui l'emporte, et le système du joueur en priorité. Avant, c'était le plus long ou le premier trouvé.
  - Exemples : « new » donne New Babbage (avant : HDMS-Pinewood) ; « area » donne Area 18.
  - « nyx gateway » donne la gateway du système du joueur.
  - « terra » donne Terra Mills Hydrofarm (avant : Terra Gateway).
- Les fautes de frappe dans les noms de mission sont mieux résolues (« Rayari Cantwell … Outposx » donne Cantwell, avant Anvik).

**Tests :** 160 réussis.

**Reste :** `scan._resolve_uex` et `ocr/engine` (OCR, non prioritaire), `LocationIndex.search` (complétion), puis vrais extraits de Game.log.

## 2026-10-06 (suite 6) — D4 supprimé, D6 résolveur unique

**Décisions reçues :**
- La question `/evolution` ne se pose qu'en montée de version (le PTU préfigure le LIVE).
- Il faudrait idéalement des jeux de données séparés pour LIVE et PTU (D7, à étudier).
- D6 : règles a, b et c acceptées.
- `ttl_prices` peut être supprimé.

**Fait :**
- D4 : `ttl_prices` supprimé de la configuration et de l'affichage.
- D6 : création de `uexinfo/names/`.
  - `norm` : une seule normalisation.
  - `NameIndex` : cascade exact > préfixe > contient > flou ; codes UEX en correspondance exacte seulement ; notation pointée ; abréviations de fabricants.
  - Règles a, b et c appliquées.
  - Fixtures de vraies données UEX dans `tests/fixtures/uex/`.
- Fonctions branchées sur le résolveur : `/info`, `/trade` (picker), `/go`, `/sync`, la clé canonique des scans, l'autopos des scans et `LocationIndex`.
- `CacheManager.find_*` (inutilisés) supprimés.

**Valeurs modifiées (signalées) :**
- **Priorité de terminal unique** : Admin > TDD > centre cargo > autre commerce > autre.
  - Avant, `/go` appliquait TDD > Admin, `info`/`location` mettaient Admin = TDD = Trade, et `data_manager` faisait Admin > TDD > cargo.
  - Aucun lieu UEX actuel n'a à la fois un Admin et un TDD, donc aucun effet visible aujourd'hui.
- **Seuils de ressemblance** : saisie 70, OCR 60.
  - `_find_vehicle` passe de 65 à 70.
  - Les modules OCR ne sont pas encore migrés.
- **Commodités** : « ship ammunition » donne maintenant une liste ambiguë (Size 1 à Size N) au lieu de Size 1 d'office. `_find_commodity` renvoie toujours la première.
- **`/go`** : terminaux, planètes et systèmes sont résolus ensemble (« hurston » donne la planète).
- **Lorville** : le terminal principal est « Admin - L19 Residences » (règle c), pas « CBD - Central Business District ». C'est inchangé par rapport à avant, mais à vérifier.

**Tests :** 142 réussis.

**Reste à migrer vers `names` :**
- `nav._resolve_node` et `_find_candidates`, `mission._resolve_graph_node`, `voyage._resolve_locs` ;
- `scan._resolve_uex` (OCR) et `ocr/engine` (fuzzy) ;
- `explore._match`, `config._find_vehicle`, `player._resolve_location`, `route._resolve_at`.

## 2026-10-06 (suite 5) — `/evolution` codé, début du refactoring

**Décisions reçues :** spécification de `/evolution` validée ; les réponses sont mémorisées par majeur.mineur ; les choix proposés pour D2 sont acceptés (pas de facteur cargaison, pas de colonne côté achat) ; feu vert pour le refactoring.

**Fait :**
- `/evolution` (`/scevolution`) :
  - `cache/evolution.py` : mémoire des versions et surveillance ;
  - la question s'affiche dans le runner, une fois par session ;
  - branchement dans le serveur (au démarrage : référence des ID et contrôle si la surveillance est active) ;
  - aide et complétion.
- `PriceCache` : la constante `SC_VERSION = "4.6"` est supprimée. Une entrée liée à l'univers reste valable sauf après un changement d'univers déclaré.
- Nettoyage :
  - scripts de debug déplacés dans `scripts/dev/` ;
  - `testpaths = tests` ;
  - `uex_scraper.py` et les méthodes mortes de sc-trade supprimés ;
  - `requirements.txt` aligné sur `pyproject.toml`.
- A2 : `PriceCache.delete_keys`, que `sync.py` utilise désormais (plus d'accès à `_mem`).

**Valeurs modifiées (signalées) :**
- La question n'est posée qu'en **montée** de version majeur.mineur. Un retour à une version plus ancienne (bascule PTU vers LIVE) ne la déclenche pas : choix de ma part, à confirmer.
- Les entrées de cache déjà taguées « 4.6 » restent valables tant qu'aucun changement d'univers n'est déclaré.

**Tests :** 109 réussis.

**Suite :** D6, le résolveur de noms unique (règles a, b, c à confirmer), puis B1/B2 (découpage d'`info.py`) et B3 (`UEXClient` derrière le cache).

## 2026-10-06 (suite 4) — D2 codé, règles D3

**Décisions reçues :** H = 1 h ; N = 7 jours ; option c ; un patch ne déclenche pas la question ; commande `/evolution` (`/scevolution`) à prévoir.

**Fait :**
- `uexinfo/rules/risk.py` : `sell_risk` remplace les deux anciennes formules. `/trade` et `/info` l'utilisent.
- `uexinfo/rules/version.py` : parsing de version, question au changement majeur.mineur, marqueur vX.Y, choix de la donnée la plus récente, surveillance de 7 jours. Ces règles ne sont pas encore branchées.
- Spécification de `/evolution` dans `ETUDES_RISQUE_VERSION.md` §C.

**Valeurs modifiées (signalées) :**
- Le risque affiché par `/trade` et `/info` change : formule unique à demi-vie.
- `/info` ne tient plus compte de la fraîcheur du prix d'achat (avant, elle pesait 30 %).
- `/trade` ne tient plus compte de la part de cargaison invendable (avant, elle pesait 70 %).
- Statut 6 : il donne maintenant 83 dans le risque (interpolation linéaire). Les quantités restent au défaut 0,5.

**Tests :** 93 réussis.

**En attente :** prise en compte de la cargaison et colonne côté achat (D2) ; spécification de `/evolution` (D3) ; D4, D5, D6.

## 2026-10-06 (suite 3) — D1 corrigé, études D2 et D3

**Fait :**
- **D1 :** création de `uexinfo/rules/` (règles métier pures). `stock.py` contient `buy_quantity` et `sell_quantity`. `trade.py` les utilise, et le repli « qty = 0 → cargo plein » est supprimé. 13 tests ajoutés.
- **D2 :** recherche web sur les cycles de stock (paliers de 8-10 min environ, réassort lent et variable, aucun chiffre officiel). Proposition d'une formule à demi-vie.
- **D3 :** étude version et univers (détection automatique, version sur chaque donnée, question au joueur, mode surveillance par comparaison des ID UEX).
- Le tout dans `docs/ai/ETUDES_RISQUE_VERSION.md`.

**Valeurs modifiées :** stock d'achat « Out » donne maintenant 0 SCU au lieu du cargo complet (validé par l'utilisateur). Aucun autre coefficient n'a changé.

**Tests :** 58 réussis.

**En attente :** H, cargo et côté achat (D2) ; N, option (c) et niveau de patch (D3) ; D4, D5, D6.

## 2026-10-06 (suite 2) — réponses de l'utilisateur sur l'audit

**Fait :**
- Créé `docs/ai/DECISIONS.md`, le registre des décisions métier (D1 à D6).
- Vérifié auprès de l'API UEX (`commodities_status`) : il y a 7 statuts de stock, et le 6 vaut « Very High » (72-85 %).
- Les prix UEX portent `game_version = 4.10.1`.
- `ttl_prices` n'a jamais été branché.
- Recensé une vingtaine de procédures de reconnaissance de noms.

**En attente :** réponses sur D2, D3, D4, D5 et D6. Aucun code modifié.

## 2026-10-06 (suite) — mission Stelliverse, étape 1 : audit

**Demande :** mission « améliorer uexinfo en s'inspirant de Stelliverse » (consignes dans `docs/ai/MISSION_STELLIVERSE.md`).

**Fait :** audit en lecture seule, dans `docs/ai/AUDIT_2026-10-06.md`. Aucun code modifié.

**Points saillants :**
- Deux formules de risque divergentes (`trade.py` et `info.py`).
- `qty == 0 → cargo complet` dans `/trade` : un stock « Out » donne un cargo plein.
- `SC_VERSION = "4.6"` est probablement périmée.
- `ttl_prices` est affiché mais jamais utilisé.
- Les seuils de correspondance floue diffèrent selon les modules.
- Les tests ne couvrent que les voyages. Aucune fixture `Game.log`.

**Tests :** `pytest tests` donne 45 réussis.

**En attente :** validation de l'audit par l'utilisateur avant l'étape 2. GitLab Stelliverse est accessible.

## 2026-10-06 — `claude/github-cloud-session-link-lq35n2`

**Demande :** refactoriser le projet selon ses objectifs principaux. Étape 1 : formuler les objectifs, créer des notes de navigation et ce journal.

**Fait :**
- Relu le code, les docs (`REFACTORING_PLAN.md`, `TODO_zol.md`, `bilan1_analyseFonctionnement.md`, `CONSIGNES_*`) et l'historique git.
- Vérifié l'état du plan de refactoring : A1, A2, B1, B2 et B3 sont tous encore à faire.
- Créé `docs/ai/NOTES.md` (objectifs O1 à O5, carte du code, dette) et ce journal.
- Ajouté un pointeur vers ces fichiers dans `CLAUDE.md` et corrigé la taille d'`index.html` (~4 400 lignes, pas ~20 000).

**Tests :** `pytest tests` donne 45 réussis. Le `pytest` nu échoue, car il collecte `scripts/test_*.py`.

**Suite proposée (à valider par l'utilisateur) :** voir la section « Plan de refactoring » de la réponse du 2026-10-06, reprise dans `NOTES.md` §4.

## 2026-10-19 — analyse Game.log, session longue (crash à CRU-L1)

**Demande :** vérifier le suivi de zone sur une vraie session (Everus Harbor → CRU-L1, crash, réapparition à Seraphim), puis surveiller l'activité en direct.

**Constats (parseur `uexinfo/gamelog`, rejeu `python -m uexinfo.gamelog`) :**
- Reconnus correctement : apparition, shard, zones, docking, `near_location` (RR_HUR_LEO, RR_CRU_L1, RR_CRU_LEO), cible QT LOC_RR_S2_L1, arrivée QT.
- Non reconnus : `<FatalCollision>` (crash du Constellation Taurus dans un hangar de CRU-L1) et `<[ActorState] Dead>` (mort du joueur). Le crash n'apparaît que comme `ship_leave`.
- État final faux : `location` reste « Everus Harbor » (départ QT), `qt_target` n'est pas vidé à l'arrivée, `ship` reste le Taurus détruit, `system` n'est jamais renseigné.
- Les codes `RR_*` ne sont pas traduits en noms ; les zones gardent un « : » final.
- `python -m uexinfo.gamelog` plante sur une console cp1252 (titre « ── État final ── »).

Surveillance live faite avec un script temporaire (hors dépôt). Corrections : voir la suite ci-dessous.

### Suite — corrections du parseur Game.log (même soirée)

**Demande :** l'utilisateur a validé la correction des points relevés.

**Fait :**
- `gamelog/places.py` (nouveau) : codes de lieu → nom affiché et système. Table relevée sur 317 Game.log de l'utilisateur (code d'inventaire ou cible QT atteinte, suivi du `Projected Start Location`).
- `events.py` : nouveaux reconnaisseurs vérifiés `menu` (`RequestFrontEnd`), `crash` (`<FatalCollision>`), `player_dead` (`<[ActorState] Dead>`), `down` (objet `body_` mis en récupération). Zones et notifications nettoyées (« : » final, balises `<EM4>`). Notifications de mission passées en vérifiées, et « Contract Shared » ajouté.
- `state.py` : la position suit l'arrivée QT, l'inventaire et la réapparition ; cible QT vidée à l'arrivée ; vaisseau vidé au crash ou à la mort ; système déduit des codes ; apparition dans le menu ignorée ; morts comptées sans doublon.
- `scan.py:_gamelog_system` : la règle système ↔ code est passée dans `state.py` (une seule implémentation).
- `/game` : lignes « Position », « Morts » et « Au menu ». `python -m uexinfo.gamelog` ne plante plus sur une console cp1252.
- Spec `GAMELOG_SPEC.md` mise à jour. `<Actor Death>` et `<Vehicle Destruction>` (relevés Stelliverse) n'apparaissent jamais dans les 317 logs.

**Tests :** nouvel extrait anonymisé `tests/fixtures/gamelog/live_4.10_crash_cru_l1.log`, avec `test_live_crash.py` et `test_places.py`. `test_live_extract.py::test_final_state` corrigé : il validait la position périmée (départ du saut). `pytest` donne 240 réussis.

- 22h10 : premier `<EndMission>` réel (contrat « Procure Refined Iron » terminé). Le format attendu était exact : `mission_end` passe en vérifié, avec un test sur la ligne anonymisée. `pytest` donne 241 réussis.
- 22h19 : « Contract Failed » ajouté aux notifications de mission (Defend Ship échoué), avec un test. `pytest` donne 242 réussis.
- Piste notée : `MissionId: [<uuid>]` en fin de notification permettrait de regrouper les objectifs par contrat.

**Non commité.**

## 2026-10-19 (fin de soirée) — piste « liste des contrats » (à reprendre)

**Constats :**
- Un clic sur un contrat dans le mobiGlas n'écrit rien dans le Game.log. Seuls les contrats partagés ou acceptés y apparaissent (titre et nom interne). Les contrats acceptés sont limités à 10, et certains ont des frais.
- L'XP des titres (« <EM4>625 exp.</EM4> ») vient de la traduction PolyToolSC (GerbyTV), installée par Stelliverse dans `LIVE\data\Localization\french_(france)\global.ini`. Les valeurs sont identiques aux `completionTags` des données de scmdb.net, elles-mêmes extraites du jeu.
- scmdb.net : `https://scmdb.net/data/versions.json` → `merged-<version>.json`. Licence CC BY-NC-ND 4.0. Les paliers de l'événement RSI Discovery Month (nom de code Iasi) sont dans `eventScopes`. Une copie de la version 4.10.2-live.12913470 est dans le cache utilisateur (`appdirs.user_cache_dir('uexinfo')/scmdb/`), **hors dépôt** : la réutiliser pour la mise au point, ne pas recharger le site.
- `GameOCR.extract_mission` lit déjà la liste de gauche (titre et montant en k), mais le résultat est brouillon : lignes fusionnées, montants souvent non lus.

**Décisions de l'utilisateur :**
- Tester l'usage des données scmdb sans attendre l'accord, à condition de ne rien en stocker dans le dépôt. Brouillon du mail de demande d'autorisation rédigé (EN et FR).
- **Les anciennes captures (sans Stelliverse, donc sans XP) doivent rester analysables** : la reconnaissance doit marcher avec et sans « exp. » dans les titres.
- Session de jeu sauvegardée dans `extprg/gamelogs/Game_2026-10-19_20h42_build12913470.log` (ignoré par git).

**Suite :** prototype OCR de la liste (découpage par position, comparaison aux titres du global.ini sans la partie « exp. », puis détails tirés de scmdb), évalué sur les 361 captures existantes et sur les nouvelles captures que l'utilisateur fera.

## 2026-10-20 — réparation de l'OCR (Tesseract)

**Constat :** la mise à jour de SC-Datarunner (v0.12, passage à PaddleOCR) a supprimé `dep/Tesseract-OCR`, `data/eng_sc.traineddata` et les `*.user-words` dont dépendait `uexinfo/ocr/engine.py`. Tout l'OCR échouait en silence (`TesseractNotFoundError` avalée) : la dernière capture correctement lue date du 2026-10-07 à 23h15.

**Fait :**
- Copie stable dans `extprg/tesseract/` (ignorée par git, origine dans `LISEZMOI.txt`) : Tesseract 5.5.3 et `eng_sc.traineddata` de la v0.10.0, `*.user-words` de la v0.6.8.
- `engine.py` : cherche d'abord dans `extprg/tesseract/`, puis dans SC-Datarunner. Le dossier de données n'est retenu que s'il contient le modèle. `ocr_status` : clés `bundled_exe`/`bundled_data`, mode `bundled`. Message de démarrage mis à jour dans `__main__.py`.
- Test `tests/ocr/test_engine_paths.py`. `pytest` donne 245 réussis.
- Vérifié sur de vraies captures : contrats du 11 et du 20 octobre lus (titre, récompense, objectifs).

**Reste :** l'écran « Local Market Value » de Pyro Gateway (marchandises de mission, prix dans le nom, noms sur plusieurs mots) est mal découpé par l'analyse des terminaux. C'est une limite de l'analyse, pas de Tesseract. Les `*.user-words` datent de juillet et pourraient être régénérés depuis le cache UEX.

## 2026-10-20 — lecture de la liste des contrats du mobiGlas (`/mission offres`)

**Demande :** transformer le prototype en fonction de uexinfo.

**Fait :**
- `ocr/contract_list.py` : panneau gauche de l'écran Contrats → cartes (titre, XP Stelliverse si présente, donneur d'ordre, récompense, minuteur). Découpage par position des mots (`image_to_data`), seconde lecture ciblée des montants non lus. Remplace `GameOCR._parse_mission_list` (supprimé) dans `extract_mission`. Nouveau champ `MissionResult.contracts`, enregistré dans la base des captures (`contracts`).
- `cache/contract_catalog.py` : catalogue depuis la copie locale de scmdb.net (points par catégorie d'événement, partage des points en groupe, récompense), sinon depuis le `global.ini` du jeu. Reconnaissance tolérante (rapidfuzz) : erreurs d'OCR, titre sans préfixe (« <REDACTED>: » avant un événement), variables du jeu (`([SHIP])`), départage des ex-aequo par montant puis XP. Une carte coupée en haut d'écran est recollée à la suivante, l'en-tête de catégorie est écarté. Un montant non lu ou incohérent est remplacé par celui du catalogue (marqué `*`). Téléchargement scmdb **seulement** via `/mission offres maj`, avec un User-Agent identifié, dans le cache utilisateur, et rien dans le dépôt.
- `/mission offres [today|all|maj]` : contrats de toutes les captures de la période, dédoublonnés, triés par points, avec catégorie, ✂ (points divisés en groupe) et la mention SCMDB. Ajouté à la complétion. `/scan` affiche aussi l'XP dans « Autres offres disponibles ».
- Résultat : 15 contrats sur 15 reconnus sur les captures du 20/10 (avec scmdb comme avec global.ini seul). Les captures du 11/10, avec des titres sans préfixe, sont aussi reconnues.

**Tests :** `tests/ocr/test_contract_list.py` (mots OCR réels du 20/10 dans `tests/fixtures/ocr/`), `tests/cache/test_contract_catalog.py` (catalogue **fictif**, aucune donnée scmdb). `pytest` donne 267 réussis.

**À valider :** les nouvelles captures de l'utilisateur sur d'autres styles de missions (prévues).

## 2026-10-22 — `/config cache clear` : effacement par type (lot 1 de la proposition souris)

**Constat :** `/config cache clear` faisait `shutil.rmtree` de tout `user_data_dir`, emportant missions, voyages, prix scannés, notes, historique et config, alors qu'il devait seulement « vider le cache ».

**Fait :**
- `/config cache clear <type>`, un seul type à la fois : `api` (vide le cache des prix puis recharge les données statiques comme `/refresh static` ; en cas d'échec réseau, les fichiers existants restent), `missions`, `voyages`, `scans`, `notes`, `historique` (alias `history`, `uex`, `cache`). Sans type ou avec un type inconnu : la liste des choix, sans rien effacer.
- Nouvelles méthodes `clear()` : `VoyageManager`, `NoteStore`, `ScanPriceStore` et `cli/history.py` (`MissionManager.clear` et `PriceCache.clear` existaient déjà).
- Complétion (`config cache clear`) et aide (`help.py`) mises à jour. Côté overlay, la confirmation du clic simple et le double-clic prévus par la proposition restent à faire (lot 2).

**Tests :** `tests/test_config_cache_clear.py` vérifie que chaque type n'efface que ses données, et que l'absence de type n'efface rien. `pytest` donne 276 réussis.

## 2026-10-22 (fin de soirée) — position automatique : constats et plan (rien n'est codé)

**Demande :** savoir où se trouve le joueur sans le lui demander, avec une option de configuration, et distinguer « de passage » de « posé ou dans la station ». Puis savoir sur quel terminal il se trouve.

**Constats (sessions des 19 et 20/10, détail dans GAMELOG_SPEC) :**
- Niveaux distinguables : **de passage** (arrivée de saut, zone d'armistice, juridiction ; un survol donne les mêmes lignes) ; **dans la zone de la station ou de la ville** (`Update Inventory Location` Landing → identifiant, avec le code du lieu à la même seconde ; vu pour chaque station visitée) ; **posé** (quitte le siège pilote dans la zone, ou réapparition) ; **parti** (Landing → 0). Le survol d'une station sans arrêt n'a pas encore été observé.
- **Terminal :** connu seulement à l'utilisation (`shopName` à l'ouverture de l'écran et à chaque achat ou vente). Le nom seul est parfois générique (`SCShop_Admin_lt_base_g`) : le combiner avec la zone courante.
- Les achats et ventes donnent prix, quantité (cSCU) et identifiant de ressource : format confirmé (le reconnaisseur `commodity_buy` était en « à confirmer »).

**Plan proposé (à valider) :**
- Options `gamelog.auto_position` = `off` | `propose` (bandeau [MàJ]/[Ign] actuel) | `auto`, et `gamelog.auto_niveau` = `approche` | `zone` (défaut) | `pose`.
- Reconnaître `Update Inventory Location`, les shops et le monte-charge dans `gamelog/events.py` et `state.py`, apprendre la correspondance identifiant ↔ lieu, et remplacer l'ancien `ArrivalTracker` (basé sur les dockings, peu fiables).
- Position = **terminal de commerce par défaut du lieu** à l'entrée de la zone, avec l'ordre de priorité **TDD → Admin / Commodity Shop → premier terminal de commerce** (proposé, en attente de validation), puis corrigé par le terminal réellement ouvert.
- Enregistrer automatiquement les achats et ventes (prix, quantité, terminal).

**Questions en attente :** validation du plan et de l'ordre de priorité des terminaux.

**Divers :** `scripts/dev/watch_gamelog.py` reste hors suivi, à la demande de l'utilisateur (machine locale). À corriger avant la prochaine surveillance : le décalage horaire fixé à +2 h (`LOCAL`) devient faux au passage à l'heure d'hiver le 25/10, il faut utiliser l'heure locale de Windows. `docs/Dungeon Alchemist.url` supprimé (raccourci Steam, non suivi).

## 2026-10-29 — tri des analyses Mistral, création de `docs/archive/`

**Demande :** évaluer les documents d'analyse produits par Le Chat (Mistral) et archiver ceux qui sont dépassés.

**Fait :**
- `docs/archive/` créé avec un `README.md` (date, origine, raison de l'archivage de chaque fichier).
- Archivés : `leChat_propositionAmelioration.md` et `lechat_interface_simplifier.md` (Le Chat, 2026-04-02, antérieurs à 122 commits, basés sur la TUI Textual retirée depuis), `Suppr_ANSI_cli.md` (plan exécuté par Vibe/Mistral, remplacé par `CapturingConsole`).
- Les trois pistes encore valables (script d'installation, CI GitHub Actions, `/trade best`) sont reprises dans `NOTES.md` §6.

## 2026-10-29 — annuaire des fichiers `docs/_ANNUAIRE_UEXINFO.md`

**Demande :** créer et remplir un annuaire de tous les fichiers du projet, à maintenir ensuite.

**Fait :**
- `docs/_ANNUAIRE_UEXINFO.md` : accès rapide par besoin, arborescence, une ligne par fichier suivi par git (201), statut de chaque document (à jour, en partie dépassé, historique), fichiers locaux hors git, statistiques. Couverture vérifiée : chaque fichier suivi y est nommé.
- Règle de maintenance ajoutée dans `CLAUDE.md`.
- Relevé pendant l'inventaire : `cli/opts.py` jamais importé (nouveau code mort), deux fichiers `.claude/.nfs*` commités par erreur, 9 documents de `docs/` qui décrivent l'époque REPL/Textual (candidats à l'archivage, non déplacés).

## 2026-10-29 — archivage des documents d'époque, nettoyage

**Fait :**
- 9 documents déplacés dans `docs/archive/` : `architecture.md`, `commands.md`, `TEXTUAL_MIGRATION.md`, `DUAL_MODE_OVERLAY.md`, `OVERLAY_GRAPHIQUE_PLAN.md`, `scan-editor.md`, `INFO_DIAG.md`, `CONSIGNES_Sonnet_FinMars.md`, `CONSIGNES_Sonnet_17Avril26.md`. Liens mis à jour dans `CLAUDE.md`, `README.md`, `TODO_zol.md`.
- `.claude/.nfs*` retirés de git (fichiers laissés sur le disque), `.nfs*` ajouté au `.gitignore`.
- `cli/opts.py` supprimé (jamais importé).
- Annuaire et `docs/archive/README.md` mis à jour.

## 2026-10-29 — docstrings dans tout le code Python

**Demande :** commenter l'ensemble du code Python (docstrings + logique non évidente, en français).

**Fait :**
- 463 docstrings ajoutées (fonctions, méthodes, classes, fonctions internes) dans tous les packages et toutes les commandes, plus une docstring pour chaque `__init__.py`. Il reste 35 fonctions sans docstring, toutes volontairement laissées : code mort (`display/result.py`, `select_editor.py`, `route.py`, formulaire prompt_toolkit de `note.py`) et deux `_onoff` d'une ligne dans `config.py`.
- Commentaires ajoutés là où la logique n'était pas expliquée : codes SGR (`display/ansi_html.py`), ordre des regex (`gamelog/parser.py`), heuristique du plus proche voisin (`voyage.py`), message de `/scan resync`. Les autres fonctions longues étaient déjà commentées.
- Aucun changement de comportement : `pytest` donne 276 réussis, `compileall` sans erreur.

## 2026-10-29 — suppression du code mort et des fichiers inutiles

**Demande :** un outil léger et simple (lanceur shell, boutons de l'overlay) ; retirer les fichiers inutiles.

**Fait :**
- Supprimés : `cli/commands/route.py` (jamais chargé, `/nav route` fait la même chose), `display/result.py` (jamais importé), `cli/commands/select_editor.py` et la sous-commande `/select edit` (éditeur prompt_toolkit, sans terminal dans l'overlay), l'éditeur terminal de `note.py` (`/note -e` envoie toujours le formulaire à l'overlay, même à la première commande), `scripts/dev/` (11 scripts de débogage ponctuels, la moitié visant le REPL disparu), les dossiers vides `data/` et leurs lignes `.gitignore`, la dépendance optionnelle `playwright` (aucun import).
- `/route` et `/plan` retirés de `/help`, de la complétion, de `README.md` et de `docs/_ALL_COMMANDS.md` : ces commandes n'existaient pas.
- `docs/command_result_schema.md` archivé. `CLAUDE.md` corrigé : une nouvelle commande s'importe dans `overlay/server.py`, pas dans `commands/__init__.py` (c'est ce qui laissait `/route` non branché).
- Conservés : `scripts/generate_locations.py`, `scripts/uexinfo.ps1` (commentaire corrigé), `extprg/SC-images/Mission_remisajour.ps1` (outil de test personnel).
- 181 fichiers suivis (198 avant). `pytest` : 276 réussis ; `compileall` sans erreur ; `/note -e` vérifié à la main.

## 2026-10-29 — lanceurs Windows et Linux, overlay utilisable sous Linux

**Demande :** un lanceur Windows générique (`uexinfogene.ps1`) et un lanceur pour la machine Linux actuelle (`uexinfolnx.sh`).

**Fait :**
- `scripts/uexinfogene.ps1` : trouve Python 3.11+ (`py -3`, sinon `python`, en ignorant l'alias du Microsoft Store), crée `.venv` (`.venv-win` si `.venv` vient de Linux), installe les dépendances si `pyproject.toml` a changé, recrée l'environnement s'il est cassé, lance l'overlay en UTF-8. Options `-Installer`, `-Reinstaller`, le reste passe à `python -m uexinfo`. Enregistré avec BOM pour Windows PowerShell 5.1. Vérifié sous `pwsh` (Linux) avec les chemins adaptés : analyse, installation, relance sans réinstallation, reprise après suppression de pip, transmission de `--port`/`--help`.
- `scripts/uexinfolnx.sh` : mêmes étapes ; vérifie WebKitGTK (`gi`, WebKit2 4.1/4.0) et Tesseract ; venv `--system-site-packages` (WebKitGTK vient du système) ; `GDK_BACKEND=x11` sous Wayland. L'ancien `.venv` (Python 3.12, cassé par le passage à 3.14) a été recréé par le script.
- Code de l'overlay rendu utilisable hors Windows (`overlay/__init__.py`) : le raccourci sur une touche seule n'utilise `RegisterHotKey` que sous Windows (pynput ailleurs) ; l'état affiché/masqué est suivi par `OverlayApi` hors Windows (avant : le raccourci masquait sans jamais réafficher) ; la géométrie est sauvegardée depuis PyWebView ; le presse-papiers passe par `wl-copy`, `xclip` ou `xsel` (avant : « ✓ Copié » sans rien copier). Comportement Windows inchangé.
- Lancement réel sous GNOME Wayland : serveur prêt, page connectée au WebSocket, géométrie sauvegardée, copie vérifiée avec `xclip`.
- `uexinfo/widgets/` supprimé du disque (hors git : seulement des `.pyc` de l'époque Textual).
- `pytest` installé dans `.venv` ; 276 tests réussis.

## 2026-10-29 — `docs/INSTALLATION.md`

**Demande :** noter l'installation et les lanceurs dans `docs/INSTALLATION.md`.

**Fait :** guide Windows et Linux (prérequis, lancement, bouton bureau ou `.desktop`, options, différences Linux, OCR et modèle `eng_sc`, Game.log, emplacement des données, mise à jour, dépannage, installation manuelle). Le README garde les commandes de base et renvoie vers ce guide. Le fichier `.desktop` est donné en exemple, non testé.

## 2026-10-29 — D11, partie 1 : saisie qui ne devine pas, position par identifiant

**Demande :** consolider la base selon trois règles (identité des objets, liens qui désignent un objet, saisie qui ne devine pas). Les deux questions posées (faute de frappe, lieu à plusieurs terminaux) étaient déjà tranchées par la règle 3.

**Fait :**
- `names/refs.py` : références `#type:id` (et `uex:type:id` pour les liens) ; le résolveur les traite avant tout nom. Lieu → ses terminaux, terminal → son lieu. `Port Tress*` = début de nom.
- Règle c modifiée (D6 → D11) : un lieu à plusieurs terminaux de commerce donne la liste, principal en tête (Area 18, Lorville, New Babbage, Orison, CRU-L4, CRU-L5).
- `cli/choose.py` : `choose`/`decide` (un candidat sûr accepté ; plusieurs ⇒ liste ; faute de frappe ⇒ « Vouliez-vous dire… ? » ; `ask=False` en tâche de fond) ; `position_terminal`/`destination_terminal` par identifiant (ancien enregistrement sans id relu une fois, nom exact seulement).
- Branché : `/go`, `/dest`, `/player @lieu` (objet + id, plus de `_lookup_terminal_id` par nom, plus de lieu inconnu accepté tel quel) ; `/info` (recherche libre unifiée terminal + commodité + vaisseau, position par id) ; `/trade` (bilan par id, buy/sell) ; `/sync` ; `/nav route` (départ et arrivée : `_pick_node` avec liste, `@local`/`@dest` → `#node:…` via l'id du terminal, plus de découpage deviné ni de ressemblance silencieuse) ; calcul de vente de l'overlay (distances par id de terminal).
- Supprimés (inutilisés) : `nav._find_candidates`, `nav._show_candidates_choice`.
- Tests : 288 réussis (nouveaux : références, cas « Ship Ammunition - Size 7 », listes, faute de frappe, annulation, position par id).

## 2026-10-29 — D11, partie 2 : liens qui désignent un objet

**Fait :**
- Rendu : un lien Rich `[link=uex:type:id]` devient un mot cliquable `.cw` avec `data-ref` (`display/render_html.py`). Liens posés sur les noms raccourcis des tableaux : marchandises d'un terminal (`_entry_ns`, tableau d'achat), terminaux d'une commodité (`_term_sys_cell`, qui repère aussi position et destination par identifiant), `/trade` achat, vente et bilan, étapes et destinations de `/nav` (`_node_link`).
- Page : le clic, le double-clic et le menu contextuel envoient `#type:id` quand le mot en porte une. Le vocabulaire envoyé par le serveur donne la référence de chaque nom qui désigne un seul objet (`refs`).
- Supprimé : la devinette des noms tronqués « … » côté page (premier nom connu qui commence pareil : c'était le problème « Amm…7 »), le repli sur le texte souligné, le registre d'abréviations (`loc.py`) et la réécriture des lignes tapées (`resolve_cmd_line` : « Faithful Dream Station » devenait « Faithful Dream Station Station »), le message `loc_abbrevs`, `trade._term_entry` (inutilisé).
- `@lieu` affiche la fiche de la position enregistrée (par identifiant), plus celle du texte tapé.
- Référence de nœud (`#node:…`) comprise là où un terminal est attendu : les terminaux de ce lieu exact.
- Essai réel (vrai cache) : `/go lorville` → liste de 2 ; `/dest lorvile` → « Vouliez-vous dire » ; `/go qqqqqq` refusé ; `/nav route @local to @dest` par identifiants ; `/info #commodity:207` → Ship Ammunition - Size 7 ; `@port tressler` → 44 liens de marchandises. `node --check` sur le JS de la page : OK. 290 tests.

## 2026-10-29 — D11, partie 3 : lecture UEX unique avec cache

**Fait :**
- `api/uex_client.py:shared_client()` : un seul client (une session HTTP, un passage Cloudflare) au lieu de 14 `UEXClient()` créés à chaque lecture. `/nav populate` garde son client à délai long.
- `DataManager.cached(key, method, ctx, **params)` : lecture UEX générique, cache frais → API → cache périmé → []. Branchée sur les prix d'achat et de location des vaisseaux et sur les prix lus par `/scan`. Les caches de résultats transformés (distances `rd_`, conteneurs `cs_`, `tcs_`) gardent leur forme, avec le client partagé. Dette B3 close.
- Test `tests/cache/test_cached_read.py` ; 294 tests réussis.

## 2026-10-29 — D11, partie 4 : missions et voyages

**Demande :** que les missions et les voyages suivent les mêmes trois règles.

**Constat :** les lieux des missions étaient du texte (OCR ou saisie), relus par nom à chaque calcul avec une heuristique (premier candidat, mots retirés à la fin, gateway choisie par le système majoritaire) ; tableau de bord, `--to`, `--exclude` et filtre « stations » comparaient des morceaux de nom ; `mm.get("x")` prenait la première mission dont le nom contient « x ».

**Fait :**
- Modèle : `MissionObjective.source_ref`/`destination_ref`, `Voyage.departure_ref`/`arrival_ref`, `VoyageStep.departure_ref` (`node:<nom>`), relus et écrits en JSON (anciens fichiers compatibles).
- `names/places.py` : texte → nœud (tournures de contrat retirées) : sûr, ou candidats (homonymes, nom approchant, mots retirés à la fin = proposition seulement). `cli/places.py` : `resolve_place` (règle 3, choix mémorisé dans `cache/place_aliases.py`), `ensure_mission_places` (à l'enregistrement : `/mission add`, ajout depuis la liste des scans et formulaire d'édition sans liste possible → lieux sûrs seulement, signalés « à préciser »), `refresh_places` (anciennes missions : lieux devenus sûrs reliés sans rien demander), `mission_node_map`, `place_link` (lien, ou « ? »), `place_area`/`area_ref`.
- Calculs par référence : distances de `/mission list`/`view` et de la liste de l'overlay, `/voyage` (fiche, analyse, calcul automatique, boucle), cargaison suggérée (terminaux du lieu exact, prix par identifiant), tableau de bord (départ d'étape par référence, missions retenues par référence de départ, départ tapé → liste de nœuds).
- Filtres de `/voyage calc` par identité : `--to`/`--exclude` désignent un lieu, une planète ou un système (règle 3) et sont comparés à ce qui contient réellement chaque lieu (`place_area`) ; `voyage.calc.exclure` ambigu → ignoré avec un avertissement ; « stations » d'après le type du nœud, plus des mots-clés.
- `/mission lieux [id]` : départager les lieux à préciser ; `/config cache clear lieux` : oublier les choix mémorisés. Missions désignées par nom : plusieurs ⇒ liste (`MissionManager.find`) ; `/mission view` sans id : sélecteur de l'overlay au lieu de `input()`.
- Page : lieux de la liste des missions = liens avec référence, « ? » si à préciser.
- Au passage : rendu HTML d'un texte multi-ligne dont la couleur s'étend sur deux lignes (cassait « Aucune mission ne passe par… ») ; affichage `/voyage calc` hors overlay (balisage coupé). Supprimés : `_resolve_locs`, `_loc_terminals`, `_loc_is_station`/`_STATION_KW`, `_infer_step_departure`, l'ancien `mission._resolve_graph_node`.
- Essai réel (vrai cache, missions de test dans un dossier temporaire) : tournures de contrat reconnues, « Pyro Gateway » → liste avec Nyx en tête, fautes de frappe proposées, `/mission view livraison` → liste, tableau de bord par référence, `--exclude Stanton` / `--to Nyx` par identité, formulaire d'édition qui garde les références. 309 tests réussis.

## 2026-10-30 — retours d'essai sous Linux

**Signalé :** fenêtre impossible à déplacer ; un clic sur un lieu affiche « /dest #station:6 » ; `/ship add MISC_Hull_B` → « _find_vehicle() got an unexpected keyword argument 'quiet' ».

**Fait :**
- `/ship add` : le relais `config._find_vehicle` transmet `quiet` (oubli de la partie 1 de D11). Test ajouté ; audit des autres appels `quiet=`/`ask=` : aucun autre relais en cause.
- Commande d'un clic : exécutée sur la référence, mais affichée (écho, historique ↑, `history.jsonl`) avec le nom de l'objet (`choose.display_line`) : « /dest Port Tressler ».
- Déplacement de la fenêtre sous Linux : vérifié qu'en Wayland natif la fenêtre ne connaît pas sa position (0, 0) et que GTK ignore le déplacement demandé par l'application. Désormais la barre de titre appelle `begin_drag` (GTK `begin_move_drag` : le gestionnaire de fenêtres déplace, X11 comme Wayland), avec repli sur le calcul de la page d'après le pointeur. `run_overlay` passe aussi par XWayland sous Wayland quand il est lancé directement (`python -m uexinfo`), comme le script. Appel GTK vérifié sans erreur dans les deux modes ; le geste à la souris reste à confirmer par l'utilisateur.
- 311 tests réussis.

## 2026-10-30 — vaisseaux ajoutés pas reconnus comme les autres

**Signalé :** après `/ship add MISC_Hull_B` (512 SCU bien repris), le Hull B n'est pas reconnu comme les vaisseaux déjà présents.

**Cause :** la page reçoit la liste des vaisseaux (noms reconnus, colorés, cliquables) au démarrage seulement ; elle n'était renvoyée qu'après `/refresh`, `/voyage` et `/mission`. Par ailleurs, `/ship set|remove|cargo` et `/player ship set|scu|remove` ne trouvaient un vaisseau de la flotte que par son nom enregistré exact (« Hull B » → « Vaisseau inconnu »), et `/player ship add` enregistrait le texte tapé sans reconnaître le vaisseau.

**Fait :**
- Vocabulaire renvoyé aussi après `/ship`, `/player` et `/config`.
- Flotte selon D11 (`config.py`) : `_add_ship` (un seul ajout pour `/ship add` et `/player ship add` : vaisseau UEX reconnu, nom complet retenu ; liste ou proposition sinon, rien d'ajouté si annulé ; nom inconnu de UEX accepté comme vaisseau perso) et `_pick_ship` (nom enregistré, nom UEX court ou complet, début ou partie d'un seul nom ; plusieurs ⇒ liste).
- Barre d'état : distance position → destination calculée entre les lieux retrouvés par l'identifiant des terminaux (avant : noms de terminaux passés au graphe, qui ne les connaît pas).
- 313 tests réussis.

## 2026-10-30 — double Entrée après `info …`, `dest …`

**Signalé :** taper `info dest` (ou autre) affiche la liste avec `/info` : il faut valider deux fois de suite.

**Cause :** la liste de complétion qui s'ouvre en tapant pré-sélectionnait sa première ligne, et Entrée appliquait cette ligne au lieu d'envoyer la commande. Une réponse de complétion arrivée après l'envoi pouvait aussi rouvrir la liste sur une saisie vide.

**Fait (`overlay/static/index.html`) :**
- Liste ouverte en tapant : rien de pré-sélectionné, Entrée envoie la ligne telle quelle (le serveur ajoute le `/` aux commandes connues, et la règle 3 de D11 tranche les noms). Tab prend l'item sélectionné, ou le premier ; les flèches en choisissent un, et Entrée l'applique alors.
- Liste demandée (Tab, Ctrl+Espace) : premier item pré-sélectionné, comme avant.
- `sendCmd` annule la complétion en attente ; une réponse tardive sur saisie vide est ignorée.
- `docs/COMPLETION_OVERLAY.md` : touches mises à jour.
- Rappel donné au joueur : les SCU d'un vaisseau ajouté viennent de la fiche UEX du vaisseau (`/vehicles`, cache local), retrouvée par `/ship add`.

## 2026-10-30 — `/info dest`

**Fait :** `/info dest` (ou `destination`) affiche la fiche du terminal de destination, retrouvé par son identifiant (`destination_terminal`, D11 règle 1). Aide, complétion et `_ALL_COMMANDS.md` mis à jour ; test ajouté (314 tests réussis).

## 2026-10-30 — mode souris, premier pas : bouton de mode et panneau de boutons

**Demandé :** un petit bouton à côté de ⚙ pour passer de la console pure à un « tableau de boutons », avec la possibilité de mélanger les deux (d'après `docs/PROPOSITION_MENUS_SOURIS.html`).

**Fait :**
- Trois modes : **console** (comme avant), **mixte** (barre des thèmes au-dessus de la sortie + ligne de commande ; un thème ouvre son groupe, un second clic ou Échap le referme), **souris** (un groupe toujours ouvert, ligne de commande masquée, « ⏳ en cours ■ Arrêter » dans le panneau). Bouton `sb-mode` juste avant ⚙ (la roue dentée est en bas à droite) ; aussi `/config mode console|mixte|souris`. Mode enregistré dans `[overlay] mode`.
- Catalogue `uexinfo/overlay/menus.py` (Info, Trade, Missions, Vaisseaux, Réglages), envoyé à la connexion (message `menus`) ; chaque bouton envoie une commande existante (même dispatch que la saisie). Premier pas : commandes sans paramètre et groupes ; chemin cliquable pour remonter ; la commande d'un bouton s'affiche au survol. Un clic de bouton ne vide pas la saisie en cours (`sendCmd(text, keepInput)`), et un bouton ne part pas pendant qu'une commande tourne.
- `static/menu.js` + `static/menu.css` insérés par `_load_html` (premier découpage de `index.html`).
- `tests/test_menus.py` : chaque bouton vise une commande chargée par l'overlay et une sous-commande connue. 360 tests réussis. Rendu des trois modes vérifié en capture (Chromium headless) ; à confirmer dans l'overlay.
- Pas encore : boutons à paramètre (listes tirées de `vocab`, filtre/saisie libre), double-clic, minage, « Remplir la ligne ».

## 2026-10-30 — mode souris : panneau en colonne à droite

**Demandé :** les boutons en haut à droite plutôt qu'en bandeau au-dessus de la sortie, qui réduisait la partie utile.

**Fait :**
- `#output` et `#mouse-panel` dans une rangée `#main-row` : le panneau est une colonne à droite, calée en haut, et la sortie garde toute sa hauteur. Mode mixte, groupe fermé : seulement la colonne étroite des thèmes. Groupe ouvert : colonne de 250 px (45 % de la largeur au plus), thèmes, chemin, boutons empilés, commande survolée en dessous (rien ne bouge au survol).
- « ⏳ en cours ■ Arrêter » en bas de la colonne, en mode souris seulement (en mixte, la ligne de commande a déjà ⏳ et Échap×2).
- La largeur de rendu envoyée au serveur (`cols`) se mesure sur la zone de sortie, plus sur toute la fenêtre : les tableaux ne passent pas sous la colonne.
- Rendu vérifié en capture (Chromium headless, port fermé). Incident : une première capture, lancée sur le port 8090, s'est connectée à l'overlay ouvert de l'utilisateur ; aucune commande envoyée (historique vérifié), seule la largeur de rendu a pu changer jusqu'au prochain redimensionnement ou redémarrage. Les captures se font désormais sur un port fermé.

## 2026-10-30 — sécurité de l'overlay : jeton WebSocket, `open_file` limité

**Demandé :** commencer par la faille notée « Haute » dans NOTES §4 (accord du 2026-10-21 sur le jeton).

**Fait :**
- `uexinfo/overlay/auth.py` : à chaque lancement, un jeton aléatoire (`secrets.token_urlsafe`) est inséré dans la page (`__WS_TOKEN__`) et exigé à la connexion (`ws://localhost:8090/?t=…`). Sans lui, le serveur répond 403 avant la poignée de main (`process_request`) : une page web ouverte dans un navigateur ne peut plus envoyer de commande ni lire la sortie. L'incident de capture noté plus haut (une page de test connectée à l'overlay ouvert) n'est plus possible.
- Le jeton est aussi écrit dans `overlay.token` (dossier de config de l'utilisateur) : la relance suivante le lit pour demander à l'ancienne instance de se fermer. Le nouveau jeton n'est écrit qu'après cette fermeture. Une ancienne version, sans jeton, accepte encore la demande.
- `open_file` n'ouvre plus que des images existantes (`.png .jpg .jpeg .bmp .webp`) ; tout autre chemin est refusé et journalisé (avant : `os.startfile` sur n'importe quel chemin, donc un exécutable).
- Pas de contrôle d'origine : la page est chargée depuis une chaîne HTML (origine variable selon le moteur), le jeton suffit.
- `tests/test_overlay_auth.py` (vrai serveur sur un port libre : 403 sans jeton ou avec un faux, connexion avec le bon). 364 tests réussis. À confirmer dans l'overlay réel.

## 2026-10-31 — session de jeu : approche, transactions, Datarunner (observation, pas de code)

**Demandé :** automatiser uexinfo quand le jeu tourne (arrivée et départ sans confirmation, hangar ou pad), comprendre l'échec du chargement automatique, lire la fenêtre de SC-Datarunner pour avoir les corrections du joueur.

**Observé en direct (Game.log, `app.log`, UI Automation) :**
- Six achats avec chargement automatique refusés (`AutoLoadStartFailed`, `CargoCreationFailed`), quelle que soit la quantité ; le même achat livré au fret passe. Bug du jeu (build du 30/10), pas de uexinfo.
- Trajet Baijini Point → Terra Gateway : départ, arrivée, hangar attribué, posé, tous datés (`docs/ai/GAMELOG_SPEC.md`). Vente : +102 012 aUEC sur la session.
- Fenêtre SC-Datarunner (Qt 6) entièrement lisible ; corrections vues (produit, prix) ; envoi et suppression distingués avec `app.log`. Fenêtre uexinfo (WebView2) lisible aussi.
- Chantiers notés dans `docs/ai/NOTES.md` §6 (arrivée/départ automatiques, encart soute, transactions refusées, lecture Datarunner).

## 2026-10-31 — arrivée et départ automatiques

**Demandé :** que uexinfo sache tout seul, avec le jeu ouvert, où est le joueur : approcher une station ou une ville vaut arrêt, et le départ doit se voir ; messages d'arrivée, de départ, d'atterrissage, hangar ou pad.

**Fait :**
- `gamelog/events.py` : trois reconnaisseurs vérifiés — `place_zone` (`Update Inventory Location … Landing [a] -> [b]`), `landing_request` (« Hangar Request Completed »), `ship_elevator` (taille du hangar).
- `gamelog/presence.py` (pur) : `PresenceTracker` → « 📍 Arrivée / Apparition », « 🅷 Hangar attribué (hangar moyen) », « 🅿 Pad attribué », « ⬇ Posé », « 🛫 Départ ». Pièges vus sur les vrais logs : lieu nommé 11 à 55 s après une apparition ; « Hangar Request Completed » aussi au départ (n'est une attribution que dans les 3 min après l'arrivée).
- `names.place_trade_terminal` : lieu du Game.log → terminal de commerce principal (règle c) ; « Terra Gateway » → `Admin - Terra Gateway (Stanton)`, « Area18 » → TDD Area 18, « Grim HEX » → `Admin - GrimHEX` (nom UEX de la station : Green Imperial Housing Exchange).
- Overlay (`server.py:_presence_update`) : messages dans la console, position mise à jour à l'arrivée par identifiant (D11), réglage `[gamelog] position = auto|propose|off` (défaut auto) ; identifiants de zone appris gardés dans `game_log_zone_codes.json`. Remplace la proposition [MàJ]/[Ign] déclenchée par l'amarrage (`gamelog/arrival.py`, supprimé : l'amarrage apparaît aussi à pied).
- Tests : `tests/gamelog/test_presence.py` sur un extrait anonymisé du log du 30/10 (`live_4.10_baijini_terra.log`). Rejoué sur les 6 sessions sauvegardées : toutes les arrivées nommées. 375 tests réussis. Rejoué sur la session en cours : « Apparition à Terra Gateway ». À confirmer dans l'overlay en jeu.

## 2026-10-31 — mort et réveil, avant-postes, contrats Covalex, lieu affiché

**Demandé :** repérer la mort et remettre la position à la station ou ville du réveil ; reconnaître la dernière capture de contrats ; corriger « (Baijini Point) » affiché en gris à côté de la position.

**Fait :**
- Mort : `[ActorState] Dead` au nom du joueur (vaisseau détruit) ; mort à pied (aucune ligne) déduite d'une réapparition **sans écran de chargement** (`CLoadingScreenComponent::Enter`, nouveau reconnaisseur `loading_screen`). Vérifié sur 9 morts (15-28/10) : chaque mort suivie de « 🏥 Réveil à Seraphim Station » ; rien en Arena Commander (pas de `<Join PU>` depuis le menu) ni pour les PNJ. « ClearDriver » juste après un crash n'est plus un « Posé ». Le retour au menu remet le suivi à zéro.
- Au lancement de l'overlay, la session déjà lue est rejouée sans annonce (`GameLogTail.read_seen`), pour reconnaître une mort à pied dès la première réapparition vue.
- Zone déjà connue : l'arrivée attend « Spawned! » (quelques ms) avant d'être annoncée (une réapparition passait pour une arrivée).
- Avant-postes : `places.outpost_label` (Rayari, ArcCorp Mining Area, Shubin, HDMS), noms vérifiés contre UEX ; retour dans la zone quittée en moins de 2 min non annoncé.
- Lieu gris de la barre d'état : suit arrivées, réveils, départs ; masqué s'il date d'une session précédente ou répète la position (venait d'un départ de route QT de la veille, gardé dans la config).
- Contrats : catalogue scmdb étendu aux `legacyContracts` (1 565 → 1 856 ; Covalex « Rookie Rank - … Cargo Haul ») ; préfixe `[BP]` mal lu retiré du titre ; « S0 EXP » lu 50 ; variantes départagées par donneur d'ordre et en-tête de liste. Capture du 31/10 17h08 : 7/7 reconnus (2/7 avant).
- 381 tests réussis. Observé : erreur 30000 à 17h53 (serveur muet 30 s, `Channel Process Disconnection cause=30000`), pas liée à uexinfo.

## 2026-10-31 — déconnexions, offres de contrats lues au clic

**Demandé :** annoncer l'erreur 30000 et les autres déconnexions ; avoir la liste des contrats sans faire une capture par contrat (« pour une vingtaine de contrats c'est déjà 20 captures, c'est beaucoup »).

**Fait :**
- Déconnexion : reconnaisseurs `disconnect` (`<Channel Process Disconnection> cause=… reason=…`) et `error_popup` (`<Error Popup Opened> errorCode=…`, écrit seulement quand le jeu affiche l'erreur) ; message « ⚠ Déconnexion du serveur (erreur 30000 : le serveur ne répond plus depuis 30 s (serveur ou réseau)) » ; codes expliqués 30000, 30013, 30028, 70003, 19000, 19005, sinon la raison lue. Rejoué sur 340 Game.log : les 12 fenêtres d'erreur trouvées, aucune sortie normale annoncée.
- `ocr/contract_watch.py` : après chaque clic ou coup de molette, si Star Citizen est au premier plan (jeu en fenêtré sans bordure, `WindowMode=2`) et l'onglet OFFERS actif (bouton vert, sans OCR), uexinfo capture l'écran en mémoire (0,1 s), relit la liste si elle a changé et le panneau de droite s'il a changé (1,5 s chacun, `extract_mission(img, full=False)`), et met à jour l'encart « Offres » de l'overlay : montant, SCU (catalogue, puis détail), caisse max, rang, [BP], temps restant, objectifs. Réglage `[contracts] auto_capture = on|off`.
- Catalogue : cargaison, caisse, rang tirés de scmdb (`haulingOrders`, `minStanding`).
- OCR : minuteur « Sm 11s » lu 5m 11s (les offres expiraient à tort) ; objectifs coupés sur deux lignes ou précédés d'une puce mal lue regroupés (`_objective_sentences`), « N8 » → « NB ». Capture du 20/10 : 6 objectifs sur 6 (une quantité lue 986 au lieu de 96).
- 390 tests réussis. **À tester en jeu.**
- Suite (remarque du joueur : « un bouton permettant de lancer le scan », « il y a des animations des textes, plus il y a de texte, plus cela prend de temps ») : **mode scan des offres** lancé par un bouton (Missions → « Scanner les offres (au clic) ») ou `/mission offres on|off`, arrêté seul après 20 min sans écran Contrats ; `[contracts] auto_capture` (défaut off) le lance au démarrage. Plus de délai fixe après le clic : une image toutes les 0,4 s jusqu'à deux images identiques (texte fini d'écrire), 8 s au plus ; un nouveau clic annule l'attente en cours (`stable_frame`). 394 tests réussis.

## 2026-11-01 — solde du joueur, bip du mode scan

**Demandé :** « as tu un moyen de connaitre la somme d'argent que possède le joueur ? » puis « oui, essayons aussi de gérer cette info » ; un bip quand la page des offres est entièrement lue.

**Fait :**
- Le Game.log n'écrit jamais le solde (342 logs). `ocr/balance.py` lit « CURRENT BALANCE » sur chaque capture de terminal de marchandises (0,5 s de plus) : sur 70 captures d'août à octobre, toutes lues ; le ¤ lu comme un chiffre (4 fois) est départagé par le solde connu ; un 5 lu 8 sur l'ancienne interface d'août, corrigé à la capture suivante.
- `gamelog/wallet.py` : récompenses, amendes, achats et ventes (refus retirés), achats d'objets ; solde estimé (≈) depuis la dernière lecture, gain de la session. Reconnaisseurs `reward`, `fine`, `trade_refused` ; vente lue dans `amount[…]` (le montant était à 0) ; `SendShopBuyRequest` reconnu comme achat d'objet.
- Barre d'état : « 11 350 555 ¤ +50 250 » (≈ si estimé, gain de la session en vert ou rouge, date de lecture au survol). Solde gardé dans `config.toml` (`player.balance`, `balance_ts`).
- Écart constaté le 30-31/10 entre demandes et solde lu (vente de 439 642 non créditée) : l'estimation reste une estimation.
- Mode scan des offres : bip court (`winsound`) quand la dernière image en attente est lue ; `[contracts] beep = on|off`.
- 401 tests réussis. **À tester en jeu.**

## 2026-11-01 — mode scan des offres plus rapide

**Signalé :** « c'est très très lent ! et il s'arrête souvent à des informations de gauche » (capture du 01/11 19:23).

**Cause :** un halo lumineux bouge sans cesse sur le titre et au centre de l'écran Contrats : deux images n'étaient jamais identiques, chaque lecture attendait les 8 s maximum ; ce halo abîme aussi le titre lu (« BP 14Junior Rank - smaf Haul »), si bien que le détail n'était rattaché à aucune offre (seule la liste s'affichait).

**Fait :**
- Fin de l'animation jugée sur la liste et la colonne de droite (récompense, objectifs), hors titre et centre.
- Liste relue au premier passage et après un coup de molette seulement (la surbrillance de l'offre cliquée ne la fait plus relire).
- Liste et détail lus en même temps ; titre, récompense et objectifs du détail aussi (un Tesseract chacun) ; lecture de l'onglet retirée en mode scan. Sur la capture : 5,7 s → 3,1 s, 1,7 s pour un clic sans liste.
- Détail rattaché par le montant quand le titre est abîmé (55 750 ↔ « 55k ») : les 4 livraisons de l'offre trouvées (19 SCU). Prix « (2436aUEC/scu) » retiré du nom de la marchandise.
- 401 tests réussis. À retester en jeu.

## 2026-11-01 — bouton Scan Mis., détail rattaché à la carte surlignée, journal du programme

**Demandé :** « un bouton dans toutes les interfaces (Scan Mis.) », gris arrêté et vert en marche (bascule) ; comprendre pourquoi certaines missions ne sont pas reconnues (5 captures de 19:42-19:43) ; « un log du programme général … les commandes tapées, les boutons souris utilisés, les réponses, avec une semaine ».

**Fait :**
- Barre d'état : bouton bascule « Scan Mis. » (gris / vert), visible dans les trois modes ; état poussé par le statut (`offers_scan`). Attente du texte stable plafonnée à 3 s (le décor transparent bouge toujours).
- Captures : la liste était reconnue, le détail n'était rattaché à aucune offre 3 fois sur 6 (titre abîmé par le halo, 67 500 lu 87 500, carte au titre illisible, montant non lu). La carte cliquée est surlignée en vert (G − R ≈ 35 contre ≤ 21) : `selected_card` la retrouve et le détail lui est rattaché ; montant du détail ignoré s'il contredit la carte ; carte sans titre lisible nommée par le détail. 6 captures sur 6 rattachées.
- `uexinfo/applog.py` : journal `<données uexinfo>/logs/uexinfo.log`, un fichier par jour, `[log] days = 7` ; commandes avec leur origine (saisie, « bouton <libellé> »), réponses en texte avec la durée, autres messages de la page, évènements du jeu (arrivée, mort, déconnexion…), lectures du mode scan (attente, durée, cartes reconnues ou non avec le texte lu, carte surlignée, rattachement). Texte seul, jamais d'image.
- 404 tests réussis. À tester en jeu.

## 2026-11-01 — mode scan : attente jugée sur le texte clair

**Constaté dans le journal (tests du soir) :** chaque lecture attendait le plafond (3,6-3,7 s) : l'écran n'était jamais vu stable ; lecture du détail 0,6-1,3 s ; les 7 détails cliqués rattachés à la bonne offre.

**Fait :** stabilité jugée sur le texte clair seulement (`text_signature` : pixels > 150, 48×48), le fond transparent n'y entre plus ; seuil 20 points (deux offres différentes : ≥ 44 sur les captures du 01/11). Le journal note les écarts mesurés à chaque attente, pour régler le seuil sur de vrais chiffres. 404 tests réussis.

## 2026-11-05 — /scan log clear

**Demandé :** « une commande /scan log clear pour effacer le clignotement du scan log un peu trop ancien ».

**Fait :** `/scan log clear` marque le log de SC-Datarunner actuel comme vu (rien n'est lu ni effacé) ; gardé dans la config (`scan.log_seen_mtime`), car le dernier log vu n'était retenu qu'en mémoire : le voyant se rallumait à chaque lancement d'uexinfo. Le voyant se rallume au prochain scan de Datarunner. Aide et complétion mises à jour. 405 tests réussis.

## 2026-11-05 — raccourci du mode scan des offres

**Demandé :** « une touche ou une combinaison de touches pour indiquer une nouvelle mission (avec possibilité de répéter la même mission — ce serait la dernière qui est prise) ».

**Constaté dans le journal du 05/11 :** l'attente du texte stable ne marche pas en jeu : écarts de 30 à 170 points entre deux images (seuil 20), presque chaque lecture attend le plafond (3,8 s). Montant de carte lu 363 000 et 322 000 pour 63 000 et 22 500 (« ¤ » lu « 3 »). La première lecture a pris le texte de l'overlay posé sur la liste.

**Fait :**
- `[contracts] hotkey = "alt+shift+m"` (réglable : « f10 »…, vide = aucun) : l'écran est capturé à l'appui et le détail relu même s'il semble inchangé ; même offre plusieurs fois : la dernière lecture gagne. Posé par RegisterHotKey (fonctionne quand Star Citizen est au premier plan) ; `_Win32HotkeyListener` accepte modificateurs, lettres et chiffres ; `start_hotkey()` réutilisable. `[contracts] read_on_click = on|off` pour garder ou non la lecture après chaque clic.
- Montant : quand la carte a un chiffre de trop devant le montant du détail (363k / 63 000), le montant du détail est gardé.
- 408 tests réussis. À tester en jeu.

## 2026-11-05 — meilleur lot, plan de test, version 0.0.1-<commit>

**Demandé :** « on commence » le choix d'un lot d'offres pour le vaisseau (« n'oublie pas qu'il faut imaginer l'interface souris comme l'interface textuelle ») ; un plan de test ; un numéro de version « 0.0.1-code du commit ».

**Fait :**
- `rules/cargo_lot.py` (pur) : sac à dos 0/1 — gain maximal, SCU ≤ soute, 10 contrats au plus, caisses de la mission ≤ plus grande caisse du vaisseau ; SCU exacts (détail) ou estimés au plus haut (catalogue, « ≤ ») ; offres écartées avec leur raison.
- Clavier : `/mission offres lot [scu] [max N]` (soute du vaisseau actif par défaut), `/mission offres vider`. Souris : boutons « Meilleur lot » et « Vider » dans l'encart Offres, et dans le thème Missions ; boutons `data-cmd` génériques dans les sorties (même commande, notée « bouton … » au journal). Offres : collectes et livraisons gardées (`pickups`, `drops`).
- `docs/PLAN_DE_TEST.md` : essais en jeu avec attendu et trace du journal.
- Version : `__version__ = "0.0.1"` (pyproject aussi, était 0.1.0) ; `version_string()` = « 0.0.1-<commit> » dans la bannière, la console et le journal.
- 414 tests réussis.

## 2026-11-05 — lot limité en destinations, raccourci F9

**Demandé :** « le nombre de contrats n'est pas un bon critère mais le nombre de destinations totales oui » ; « on va prendre F9 … si le logiciel ne voit pas de mobiGlas, alors il ignore le F9 ».

**Fait :**
- `rules/cargo_lot.py` : plafond `max_destinations` de lieux de livraison distincts (plusieurs contrats vers la même station = une destination ; `place_key` rapproche les noms lus par l'OCR) ; sac à dos refait pour chaque groupe de N destinations (2 000 groupes au plus) ; offre au détail non lu = une destination propre ; 10 contrats restent la limite du jeu. `/mission offres lot dest N`, `[contracts] lot_destinations` ; boutons « ≤ 2 dest. », « ≤ 3 dest. » (encart) et thème Missions ; ligne « Destinations : N — … ».
- F9 (vérifié dans le profil de touches par défaut : puissance moteur en vaisseau, rien dans le mobiGlas) : `[contracts] hotkey = "f9"`. RegisterHotKey retire la touche au jeu ; elle n'est donc posée que pendant que l'écran Contrats (bouton OFFERS vert, vérifié toutes les 0,5 s sur ce seul bouton) est affiché, et rendue au jeu ailleurs.
- 418 tests réussis. À tester en jeu.

## 2026-11-05 — F9 écouté comme la souris, bip après F9

**Demandé :** « un bip quand le contrat est reconnu après une touche F9, comme quand c'est auto ».

**Constaté dans le journal (10:36-10:38) :** F9 posé par RegisterHotKey à l'ouverture de Contrats, mais aucun appui reçu (pas de capture) ; F9 n'était pris par aucun autre programme. Les clics, eux, arrivent (crochet souris bas niveau).

**Fait :** raccourci écouté par le crochet clavier bas niveau de pynput (`keyboard.Listener` + `HotKey`), comme la souris : la touche n'est plus retirée au jeu (plus besoin de la poser et la retirer selon l'écran) ; à l'appui, capture, et si l'onglet OFFERS n'est pas visible la touche est ignorée (notée au journal avec la raison). Bip après F9 : aigu si l'offre est reconnue (rattachée), grave et plus long sinon. 419 tests réussis. À tester en jeu.

## 2026-11-05 — F9 plus rapide

**Demandé :** « le système réagit toujours lentement quand je fais F9 ».

**Constaté dans le journal (11:16) :** F9 reçu ; mais après un coup de molette, la lecture du raccourci relisait aussi la liste (2,6 s) et le bip attendait la fin ; un second F9 pendant ce temps attendait son tour (bip 1,5 s après l'appui). Par ailleurs, chaque clic en jeu hors de l'écran Contrats déclenchait jusqu'à 4 s de captures d'écran en boucle avant d'être écarté.

**Fait :**
- Raccourci : le détail est rattaché dès qu'il est lu, bip immédiat (≈ 0,7 s) ; la liste se relit ensuite. Liste à relire : rattachement par titre et montant (les cartes connues ne sont plus à leur place) ; sinon après la liste, comme avant.
- Le crochet clavier rend la main tout de suite : capture et contrôle de l'écran dans un fil à part (un crochet lent retarde tout le clavier).
- Clic hors de l'écran Contrats : attente abandonnée dès deux images sans l'onglet OFFERS (0,8 s), au lieu de capturer jusqu'à 4 s.
- 420 tests réussis. À tester en jeu.

## 2026-11-05 — moisson d'offres de 12:00 : montants, rattachements, en-têtes

**Demandé :** « regarde la nouvelle moisson de mission, si on peut faire quelque chose dessus ».

**Constaté (journal 12:00-12:02, code avant « F9 plus rapide ») :**
- Montants : le catalogue scmdb 4.10.2 donne 258 250 (Member … Small), 363 000 et 510 500 (Rookie … Direct Bulk), 523 000 (Rookie … Large) : ce sont les montants des **cartes** ; le détail perd un chiffre (lu 58 250, 63 000, 51 050, 8 250). La règle du matin (« carte avec un chiffre en trop devant → montant du détail ») était fausse : elle mettait 58 250 au lieu de 258 250. **Valeur métier changée :** un montant de détail à plus de 1 500 ¤ de la carte est écarté, la carte l'emporte.
- 12:00:59 : détail « Junior … Small Shipment » rattaché à la carte surlignée « Rookie … Large Shipment » (liste plus à jour) → objectifs sur la mauvaise offre.
- En-têtes de groupe (« HAULING PLANETARY », « DELIVERY ») et texte de l'overlay lus comme des cartes, devenus des offres sans montant.

**Fait :** montant de la carte prioritaire ; carte surlignée ignorée quand son titre désigne un autre contrat (`_other_title` : un mot sans équivalent de chaque côté, « junior/rookie », « small/large ») → rattachement par titre et montant ; carte ni reconnue ni chiffrée : pas d'offre (garde sa place pour la carte surlignée). 424 tests réussis.

## 2026-11-05 — images du mode scan gardées pour le dépannage

**Demandé :** « garder rapidement quelques images pour le dépannage, si cela ne consomme pas trop de temps et d'espace disque ». Lève la règle « images jamais écrites » pour ce seul usage.

**Fait :** `keep_image` : chaque image de l'écran Contrats lue est enregistrée en JPEG (qualité 80, ≈ 0,3 Mo en 2560×1440, 0,05 s dans un fil à part, la lecture n'attend pas) dans `<données uexinfo>/logs/offres/` ; seules les 30 dernières restent (`[contracts] keep_images`, 0 = aucune). Le journal note « image gardée : offre-AAAAMMJJ-HHMMSS-mmm.jpg » juste avant la lecture correspondante. Rien hors de l'écran Contrats. Commentaires de `[contracts]` remis d'accord avec le code (F9 jamais retiré au jeu ; `read_on_click`). 425 tests réussis.

## 2026-11-05 — moisson « oubliée », /select et missions, variantes par système

**Demandé :** « select ne sélectionne pas bien les missions, positionné sur Pyro et j'ai que Stanton » ; puis « je viens de faire une moisson, tout est oublié alors que j'ai eu des dizaines de bips ».

**Constaté (journal 15:20-15:29) :** `/select system pyro` puis `/mission list` : `/mission list` montre le catalogue des missions **enregistrées** (anciennes, Stanton) et ne suivait pas `/select`. La moisson (92 détails rattachés) n'était pas perdue mais **aucune commande ne réaffichait le tableau des offres** : « Offres du mobiGlas » (`/mission offres`) lisait les anciennes captures d'écran ; le tableau vivait en mémoire seulement (perdu à la relance). scmdb : variantes au même titre selon le système (« Rookie Hauler … Direct Bulk » 363 000 Stanton / 510 500 Pyro), ignorées par la reconnaissance.

**Fait :**
- `/mission offres` (et le bouton « Offres du mobiGlas ») réaffiche le tableau du mode scan quand il a des offres ; anciennes captures : `/mission offres captures`.
- Tableau gardé sur disque (`<données uexinfo>/offres.json`, écrit à chaque mise à jour, relu au lancement du mode scan ; offres expirées ou vues il y a plus de 12 h sans minuteur écartées) ; « Vider » l'efface aussi sur disque.
- `/mission list` suit `/select system` (+inclus / -exclus) d'après les lieux reliés des missions (D11 : sans lieu relié, la mission reste visible) ; nombre de missions masquées signalé ; renvoi vers `/mission offres` si la liste est vide.
- Catalogue : `CatalogContract.systems` (scmdb) ; à titre égal, la variante du système du joueur (`places.player_system`) passe en premier (mode scan et `/mission offres captures`).
- 430 tests réussis.

## 2026-11-05 — « /mission offres lot tourne sans résultat »

**Constaté :** uexinfo inactif (0,08 s de processeur en 5 s) : pas un calcul long, une page qui attend. Deux défauts : (1) `_cmd_offers_lot` — la ligne d'en-tête, modifiée avec la limite de destinations, finissait par `")[/{C.DIM}]"` sans `f` : balise fermante invalide, la commande plantait à chaque appel (non couvert par les tests : seule la règle pure l'était) ; (2) `CapturingConsole.print` gardait l'objet **avant** que Rich ne l'imprime : l'erreur affichée par `_exec_sync` était suivie d'une seconde, au rendu HTML dans `_handle_cmd`, hors protection → ni réponse ni « done », sablier sans fin. Lot à 3 destinations sur 60 offres : 48 s → 2,8 s (`_knapsack` borné au nombre de candidates et à leur total de SCU, même résultat).

**Fait :** f-string corrigée ; `CapturingConsole` ne garde un objet qu'après une impression réussie ; rendu HTML protégé dans le serveur (repli sur le texte, avertissement au journal). Test `tests/rules/test_lot_command.py` (rendu complet, titres à crochets, `dest 2`, soute donnée). 431 tests réussis.

## 2026-11-05 — aide de /mission offres

**Demandé :** « il n'y a pas d'aide pour /mission offres, il en faut une ».

**Fait :** `/help mission offres` et `/mission offres aide` (déroulé de la moisson, F9 et bips, toutes les sous-commandes, vaisseau actif, réglages `[contracts]`, lecture du lot) ; bouton « Aide des offres » dans le thème Missions ; complétion `aide` ; l'aide de `/mission` décrit `offres` (tableau du mode scan) et `offres captures`. 432 tests réussis.

## 2026-11-05 — offres d'ici et vers la destination

**Demandé :** « il faut aussi que offres indique les missions de là où on est et là où on veut aller (étoile, surlignement…) ».

**Fait :** tableau des offres : ★ collecte à la position du joueur, ⚑ livraison à sa destination (`places.player_places`, nœuds retrouvés par identifiant ; un système entier n'est pas pris) ; ligne surlignée, en gras quand l'offre fait les deux ; tri : les deux, puis l'une, puis le montant ; légende sous l'en-tête. Rapprochement des noms lus par l'OCR (`_same_place` : même nom court, ou contenu en mots entiers de 5 lettres au moins) : signalement seul, rien n'est enregistré (D11). Offre au détail non lu : pas de lieux, pas de marque. 433 tests réussis.

## 2026-11-05 — contrats pris et chemin

**Demandé :** « il faudrait aussi analyser les missions prises, afin de trouver le meilleur chemin » ; proposition validée (« oui, c'est très bien ») : chemin en temps, 3 min par arrêt, contrats dans le voyage actif, fenêtre « Contrats » à faire ensuite.

**Constaté :** le Game.log écrit « Contract Accepted:  <titre> <EM4>50 / 200 exp.</EM4> », « Contract Complete », « Contract Failed » (vu sur le log du jour et les sauvegardes) ; pas de notification d'abandon.

**Fait :**
- `rules/route_plan.py` : chemin le plus rapide (vol + 3 min par arrêt + 8 SCU / 25 s), collecte avant livraison, soute jamais dépassée, lieu repris si besoin (livraisons croisées, deux allers), livraisons de même trajet regroupées ; recherche complète avec élagage, plafonnée (40 livraisons : < 0,5 s, chemin approché signalé).
- Offres : livraisons gardées avec leur lieu de collecte (`Offer.legs` : même marchandise, ou seule collecte), numéro de ligne, bouton « Pris », « ✔ pris » ; les offres prises sortent du meilleur lot.
- `cli/circuit.py` : offre prise → mission du voyage actif (« Circuit du jour » créé au besoin), lieux reliés une fois (D11) ; notifications du Game.log ; arrivée ou atterrissage au prochain arrêt → arrêt fait ; tableau des offres partagé dès le lancement (relu du disque).
- `/mission offres prendre N`, `/mission route [suivant|fin|libre|aide]`, `/mission pris` ; boutons du thème Missions ; barre d'état « 🗺 ➜ prochain arrêt » (clic : le chemin) ; réglage `[contracts] stop_minutes = 3`.
- **Valeur métier nouvelle (D12)** : chemin jugé en temps, 3 min par arrêt.
- 454 tests réussis.

## 2026-11-24 — réglages en formulaire

**Demandé (2026-10-30) :** tous les réglages en présentation graphique : flotte en liste (double-clic = vaisseau actif, affiché « >>> Hull B <<< » ; clic = petit formulaire des caractéristiques), formulaires qui arrivent de la droite, onglets Overlay, Commerce, Scan, Affichage et traitement ; chaque entrée à mots-clés en liste déroulante avec une explication ; vérifier les réglages réellement utilisés.

**Fait :**
- `overlay/settings_form.py` : onglets et champs (mot-clé + explication, nombres bornés, textes, options à cocher), envoyés à la connexion (`settings_schema`) ; valeurs et flotte (`settings`) à la connexion et après chaque `/config`, `/ship`, `/auto`, `/player`. La page envoie `settings_set` (clé, valeur) ou `settings_ship` (action) ; le serveur refuse toute valeur hors liste ou hors bornes, puis passe la commande existante par `_handle_cmd` (visible dans la sortie, sélecteur D11 si un nom d'ajout est ambigu).
- `static/settings.js` + `settings.css` : tiroir à droite (⚙, `/config edit [onglet]`, boutons « Réglages… » et « Gérer ma flotte… » du mode souris), fiche du vaisseau en second tiroir (conteneurs par taille, total, capacité, grille du modèle UEX, vaisseau actif, retirer en deux clics). Échap ferme la fiche puis le tiroir. Les changements faits pendant une commande attendent la fin (`flush` dans `stopSpin`). La page traite enfin le message `opacity` (`/config opacity`).
- Commandes : `/config edit`, `/config version live <X.Y>` ; `/ship cargo` ne coupe plus un nom qui contient un « x » (MISC Freelancer MAX) et `32x0` seul efface la grille ; une liste pointée reçoit `""` pour se vider ; `overlay.mode` et `overlay.cmdhistory` dans les valeurs par défaut.
- Réglages lus mais sans commande jusqu'ici (`gamelog.position`, `contracts.*`, `log.days`, venus des commits du 2026-10-31 au 2026-11-05) : clés pointées de `/config` et champs du formulaire.
- Audit des réglages : profit, marge, illégales, distance max, `sctrade.ttl`, `dev.*`, `voyage.calc.favoris` ne sont lus nulle part (détail dans NOTES §4) ; ils ne sont pas dans le formulaire.
- `tests/test_settings_form.py` : chaque champ passé par sa commande, valeur relue identique ; 519 tests réussis (après rebase sur les commits contrats). Rendu vérifié en capture (Chromium headless, port fermé) ; à confirmer dans l'overlay.
- Rangement : docs IA déplacés de `uexinfo/docs/` vers `docs/INSTALL_LLAMA_SERVER.md` et `docs/ai/` (`PLAN_IA.md`, `PROMPT_CLAUDE_CODE`).


## 2026-12-04 — aide des réglages complétée

**Demandé :** « est-ce que l'aide est à jour de ces modifications ? » (commits du formulaire des réglages et des grilles `<nombre>x<taille>`).

**Constaté :** grilles, `/config edit` et `_ALL_COMMANDS.md` déjà à jour ; manquaient dans `/help config` : `/config version live <X.Y>` et les clés pointées `gamelog.position`, `contracts.*`, `log.days`.

**Fait :** `cli/commands/help.py` — ces entrées ajoutées avec leurs valeurs par défaut (aucune valeur changée) ; `/help ship` cite `/config edit ships`. 531 tests réussis.

## 2026-12-20 — Game.log de l'Alpha 5.0, fin des contrats

**Demandé :** lire le nouveau Game.log, corriger le suivi des contrats, chercher d'autres informations utilisables.

**Constaté :** en 5.0, « Contract Complete » n'est plus écrit : un contrat fini restait dans le chemin. Les titres à plus de deux paliers d'XP (« 50 / 500 / 1000 / 2000 / 4000 exp. ») étaient mal nettoyés. Les contrats en cours sont réannoncés à chaque connexion.

**Fait :**
- Identifiant du contrat (`MissionId`) lu dans les notifications et gardé (`Mission.game_id`) ; `<EndMission>` retire le bon contrat : terminé, échoué, abandonné, retiré par le jeu. Valable en 4.10 et en 5.0, même avec deux contrats au même titre. Pas de doublon à la reconnexion.
- Titres : tous les paliers d'XP retirés.
- GAMELOG_SPEC : section Alpha 5.0 et lignes encore à exploiter (destructions, partage, virements, équipage, livraisons faites).
- 536 tests réussis ; pas encore essayé en jeu.

## 2026-12-20 — fenêtre Contrats, télémétrie activée

**Demandé :** « ajoute la ligne et commence la fenêtre Contrats » (télémétrie du jeu introuvable dans les options ; fenêtre Contrats validée le 2026-11-05 : fenêtre séparée, onglets Offres, Lot, Chemin).

**Télémétrie :** l'option est dans Options › « Comms, FOIP, VR & Head Tracking » › Game Telemetry ; la traduction française installée (15/11) n'a pas son texte. Ligne `server.game.telemetry.enabled = 1` ajoutée au `user.cfg` du jeu avec l'accord du joueur (copie : `user.cfg.uexinfo-bak`). À vérifier au prochain lancement : « Local services server is running on 127.0.0.1:2942 » dans le Game.log.

**Fait :**
- `/mission fenetre [offres|lot|chemin|fermer]` (bouton « Fenêtre » de l'encart, thème Missions) : fenêtre PyWebView à part, déplaçable, toujours devant ; place gardée (`overlay.contracts_*`), rouverte au lancement si elle l'était.
- Onglets : Offres (mêmes numéros que `/mission offres prendre N`, tri par colonne, détail au clic, case du lot ☐ 📌 ✖, Pris), Lot (comme `/mission offres lot`, Exclure / Garder / Rendre au calcul), Chemin (comme `/mission route`, Arrêt fait, Finir à la destination, contrats pris) ; vaisseau et plafond de destinations.
- Chaque clic est une commande exécutée par la fenêtre principale (`run_cmd`), notée au journal ; commandes permises seulement (`contracts_view.allowed`).
- Nouvelles commandes `/mission offres garder|exclure|auto N` ; `best_lot` prend les offres gardées d'abord, exclut les autres (`rules/cargo_lot.py`) ; calcul du lot mis en commun (`mission.lot_for`).
- 573 tests réussis ; rendu des trois onglets vérifié en capture (Edge sans affichage, données fictives). Pas encore essayé dans l'overlay ni en jeu.


## 2026-12-20 — un contrat par destination (bug 5.0 de l'ascenseur de fret)

**Demandé :** « ajoute le réglage un contrat par destination ». Livraison refusée à Everus Harbor (fer et stims depuis Lorville, deux ascenseurs) : « Your current selection includes contracted resources that can't be accepted » ; Game.log : `Failed_NonMissionItems` puis `Failed_FreightEntitiesMismatch`. Bug connu : Issue Council STARC-226529 (« Freight elevators not accepting contracted cargo »), déclenché par plusieurs contrats de transport vers la même destination ; un seul contrat passe. Les notes de version 5.0 le donnaient pour corrigé.

**Fait :**
- `rules/cargo_lot.best_lot(..., one_per_destination, busy)` : deux contrats du lot ne livrent jamais le même lieu (`place_key`), ni un lieu où va déjà un contrat pris ; sac à dos par groupes (une offre au plus par lieu), offres à plusieurs destinations essayées par ensembles sans lieu commun ; raisons des offres écartées.
- Réglage `[contracts] lot_one_per_destination` (**on par défaut** — change le meilleur lot proposé jusqu'ici, signalé au joueur) : `/config`, formulaire des réglages (Commerce), bouton « 1 contrat/lieu » de la fenêtre Contrats ; lieux des contrats pris : `circuit.busy_destinations`. Ligne de rappel sous `/mission offres lot`. Aide et complétion à jour ; plan de test 4c.10.
- 582 tests réussis ; pas encore essayé dans l'overlay ni en jeu. À remettre à off quand CIG aura corrigé STARC-226529.

## 2026-12-21 — main — télémétrie du jeu (lecture seule)
- pip (pas uv) : `grpcio` 1.86.1 et `grpcio-reflection` installés dans le Python 3.12. protobuf était passé en 7.x et cassait `opentelemetry-proto` : ramené à 6.33.6, `grpcio-reflection` en 1.81.2. Ajoutés à `pyproject.toml`/`requirements.txt` : `grpcio>=1.70`, `protobuf>=6.33.5`.
- Le jeu ne publie pas la réflexion gRPC (UNIMPLEMENTED). Schéma tiré du SDK officiel CIG sc-5.0.4 (GitHub cig-oss, SHA-256 vérifiée), code Python généré dans un venv jetable (grpcio-tools 1.81.2). Licence : Star Citizen Developer Terms (gratuit, non commercial, Star Citizen seulement), copiée dans `telemetry/proto/LICENSE.txt`.
- Phrase secrète : `GameTelemetryPassphrase` dans `user/client/0/Profiles/default/attributes.xml`, relue à chaque connexion, jamais affichée.
- Nouveau `uexinfo/telemetry/` (client en fil d'arrière-plan, `snapshot` pur), `/game telemetrie [on|off]`, bouton Jeu › Télémétrie, réglage `gamelog.telemetry` (on par défaut, formulaire Scan › Game.log). Seul appel : `TelemetryStream`, jamais `TriggerGameAction`.
- Essai réel (jeu lancé) : lieu Stanton › Hurston › Everus Harbor (id `RR_HUR_LEO`, même code que le Game.log), solde, oxygène, air respirable, contrat suivi et son objectif lus.
- Tests : 594 passent (`tests/test_telemetry.py`, 10 nouveaux). Pas encore essayé dans l'overlay relancé.
- Suite : alerte casque (`breathable` faux + oxygène qui baisse, visible fenêtre cachée), position automatique par l'id du lieu, contrat suivi relié aux contrats pris.
