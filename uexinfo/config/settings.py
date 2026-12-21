"""Configuration utilisateur — lecture/écriture ~/.uexinfo/config.toml"""
from __future__ import annotations

import tomllib
import tomli_w
from copy import deepcopy
from pathlib import Path

import appdirs

APP_NAME = "uexinfo"

CONFIG_PATH = Path(appdirs.user_config_dir(APP_NAME)) / "config.toml"

DEFAULT: dict = {
    "profile": {"username": ""},
    "ships": {"available": [], "current": ""},
    "cargo": {},
    "position": {"current": "", "destination": ""},
    "filters": {
        "systems": [],
        "planets": [],
        "stations": [],
        "terminals": [],
        "cities": [],
        "outposts": [],
    },
    "trade": {
        "min_profit_per_scu": 0,
        "min_margin_percent": 0,
        "max_distance": 0,
        "illegal_commodities": False,
    },
    "cache": {"ttl_static": 86400},
    "player": {
        "username": "",
        "ships": [],
        "active_ship": "",
        "location": "",
        "destination": "",
    },
    "scan": {
        "mode":             "ocr",
        "tesseract_exe":    "",
        "sc_log_path":      "",
        "sc_screenshots_dir": "",
        "auto_ocr":         True,   # Lancer l'OCR dès qu'un nouveau screenshot est détecté
        "hour":             2,      # Fenêtre de recherche (heures en arrière) pour /mission scan
        "session_gap":      60,     # Gap en minutes entre deux screenshots = nouvelle session
        "autopos":          "on",   # Proposer l'auto-position sur tout scan OCR/log (on|off)
        "log": {
            "autopos":      "quick",  # Proposer l'auto-position depuis le log Datarunner (on|off|quick)
        },
    },
    "auto": {
        "log":          True,   # Lire le log SC-Datarunner automatiquement si chemin défini
        "signal_scan":  True,   # Signaler les nouveaux scans/screenshots détectés
        "log_accept":   True,   # Accepter automatiquement les valeurs lues depuis le log
    },
    "overlay": {
        "hotkey": "alt+shift+u",
        "port": 8090,
        "width": 700,
        "height": 900,
        "opacity": 0.95,
        "close": "normal",  # "normal" = ✕ ferme | "dblclick" = ✕ masque, double-clic ferme
        "clock": True,      # Afficher l'horloge en fond de fenêtre
        "mode": "console",  # "console" | "mixte" | "souris" (overlay/menus.py)
        "cmdhistory": 5,    # Commandes (avec résultat) réaffichées au démarrage
        "settings_width": 560,  # Largeur du tiroir des réglages (px), réglée à la souris
    },
    "display": {
        "magasins":    True,   # Afficher la liste des magasins dans la vue terminal
        "restaurants": True,   # Afficher la liste des restaurants dans la vue terminal
        "services":    True,   # Afficher la liste des services dans la vue terminal
    },
    "sctrade": {
        "ttl":     300,    # Cache TTL en secondes
        "enabled": True,   # Activer/désactiver l'intégration sc-trade.tools
    },
    "dev": {
        "enabled":     False,   # Mode développeur — bypass des comportements de production
        "skip_processed": True, # Si True : ignorer les fichiers déjà dans la DB lors d'un import
    },
    "info": {
        "note": True,   # Afficher les notes personnelles dans la vue /info terminal
    },
    "version": {
        "live":   "",       # Version SC live active (ex: "4.0")
        "ptu":    "",       # Version SC PTU (vide si inactif)
        "active": "live",   # Environnement actif : "live" ou "ptu"
    },
    "commodities": {
        # Munitions de vaisseau (Ship Ammunition/Decoy/Noise Countermeasures) —
        # ne concernent que le ravitaillement de gros vaisseaux (ravitailleurs) ;
        # masquées par défaut ON = affichées, off = masquées des listes/tableaux.
        "shipammun": "on",
    },
    "gamelog": {
        "install_path_live": "",   # ex: C:\...\StarCitizen\LIVE — dossier contenant Game.log
        "install_path_ptu":  "",   # idem pour le build PTU, optionnel
        "enabled": "off",          # activer le tail de Game.log (zone/connexion/spawn) — on|off
        "position": "auto",        # à une arrivée : auto (position suivie) | propose (bandeau) | off
        # Télémétrie du jeu (5.0+, 127.0.0.1:2942), en lecture seule : lieu, oxygène, contrat suivi.
        # Il faut aussi « Game Telemetry » activée dans les options du jeu — on|off
        "telemetry": "on",
    },
    "log": {
        # Journal du programme (commandes, boutons, réponses, évènements) : un fichier par jour
        # dans <données uexinfo>/logs, gardé ce nombre de jours
        "days": 7,
    },
    "contracts": {
        # Mode scan des offres au lancement (sinon bouton ou /mission offres on) : après chaque
        # clic ou coup de molette dans l'écran Contrats (onglet OFFERS, Star Citizen au premier
        # plan), uexinfo capture l'écran en mémoire — on|off
        "auto_capture": "off",
        "beep": "on",              # bip quand la page est entièrement lue (passer à l'offre suivante) — on|off
        # Raccourci du mode scan : l'offre affichée est lue tout de suite (sans attendre la fin de
        # l'animation) ; bip aigu si elle est reconnue, grave sinon. La touche n'est pas retirée au
        # jeu et n'agit que dans l'écran Contrats (F9 = puissance moteur en vaisseau, sans effet
        # dans le mobiGlas). « f9 », « insert », « alt+shift+m »… ; vide = aucun
        "hotkey": "f9",
        "read_on_click": "on",     # lire aussi après chaque clic (attente de l'animation, ≤ 3 s) — on|off
        # Meilleur lot : lieux de livraison distincts au plus (0 = sans limite) ; /mission offres lot dest N
        "lot_destinations": 0,
        # Meilleur lot : un contrat par lieu de livraison (contrats déjà pris compris). Contourne le
        # bug Alpha 5.0 STARC-226529 : plusieurs contrats vers la même destination ⇒ l'ascenseur de
        # fret refuse toute la livraison — on|off (off quand CIG l'aura corrigé)
        "lot_one_per_destination": "on",
        # Chemin des contrats pris (/mission route) : minutes comptées par arrêt (atterrir,
        # hangar, décoller), en plus du vol et du chargement (8 SCU par 25 s)
        "stop_minutes": 3,
        # Dépannage : dernières images de l'écran Contrats gardées (JPEG ≈ 0,5 Mo chacune) dans
        # <données uexinfo>/logs/offres, nommées comme dans le journal (« image gardée : … ») ; 0 = aucune
        "keep_images": 30,
    },
    "voyage": {
        "calc": {
            "nbsaut":  5,    # Nb max de missions dans une proposition (--max)
            "prop":    1,    # Nb de propositions : 1=critère seul, ≥2=dist+benef+roi
            "options": "",   # Options par défaut (ex: "--boucle --station")
            "favoris": [],   # Lieux à privilégier (liste de noms)
            "exclure": [],   # Lieux à exclure systématiquement
            "gap_max": 3.0,  # Transit max entre missions avant ⚠ (Gm)
        }
    },
}


def load() -> dict:
    """Lit `config.toml` et le fusionne sur les valeurs par défaut ; renvoie les défauts si le fichier n'existe pas."""
    if not CONFIG_PATH.exists():
        return deepcopy(DEFAULT)
    with open(CONFIG_PATH, "rb") as f:
        data = tomllib.load(f)
    merged = deepcopy(DEFAULT)
    _deep_merge(merged, data)
    return merged


def save(cfg: dict) -> None:
    """Écrit la configuration complète dans `config.toml` (crée le dossier si besoin)."""
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "wb") as f:
        tomli_w.dump(cfg, f)


def _deep_merge(base: dict, override: dict) -> None:
    """Fusionne `override` dans `base` (modifié sur place), sous-dictionnaire par sous-dictionnaire."""
    for k, v in override.items():
        if k in base and isinstance(base[k], dict) and isinstance(v, dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v
