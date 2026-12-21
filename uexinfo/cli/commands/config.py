"""Commande /config avec affichage en colonnes amélioré."""
from __future__ import annotations

import uexinfo.config.settings as settings
from uexinfo.cli.commands import register
from uexinfo.display import colors as C
from uexinfo.display.formatter import console, print_error, print_ok, print_warn, print_info, section


@register("ship", "sh")
def cmd_ship(args: list[str], ctx) -> None:
    """/ship — raccourci de /config ship (gestion des vaisseaux)."""
    _ship(args, ctx)


@register("config", "c")
def cmd_config(args: list[str], ctx) -> None:
    """/config [clé [valeur]] — afficher ou modifier la configuration.

    « scan.log autopos » et « scan log autopos » sont équivalents : le premier mot est
    découpé sur les points, puis aiguillé vers la section concernée.
    """
    if not args:
        _show(ctx.cfg, ctx)
        return

    # Équivalence point/espace, y compris les formes mélangées ("scan.log
    # autopos quick") : le premier token est éclaté sur les points (il ne peut
    # être qu'une clé, jamais une valeur), les suivants restent tels quels.
    flat = args[0].split(".") + args[1:]

    if _try_resolve_config(flat, ctx):
        return

    # Le "/config" affiche certaines clés préfixées par leur section de
    # stockage TOML ("overlay.close", "overlay.hotkey"…) même quand la
    # commande réelle n'a jamais eu ce préfixe (juste "close", "hotkey") —
    # accepter le préfixe "overlay" comme optionnel plutôt que de forcer à
    # deviner s'il fait partie de la commande ou non.
    if flat and flat[0].lower() == "overlay" and len(flat) > 1:
        if _try_resolve_config(flat[1:], ctx):
            return

    print_error(f"Sous-commande inconnue : {args[0].lower()}  (/help config)")


def _try_resolve_config(flat: list[str], ctx) -> bool:
    """Tente la clé pointée la plus longue d'abord (jusqu'à 3 segments), puis
    le dispatch espace classique. Retourne True si pris en charge."""
    for k in range(min(4, len(flat)), 1, -1):
        dotted = ".".join(p.lower() for p in flat[:k])
        if dotted in _DOT_KEYS:
            _set_dotkey(dotted, flat[k:], ctx)
            return True

    if not flat:
        return False
    return _dispatch_space(flat[0].lower(), flat[1:], ctx) is not False


def _dispatch_space(sub: str, rest: list[str], ctx) -> bool | None:
    """Dispatch la notation espace classique ("scan logpath …").

    Retourne False si `sub` n'est reconnu par aucune section — permet à
    l'appelant de retenter en notation pointée. Toute autre valeur (y compris
    None, la valeur de retour implicite des handlers existants) signifie
    "pris en charge".
    """
    if sub == "ship":
        return _ship(rest, ctx)
    if sub == "trade":
        return _trade(rest, ctx)
    if sub == "cache":
        return _cache(rest, ctx)
    if sub == "scan":
        return _scan(rest, ctx)
    if sub == "player":
        return _player_config(rest, ctx)
    if sub == "close":
        return _overlay_close(rest, ctx)
    if sub == "clock":
        return _clock(rest, ctx)
    if sub == "mode":
        return _ui_mode(rest, ctx)
    if sub == "edit":
        return _edit_form(rest, ctx)
    if sub in ("magasins", "restaurants", "services"):
        return _display_toggle(sub, rest, ctx)
    if sub == "info":
        return _info_config(rest, ctx)
    if sub == "version":
        return _version_config(rest, ctx)
    if sub == "sctrade":
        return _sctrade_config(rest, ctx)
    if sub in ("hotkey", "overlay.hotkey"):
        return _hotkey(rest, ctx)
    if sub == "cmdhistory":
        return _cmdhistory(rest, ctx)
    if sub == "opacity":
        return _opacity_config(rest, ctx)
    return False


def _opacity_config(args: list[str], ctx) -> None:
    """/config opacity <0.10-0.99> — transparence de l'overlay (identique au slider)."""
    ov = ctx.cfg.setdefault("overlay", {})
    if not args:
        print_info(f"opacity : {ov.get('opacity', 0.95)}  —  usage : /config opacity <0.10-0.99>")
        return
    try:
        v = round(max(0.10, min(0.99, float(args[0].replace(",", ".")))), 2)
    except ValueError:
        print_error("Usage : /config opacity <0.10-0.99>")
        return
    ov["opacity"] = v
    settings.save(ctx.cfg)
    print_ok(f"Opacité : {v}")
    send_fn = getattr(ctx, "_overlay_send_fn", None)
    if send_fn:
        send_fn({"type": "opacity", "value": v})


# ── Affichage ────────────────────────────────────────────────────────────────

def _show(cfg: dict, ctx=None) -> None:
    """Affiche toute la configuration, sur une à trois colonnes selon la largeur de la console."""
    section("Configuration")
    trade     = cfg.get("trade", {})
    cache_cfg = cfg.get("cache", {})
    scan      = cfg.get("scan", {})

    # Détecter la largeur de la console pour adapter l'affichage
    console_width = console.width
    num_columns = 1
    if console_width >= 120:
        num_columns = 3
    elif console_width >= 80:
        num_columns = 2

    # Affichage multi-colonnes via rich.Table (gère les markup nativement)
    def print_columns(items):
        """Affiche les lignes en colonnes ; une chaîne vide dans `items` marque une séparation de groupe."""
        if num_columns == 1:
            for item in items:
                console.print(item)
            return

        from rich.table import Table as _T

        # Regrouper les items de contenu en lignes de num_columns,
        # en insérant des lignes vides là où se trouvaient les séparateurs.
        rows: list[list[str]] = []   # chaque entrée = une ligne de la table
        pending: list[str] = []      # items en cours d'accumulation

        def _flush_pending():
            """Range les lignes en attente par paquets de `num_columns`, complétés par des cases vides."""
            for k in range(0, len(pending), num_columns):
                chunk = pending[k:k + num_columns]
                while len(chunk) < num_columns:
                    chunk.append("")
                rows.append(chunk)
            pending.clear()

        for item in items:
            if item.strip():
                pending.append(item)
            else:
                _flush_pending()
                rows.append([""] * num_columns)  # ligne de séparation

        _flush_pending()

        tbl = _T(box=None, padding=(0, 2), show_header=False,
                 show_edge=False, expand=True)
        for _ in range(num_columns):
            tbl.add_column(ratio=1)
        for row in rows:
            tbl.add_row(*row)
        console.print(tbl)

    # Fonction pour créer des paires clé-valeur bien formatées
    def config_item(key, value, note=""):
        """Ligne « clé: valeur » avec une note atténuée facultative."""
        note_str = f"  [{C.DIM}]{note}[/{C.DIM}]" if note else ""
        return f"[bold]{key}:[/bold] {value}{note_str}"

    # Préparer les items pour chaque section
    config_items = []
    # Valeurs potentiellement longues (chemins…) : cassent l'alignement de la
    # grille multi-colonnes — affichées séparément, une par ligne, à la fin.
    long_items = []

    # ── Vaisseaux & position (source unique : ctx.player) ─────────────────
    p = ctx.player if ctx else None
    if p:
        active = p.active_ship or ""
        config_items.append(config_item("Vaisseau actif", f"[{C.UEX}]{active or '(non défini)'}[/{C.UEX}]"))
        config_items.append(config_item("Position", f"[{C.UEX}]{p.location or '(non définie)'}[/{C.UEX}]"))
        config_items.append(config_item("Destination", f"[{C.UEX}]{p.destination or '(non définie)'}[/{C.UEX}]"))
        
        # Section séparée pour les vaisseaux
        config_items.append("")
        config_items.append("[bold]Vaisseaux:[/bold]")
        for s in p.ships:
            scu_str = str(s.scu) if s.scu else "?"
            marker  = f"  [{C.SUCCESS}]◄ actif[/{C.SUCCESS}]" if s.name == active else ""
            config_items.append(f"  [{C.UEX}]{s.name}[/{C.UEX}]  [{C.DIM}]{scu_str} {C.SCU}[/{C.DIM}]{marker}")
    else:
        # Fallback si pas de contexte
        ships   = cfg.get("ships", {})
        current = ships.get("current", "")
        pos     = cfg.get("position", {})
        config_items.append(config_item("Vaisseau actif", f"[{C.UEX}]{current or '(non défini)'}[/{C.UEX}]"))
        config_items.append(config_item("Position", f"[{C.UEX}]{pos.get('current') or '(non définie)'}[/{C.UEX}]"))
        config_items.append(config_item("Destination", f"[{C.UEX}]{pos.get('destination') or '(non définie)'}[/{C.UEX}]"))

    # Séparateur pour les sections
    config_items.append("")

    # ── Overlay ────────────────────────────────────────────────────────────
    ov = cfg.get("overlay", {})
    close_mode = ov.get("close", "normal")
    close_label = "normal" if close_mode == "normal" else "dblclick"
    config_items.append(config_item("overlay.close", close_label, "✕ ferme / masque"))
    config_items.append(config_item("overlay.hotkey", ov.get('hotkey', 'alt+shift+u')))
    config_items.append(config_item("overlay.opacity", str(ov.get('opacity', 0.95))))
    clock_val = ov.get('clock', True)
    config_items.append(config_item("overlay.clock", "on" if clock_val else "off"))
    config_items.append(config_item("overlay.mode", ov.get("mode", "console"), "console · mixte · souris"))
    config_items.append(config_item("overlay.cmdhistory", str(ov.get('cmdhistory', 5)), "commandes conservées"))

    # Séparateur
    config_items.append("")

    # ── Trade / cache / scan ───────────────────────────────────────────────
    config_items.append(config_item(f"Profit min/{C.SCU}", f"{trade.get('min_profit_per_scu', 0)} {C.AUEC}"))
    config_items.append(config_item("Marge min", f"{trade.get('min_margin_percent', 0)} %"))
    # "on/off" partout dans /config — jamais "oui/non", pour rester cohérent
    # avec la commande réelle (/config trade illegal on|off).
    illegal_disp = (
        f"[{C.SUCCESS}]on[/{C.SUCCESS}]" if trade.get('illegal_commodities')
        else f"[{C.LOSS}]off[/{C.LOSS}]"
    )
    config_items.append(config_item("trade.illegal", illegal_disp))
    config_items.append(config_item("TTL cache", f"{cache_cfg.get('ttl_static', 86400)}s statique / prix adaptatif 4h-72h"))
    config_items.append(config_item("scan.mode", scan.get('mode', 'ocr'), "ocr|log|confirm"))
    long_items.append(config_item("scan.tesseract", scan.get('tesseract_exe') or '(auto)'))
    long_items.append(config_item("scan.logpath", scan.get('sc_log_path') or '(non défini)'))
    long_items.append(config_item("scan.screenshots", scan.get('sc_screenshots_dir') or '(non défini)'))
    config_items.append(config_item("scan.auto_ocr", "on" if scan.get('auto_ocr', True) else "off"))
    config_items.append(config_item("scan.hour", f"{scan.get('hour', 2)}h"))
    config_items.append(config_item("scan.session_gap", f"{scan.get('session_gap', 60)} min"))

    # Séparateur
    config_items.append("")

    # ── Commodités ───────────────────────────────────────────────────────
    comm_cfg = cfg.get("commodities", {})
    shipammun_disp = (
        f"[{C.SUCCESS}]on[/{C.SUCCESS}]" if comm_cfg.get("shipammun", "on") == "on"
        else f"[{C.LOSS}]off[/{C.LOSS}]"
    )
    config_items.append(config_item("commodities.shipammun", shipammun_disp, "Ship Ammun./Decoy/Noise — ravitailleurs"))

    # Séparateur
    config_items.append("")

    # ── Suivi Game.log (zone/juridiction, confirmation d'arrivée) ──────────
    gl = cfg.get("gamelog", {})
    gl_enabled_disp = (
        f"[{C.SUCCESS}]on[/{C.SUCCESS}]" if gl.get("enabled", "off") == "on"
        else f"[{C.LOSS}]off[/{C.LOSS}]"
    )
    config_items.append(config_item("gamelog.enabled", gl_enabled_disp))
    long_items.append(config_item("gamelog.install_path_live", gl.get("install_path_live") or "(non défini)"))
    long_items.append(config_item("gamelog.install_path_ptu", gl.get("install_path_ptu") or "(non défini)"))

    # Séparateur
    config_items.append("")

    # ── Affichage terminal ─────────────────────────────────────────────────
    disp = cfg.get("display", {})
    def _onoff(v, default=True): return f"[{C.SUCCESS}]on[/{C.SUCCESS}]" if (v if v is not None else default) else f"[{C.LOSS}]off[/{C.LOSS}]"
    config_items.append(config_item("magasins", _onoff(disp.get('magasins'))))
    config_items.append(config_item("restaurants", _onoff(disp.get('restaurants'))))
    config_items.append(config_item("services", _onoff(disp.get('services'))))

    # Séparateur
    config_items.append("")

    # ── sc-trade.tools ────────────────────────────────────────────────────────
    sct = cfg.get("sctrade", {})
    sct_state = f"[{C.SUCCESS}]on[/{C.SUCCESS}]" if sct.get('enabled', True) else f"[{C.LOSS}]off[/{C.LOSS}]"
    config_items.append(config_item("sctrade", sct_state))

    # Afficher les items en colonnes
    print_columns(config_items)

    # Valeurs longues (chemins…) à part, une par ligne — casseraient l'aligne-
    # ment si mélangées à la grille multi-colonnes ci-dessus.
    if long_items:
        console.print()
        for item in long_items:
            console.print(item)


# ── Affichage terminal (magasins / restaurants / services) ───────────────────

def _display_toggle(key: str, args: list[str], ctx) -> None:
    """Active/désactive l'affichage d'une section dans la vue terminal."""
    val_str = args[0].lower() if args else ""
    if val_str not in ("on", "off", "1", "0", "true", "false", "oui", "non"):
        disp = ctx.cfg.get("display", {})
        current = disp.get(key, True)
        print_info(f"{key} : {'on' if current else 'off'}  —  usage : /config {key} on|off")
        return
    enabled = val_str in ("on", "1", "true", "oui")
    ctx.cfg.setdefault("display", {})[key] = enabled
    settings.save(ctx.cfg)
    state = f"[{C.SUCCESS}]on[/{C.SUCCESS}]" if enabled else f"[{C.LOSS}]off[/{C.LOSS}]"
    console.print(f"  {key} → {state}  [{C.DIM}](sauvegardé)[/{C.DIM}]")


# ── Config section /info ─────────────────────────────────────────────────────

def _info_config(args: list[str], ctx) -> None:
    """Paramètres de la commande /info.

    /config info note on|off   Afficher les notes dans la vue terminal
    """
    if not args:
        info_cfg = ctx.cfg.get("info", {})
        def _onoff(v): return "on" if (v if v is not None else True) else "off"
        print_info(f"info.note : {_onoff(info_cfg.get('note', True))}  —  /config info note on|off")
        return
    sub2 = args[0].lower()
    if sub2 == "note":
        val_str = args[1].lower() if len(args) > 1 else ""
        if val_str not in ("on", "off", "1", "0", "true", "false", "oui", "non"):
            current = ctx.cfg.get("info", {}).get("note", True)
            print_info(f"info.note : {'on' if current else 'off'}  —  usage : /config info note on|off")
            return
        enabled = val_str in ("on", "1", "true", "oui")
        ctx.cfg.setdefault("info", {})["note"] = enabled
        settings.save(ctx.cfg)
        state = f"[{C.SUCCESS}]on[/{C.SUCCESS}]" if enabled else f"[{C.LOSS}]off[/{C.LOSS}]"
        console.print(f"  info.note -> {state}  [{C.DIM}](sauvegarde)[/{C.DIM}]")
    else:
        print_error(f"Sous-commande inconnue : info {sub2}  —  note")


# ── Version SC ────────────────────────────────────────────────────────────────

def _version_config(args: list[str], ctx) -> None:
    """Gestion des versions Star Citizen.

    /config version                          Afficher les versions connues
    /config version <X.Y>                    Changer la version active (garder scans)
    /config version <X.Y> --reset            Changer + invalider le cache UEX
    /config version ptu <X.Y>               Enregistrer la version PTU
    /config version use live|ptu            Basculer d'environnement
    """
    ver_cfg = ctx.cfg.setdefault("version", {})

    if not args:
        active = ver_cfg.get("active", "live")
        live   = ver_cfg.get("live",   "") or "—"
        ptu    = ver_cfg.get("ptu",    "") or "—"
        section("Versions Star Citizen")
        console.print(f"  live  : [{C.UEX}]{live}[/{C.UEX}]"
                      + (f"  [bold {C.SUCCESS}]← actif[/bold {C.SUCCESS}]" if active == "live" else ""))
        console.print(f"  ptu   : [{C.UEX}]{ptu}[/{C.UEX}]"
                      + (f"  [bold {C.SUCCESS}]← actif[/bold {C.SUCCESS}]" if active == "ptu" else ""))
        return

    # /config version use live|ptu
    if args[0].lower() == "use":
        env = args[1].lower() if len(args) > 1 else ""
        if env not in ("live", "ptu"):
            print_error("Usage : /config version use live|ptu")
            return
        ver_cfg["active"] = env
        settings.save(ctx.cfg)
        ver_str = ver_cfg.get(env, "") or "—"
        print_ok(f"Environnement actif : {env}  ({ver_str})")
        return

    # /config version live|ptu X.Y (vide : "" efface)
    if args[0].lower() in ("live", "ptu"):
        env = args[0].lower()
        if len(args) < 2:
            print_error(f"Usage : /config version {env} <numéro>")
            return
        ver = args[1]
        ver_cfg[env] = ver
        settings.save(ctx.cfg)
        print_ok(f"Version {env.upper()} : {ver or '—'}")
        return

    # /config version X.Y [--reset]
    ver   = args[0]
    reset = "--reset" in args
    active = ver_cfg.get("active", "live")
    ver_cfg[active] = ver
    settings.save(ctx.cfg)

    if reset:
        ctx.cache.invalidate()
        ctx._price_cache.clear()
        print_ok(f"Version {active} : {ver}  ·  cache UEX invalidé — rechargement au prochain accès")
    else:
        print_ok(f"Version {active} : {ver}  ·  anciens scans de version différente ignorés")


# ── sc-trade.tools config ────────────────────────────────────────────────────

def _sctrade_config(args: list[str], ctx) -> None:
    """/config sctrade on|off — active ou coupe les données sc-trade.tools."""
    sct = ctx.cfg.setdefault("sctrade", {})
    if not args:
        state = "on" if sct.get("enabled", True) else "off"
        print_info(f"sctrade: {state}")
        print_info("Usage: /config sctrade on | off")
        return
    sub = args[0].lower()
    if sub in ("on", "off", "1", "0", "true", "false"):
        sct["enabled"] = sub in ("on", "1", "true")
        settings.save(ctx.cfg)
        state = f"[{C.SUCCESS}]on[/{C.SUCCESS}]" if sct["enabled"] else f"[{C.LOSS}]off[/{C.LOSS}]"
        console.print(f"  sctrade → {state}  [{C.DIM}](sauvegardé)[/{C.DIM}]")
    else:
        print_error(f"Sous-commande sctrade inconnue: {sub}  (on | off)")


# ── Historique commandes+résultats ───────────────────────────────────────────

def _cmdhistory(args: list[str], ctx) -> None:
    """/config cmdhistory <n> — nombre de commandes et résultats rejoués au démarrage de l'overlay (1 à 50)."""
    ov = ctx.cfg.setdefault("overlay", {})
    if not args:
        n = ov.get("cmdhistory", 5)
        print_info(f"cmdhistory : {n}  —  nombre de commandes+résultats conservés dans l'overlay")
        print_info("Usage : /config cmdhistory <n>  (1–50)")
        return
    try:
        n = int(args[0])
    except ValueError:
        print_error("Usage : /config cmdhistory <n>  (1–50)")
        return
    if not 1 <= n <= 50:
        print_error("Valeur invalide : doit être entre 1 et 50")
        return
    ov["cmdhistory"] = n
    settings.save(ctx.cfg)
    console.print(f"  cmdhistory → [{C.SUCCESS}]{n}[/{C.SUCCESS}]  [{C.DIM}](sauvegardé — actif au prochain démarrage)[/{C.DIM}]")


# ── Helpers ──────────────────────────────────────────────────────────────────

def _add_ship(name: str, ctx, scu: int = 0):
    """Ajoute un vaisseau à la flotte, règle 3 (D11) ; renvoie le vaisseau ajouté, ou None.

    Vaisseau UEX reconnu : son nom complet est retenu, avec le SCU du cache (`scu` > 0 le
    remplace). Plusieurs vaisseaux ou faute de frappe : liste, et rien n'est ajouté si le
    joueur annule. Nom inconnu de UEX : accepté comme vaisseau perso, SCU à configurer.
    """
    from uexinfo.cli.choose import decide
    from uexinfo.models.player import Ship
    from uexinfo.names import resolve
    r = resolve(ctx, name, kinds={"vehicle"})
    vehicle = decide(ctx, r, name, title="Vaisseau") if r.matches else None
    if r.matches and vehicle is None:
        return None
    canon = vehicle.name_full if vehicle else name
    if any(s.name.lower() == canon.lower() for s in ctx.player.ships):
        print_warn(f"{canon} déjà dans la liste")
        return None
    ship = Ship(name=canon, scu=scu or (vehicle.scu if vehicle else 0))
    ctx.player.ships.append(ship)
    if not ctx.player.active_ship:
        ctx.player.active_ship = canon
    if vehicle:
        info = f"  [{C.DIM}]{ship.scu} {C.SCU} · pad {vehicle.pad_type}[/{C.DIM}]"
    else:
        info = f"  [{C.WARNING}]vaisseau non trouvé dans le cache — SCU à configurer manuellement[/{C.WARNING}]"
    print_ok(f"Vaisseau ajouté : {canon}{info}")
    return ship


def _pick_ship(query: str, ctx, quiet: bool = False):
    """Vaisseau de la flotte du joueur désigné par `query`, règle 3 (D11).

    Nom enregistré, nom UEX court ou complet (« Hull B » = MISC Hull B), début ou partie
    d'un seul nom : accepté ; plusieurs : liste ; faute de frappe : proposition. None si
    introuvable (message, sauf `quiet`) ou annulé.
    """
    from uexinfo.cli.choose import decide
    from uexinfo.names import Entity, NameIndex, norm
    vehicles = {}
    for v in ctx.cache.vehicles or []:
        for k in (v.name_full, v.name):
            if k:
                vehicles.setdefault(norm(k), v)
    ents = []
    for i, s in enumerate(ctx.player.ships):
        v = vehicles.get(norm(s.name))
        keys = [s.name] + ([v.name, v.name_full] if v else [])
        ents.append(Entity("ship", i, s.name, s,
                           keys=tuple(dict.fromkeys(norm(k) for k in keys if k))))
    r = NameIndex(ents).resolve(query)
    if not r.matches:
        if not quiet:
            print_error(f"Vaisseau introuvable dans votre flotte : {query}")
            if ctx.player.ships:
                console.print(f"[{C.DIM}]Vaisseaux : {', '.join(s.name for s in ctx.player.ships)}"
                              f"  ·  /ship add <nom> pour en ajouter[/{C.DIM}]")
        return None
    return decide(ctx, r, query, title="Vaisseau")


def _find_vehicle(name: str, ctx, quiet: bool = False):
    """Vaisseau par nom — résolveur unique (uexinfo/names), règle 3 (D11) ; `quiet` tait
    le message « introuvable » (un nom libre de vaisseau reste accepté)."""
    from uexinfo.cli.commands.info import _find_vehicle as _fv
    return _fv(name, ctx, quiet=quiet)


def _save_player(ctx) -> None:
    """Recopie le joueur dans la configuration et l'enregistre."""
    ctx.cfg["player"] = ctx.player.to_config()
    settings.save(ctx.cfg)


# ── Ship ─────────────────────────────────────────────────────────────────────

def _ship(args: list[str], ctx) -> None:
    """Gestion vaisseaux via ctx.player (source unique de vérité)."""
    if not args or args[0].lower() == "list":
        if not ctx.player.ships:
            print_warn("Aucun vaisseau configuré — /config ship add <nom>")
            return
        from uexinfo.data.cargo_grids import format_cargo_config
        section("Vaisseaux configurés")
        for s in ctx.player.ships:
            scu_str  = str(s.scu) if s.scu else "?"
            marker   = f"  [{C.SUCCESS}]◄ actif[/{C.SUCCESS}]" if s.name == ctx.player.active_ship else ""
            grid     = s.cargo_config or ctx.cargo_grid_manager.get_grid(s.name) or {}
            grid_str = f"  [{C.LABEL}]{format_cargo_config(grid)}[/{C.LABEL}]" if grid else ""
            console.print(f"  [{C.UEX}]{s.name}[/{C.UEX}]  [{C.DIM}]{scu_str} {C.SCU}[/{C.DIM}]{grid_str}{marker}")
        return

    sub  = args[0].lower()
    rest = args[1:]

    if sub == "add":
        raw = " ".join(rest).replace("_", " ")
        if not raw:
            print_error("Usage : /ship add <nom du vaisseau>")
            console.print(f"[{C.DIM}]Exemples :[/{C.DIM}]")
            console.print(f"  [{C.LABEL}]/ship add Cutlass Black[/{C.LABEL}]")
            console.print(f"  [{C.LABEL}]/ship add Drake Cutlass Black[/{C.LABEL}]  [{C.DIM}](nom complet)[/{C.DIM}]")
            console.print(f"  [{C.LABEL}]/ship add \"C2 Hercules\"[/{C.LABEL}]  [{C.DIM}](avec guillemets si espaces)[/{C.DIM}]")
            console.print(f"  [{C.LABEL}]/ship add Cutlass, C2, Carrack[/{C.LABEL}]  [{C.DIM}](plusieurs à la fois)[/{C.DIM}]")

            # Suggérer quelques vaisseaux populaires du cache
            if ctx.cache.vehicles:
                popular = ["Cutlass", "Freelancer", "Constellation", "Carrack", "C2", "Caterpillar"]
                suggestions = []
                for keyword in popular:
                    matches = [v for v in ctx.cache.vehicles if keyword.lower() in v.name_full.lower()]
                    if matches:
                        suggestions.extend(matches[:2])  # Max 2 par type

                if suggestions[:5]:  # Limiter à 5 suggestions
                    console.print(f"\n[{C.DIM}]Vaisseaux populaires disponibles :[/{C.DIM}]")
                    for v in suggestions[:5]:
                        console.print(
                            f"  [{C.UEX}]{v.name_full}[/{C.UEX}]  "
                            f"[{C.DIM}]{v.scu} {C.SCU} · {v.pad_type}[/{C.DIM}]"
                        )
                    console.print(f"[{C.DIM}]Utilisez /explore ship pour voir tous les vaisseaux[/{C.DIM}]")
            return
        names = [n.strip() for n in raw.split(",") if n.strip()] if "," in raw else [raw]
        if any([_add_ship(name, ctx) for name in names]):
            _save_player(ctx)

    elif sub == "remove":
        raw  = " ".join(rest).replace("_", " ").strip()
        if not raw:
            if not ctx.player.ships:
                print_warn("Aucun vaisseau configuré")
                return
            from uexinfo.cli.selector import SelectItem, pick
            items = [SelectItem(label=s.name, value=s.name) for s in ctx.player.ships]
            chosen = pick(ctx, items, title="Retirer un vaisseau", mode="single", confirm_label="Retirer")
            if chosen:
                raw = chosen[0].value
            else:
                print_error("Usage : /ship remove <nom du vaisseau>")
                console.print(f"[{C.DIM}]Vaisseaux actuels :[/{C.DIM}]")
                for s in ctx.player.ships:
                    console.print(f"  [{C.UEX}]{s.name}[/{C.UEX}]")
                return
        match = _pick_ship(raw, ctx)        # règle 3 (D11) : « Hull B » = MISC Hull B
        if match is None:
            return
        match_name = match.name
        ctx.player.ships = [s for s in ctx.player.ships if s.name != match_name]
        if ctx.player.active_ship.lower() == match_name.lower():
            ctx.player.active_ship = ctx.player.ships[0].name if ctx.player.ships else ""
        _save_player(ctx)
        print_ok(f"Vaisseau retiré : {match_name}")

    elif sub in ("set", "select"):
        name  = " ".join(rest)
        if not name:
            if not ctx.player.ships:
                print_warn("Aucun vaisseau configuré — /ship add <nom>")
                return
            from uexinfo.cli.selector import SelectItem, pick
            items = [
                SelectItem(
                    label=s.name,
                    meta="◄ actif" if s.name == ctx.player.active_ship else "",
                    value=s.name,
                    selected=(s.name == ctx.player.active_ship),
                )
                for s in ctx.player.ships
            ]
            chosen = pick(ctx, items, title="Choisir le vaisseau actif", mode="single", confirm_label="Définir actif")
            if chosen:
                name = chosen[0].value
            else:
                console.print(f"[{C.DIM}]Vaisseaux disponibles :[/{C.DIM}]")
                for s in ctx.player.ships:
                    marker = f"  [{C.SUCCESS}]◄ actif[/{C.SUCCESS}]" if s.name == ctx.player.active_ship else ""
                    console.print(f"  [{C.UEX}]{s.name}[/{C.UEX}]{marker}")
                return
        match = _pick_ship(name.replace("_", " "), ctx)
        if match is None:
            return
        ctx.player.active_ship = match.name
        _save_player(ctx)
        print_ok(f"Vaisseau actif : {match.name}")

    elif sub == "cargo":
        from uexinfo.data.cargo_grids import (
            parse_cargo_spec,
            format_cargo_config,
            calculate_total_scu,
            VALID_SIZES,
        )

        if not rest:
            if ctx.player.ships:
                from uexinfo.cli.selector import SelectItem, pick
                items = [SelectItem(label=s.name, value=s.name) for s in ctx.player.ships]
                chosen = pick(ctx, items, title="Vaisseau — configuration cargo", mode="single", confirm_label="Voir config")
                if chosen:
                    rest = [chosen[0].value]
                else:
                    print_error("Usage : /ship cargo <nom> [--all|-a] [--clear|-c] [capacité] [<nombre>x<taille>] ...")
                    console.print(f"  [{C.LABEL}]/ship cargo C2_Hercules[/{C.LABEL}]  [{C.DIM}](affiche config)[/{C.DIM}]")
                    console.print(f"  [{C.LABEL}]/ship cargo C2_Hercules 10x32 4x16[/{C.LABEL}]  [{C.DIM}](10 de 32 SCU, 4 de 16 ; modifie)[/{C.DIM}]")
                    return
            else:
                print_warn("Aucun vaisseau configuré — /ship add <nom>")
                return

        # Extraire le nom du vaisseau et les flags
        ship_name_parts = []
        remaining_args = []
        modify_model = False
        clear_override = False

        for i, arg in enumerate(rest):
            if arg in ("--all", "-a"):
                modify_model = True
                remaining_args = rest[i+1:]
                break
            elif arg in ("--clear", "-c", "--clear"):
                clear_override = True
                remaining_args = rest[i+1:]
                break
            elif parse_cargo_spec(arg) or arg.isdigit():   # « Freelancer MAX » reste un nom
                remaining_args = rest[i:]
                break
            ship_name_parts.append(arg)

        if not ship_name_parts:
            print_error("Spécifiez le nom du vaisseau")
            return

        name = " ".join(ship_name_parts).replace("_", " ")

        # ── Option --clear : effacer l'override du modèle ──────────────────
        if clear_override:
            if ctx.cargo_grid_manager.clear_grid(name):
                print_ok(f"Override du modèle effacé pour {name}")
                console.print(f"[{C.DIM}]Le modèle utilise maintenant les données de base du programme[/{C.DIM}]")
            else:
                print_error(f"Aucun override trouvé pour {name}")
            return

        # ── Mode --all : afficher ou modifier le MODÈLE ─────────────────────
        if modify_model:
            # Si pas d'args : afficher le modèle
            if not remaining_args:
                grid = ctx.cargo_grid_manager.get_grid(name)
                if grid is None:
                    print_error(f"Modèle introuvable : {name}")
                    console.print(f"[{C.DIM}]Ce vaisseau n'existe pas dans la base de données[/{C.DIM}]")
                    return

                console.print(f"[bold]Modèle : {name}[/bold]")
                total_scu = calculate_total_scu(grid)
                console.print(f"  Capacité totale : [{C.UEX}]{total_scu} {C.SCU}[/{C.UEX}]")
                if grid:
                    console.print(f"  Configuration : [{C.LABEL}]{format_cargo_config(grid)}[/{C.LABEL}]")
                else:
                    console.print(f"  Configuration : [{C.DIM}](aucune)[/{C.DIM}]")

                if ctx.cargo_grid_manager.has_override(name):
                    console.print(f"  [{C.WARNING}]⚠ Modifié par l'utilisateur (override actif)[/{C.WARNING}]")
                else:
                    console.print(f"  [{C.DIM}]Données de base du programme[/{C.DIM}]")
                return

            # Sinon : modifier le modèle
            cargo_specs: dict[int, int] = {}
            explicit_scu = None

            for arg in remaining_args:
                if arg.isdigit():
                    explicit_scu = int(arg)
                    continue

                parsed = parse_cargo_spec(arg)
                if parsed:
                    size, qty = parsed
                    cargo_specs[size] = qty
                else:
                    print_error(f"Argument invalide : {arg}")
                    console.print(f"[{C.DIM}]Format : <nombre>x<taille> (ex: 4x32 = 4 conteneurs de 32 SCU)[/{C.DIM}]")
                    return

            if not cargo_specs:
                print_error("Spécifiez au moins une configuration cargo")
                console.print(f"[{C.DIM}]Exemple : 10x32 4x16[/{C.DIM}]")
                return

            # Sauvegarder le modèle
            ctx.cargo_grid_manager.set_grid(name, cargo_specs)
            total_scu = calculate_total_scu(cargo_specs)
            console.print(f"[bold]Modèle modifié : {name}[/bold]")
            console.print(f"  Capacité : [{C.UEX}]{total_scu} {C.SCU}[/{C.UEX}]")
            console.print(f"  Configuration : [{C.LABEL}]{format_cargo_config(cargo_specs)}[/{C.LABEL}]")
            print_ok("Modèle sauvegardé dans le fichier d'extension")
            return

        # ── Mode normal : afficher ou modifier le VAISSEAU du joueur ────────
        match = _pick_ship(name, ctx)
        if match is None:
            return

        # Si pas d'args : afficher la config du vaisseau
        if not remaining_args:
            console.print(f"[bold]{match.name}[/bold]  [{C.DIM}](votre vaisseau)[/{C.DIM}]")
            console.print(f"  Capacité totale : [{C.UEX}]{match.scu or '?'} {C.SCU}[/{C.UEX}]")
            if match.cargo_config:
                console.print(f"  Configuration : [{C.LABEL}]{format_cargo_config(match.cargo_config)}[/{C.LABEL}]")
            else:
                console.print(f"  Configuration : [{C.DIM}](aucune - utilisez le modèle par défaut)[/{C.DIM}]")
                # Afficher le modèle si disponible
                grid = ctx.cargo_grid_manager.get_grid(match.name)
                if grid:
                    total = calculate_total_scu(grid)
                    console.print(f"  [{C.DIM}]Modèle disponible : {format_cargo_config(grid)} = {total} {C.SCU}[/{C.DIM}]")
            return

        # Sinon : modifier le vaisseau ; une quantité 0 retire la taille (« 0x32 » seul
        # efface la grille)
        cargo_specs: dict[int, int] = {}
        grid_given = False
        explicit_scu = None

        for arg in remaining_args:
            if arg.isdigit():
                explicit_scu = int(arg)
                continue

            parsed = parse_cargo_spec(arg)
            if parsed:
                size, qty = parsed
                grid_given = True
                if qty:
                    cargo_specs[size] = qty
            else:
                print_error(f"Argument invalide : {arg}")
                console.print(f"[{C.DIM}]Format : <nombre>x<taille> (ex: 4x32 = 4 conteneurs de 32 SCU)[/{C.DIM}]")
                return

        if not grid_given and explicit_scu is None:
            print_error("Spécifiez au moins une configuration cargo ou une capacité")
            console.print(f"[{C.DIM}]Exemples : 10x32 4x16  OU  696[/{C.DIM}]")
            return

        # Mettre à jour le vaisseau
        if grid_given:
            match.cargo_config = cargo_specs
            calculated_scu = calculate_total_scu(cargo_specs)
            match.scu = explicit_scu if explicit_scu is not None else calculated_scu
        elif explicit_scu is not None:
            match.scu = explicit_scu

        _save_player(ctx)

        # Affichage de confirmation
        console.print(f"[bold]{match.name}[/bold]  [{C.DIM}](votre vaisseau)[/{C.DIM}]")
        console.print(f"  Capacité : [{C.UEX}]{match.scu} {C.SCU}[/{C.UEX}]")
        if match.cargo_config:
            config_str = format_cargo_config(match.cargo_config)
            calculated = calculate_total_scu(match.cargo_config)
            console.print(f"  Configuration : [{C.LABEL}]{config_str}[/{C.LABEL}]  [{C.DIM}]({calculated} {C.SCU})[/{C.DIM}]")
        print_ok("Configuration cargo mise à jour")

    else:
        print_error(f"Sous-commande inconnue : {sub}")
        console.print(f"[{C.DIM}]Commandes disponibles :[/{C.DIM}]")
        console.print(f"  [{C.LABEL}]/ship list[/{C.LABEL}]              [{C.DIM}]Liste vos vaisseaux[/{C.DIM}]")
        console.print(f"  [{C.LABEL}]/ship add <nom>[/{C.LABEL}]         [{C.DIM}]Ajoute un vaisseau[/{C.DIM}]")
        console.print(f"  [{C.LABEL}]/ship set <nom>[/{C.LABEL}]         [{C.DIM}]Définit le vaisseau actif[/{C.DIM}]")
        console.print(f"  [{C.LABEL}]/ship cargo <nom> [specs][/{C.LABEL}] [{C.DIM}]Configure les grilles cargo[/{C.DIM}]")
        console.print(f"  [{C.LABEL}]/ship remove <nom>[/{C.LABEL}]      [{C.DIM}]Retire un vaisseau[/{C.DIM}]")


# ── Trade ────────────────────────────────────────────────────────────────────

def _trade(args: list[str], ctx) -> None:
    """/config trade profit|margin|illegal <valeur> — seuils de trading."""
    if len(args) < 2:
        print_error("Usage: /config trade profit|margin|illegal <valeur>")
        return
    key, val = args[0].lower(), args[1]
    trade = ctx.cfg.setdefault("trade", {})

    if key == "profit":
        try:
            trade["min_profit_per_scu"] = int(val)
            settings.save(ctx.cfg)
            print_ok(f"Profit min/{C.SCU} : {val} {C.AUEC}")
        except ValueError:
            print_error("Valeur entière attendue")

    elif key == "margin":
        try:
            trade["min_margin_percent"] = float(val)
            settings.save(ctx.cfg)
            print_ok(f"Marge min : {val} %")
        except ValueError:
            print_error("Valeur numérique attendue")

    elif key == "illegal":
        enabled = val.lower() in ("on", "oui", "true", "1", "yes")
        trade["illegal_commodities"] = enabled
        settings.save(ctx.cfg)
        print_ok(f"Commodités illégales : {'activées' if enabled else 'désactivées'}")

    else:
        print_error(f"Option inconnue : {key}  (profit|margin|illegal)")


# ── Cache ────────────────────────────────────────────────────────────────────

def _clear_api(ctx) -> str:
    """Vide le cache des prix puis retélécharge les données statiques UEX (comme /refresh static) :
    en cas d'échec réseau, les fichiers existants restent en place."""
    from uexinfo.cli.commands.refresh import _refresh_static
    ctx._price_cache.clear()
    _refresh_static(ctx)
    return "cache API vidé et données UEX rechargées"


def _clear_missions(ctx) -> str:
    """Efface le catalogue de missions ; renvoie le message de résultat."""
    return f"{ctx.mission_manager.clear()} mission(s) effacée(s)"


def _clear_voyages(ctx) -> str:
    """Efface tous les voyages ; renvoie le message de résultat."""
    return f"{ctx.voyage_manager.clear()} voyage(s) effacé(s)"


def _clear_scans(ctx) -> str:
    """Efface les prix scannés et l'historique des scans de la session ; renvoie le message de résultat."""
    from uexinfo.cache.scan_prices import ScanPriceStore
    n = ScanPriceStore().clear()
    ctx.last_scan = None
    ctx.scan_history.clear()
    return f"prix scannés effacés ({n} terminal(aux))"


def _clear_notes(ctx) -> str:
    """Efface toutes les notes ; renvoie le message de résultat."""
    from uexinfo.cache.notes_manager import NoteStore
    return f"{NoteStore().clear()} note(s) effacée(s)"


def _clear_history(ctx) -> str:
    """Efface l'historique des commandes ; renvoie le message de résultat."""
    from uexinfo.cli import history
    return f"{history.clear()} commande(s) effacée(s) de l'historique"


def _clear_place_choices(ctx) -> str:
    """Oublie les lieux choisis pour des textes de missions ; renvoie le message de résultat."""
    from uexinfo.cache import place_aliases
    return f"{place_aliases.clear()} choix de lieu oublié(s) — ils seront redemandés"


# type → (description, fonction). Une seule donnée à la fois : plus d'effacement global
# du dossier utilisateur (l'ancien `rmtree` emportait missions, voyages, scans et notes).
_CLEAR_TYPES = {
    "api":        ("Cache de l'API UEX (prix et données statiques), rechargé aussitôt", _clear_api),
    "missions":   ("Catalogue de missions", _clear_missions),
    "voyages":    ("Voyages", _clear_voyages),
    "scans":      ("Prix et stocks relevés par tes scans", _clear_scans),
    "notes":      ("Notes par lieu", _clear_notes),
    "historique": ("Historique des commandes", _clear_history),
    "lieux":      ("Lieux choisis pour des textes de missions (redemandés ensuite)", _clear_place_choices),
}
_CLEAR_ALIASES = {"history": "historique", "uex": "api", "cache": "api"}


def _cache_clear(args: list[str], ctx) -> None:
    """/config cache clear <type> — efface un seul type de données ; sans type, liste les choix."""
    kind = _CLEAR_ALIASES.get(args[0].lower(), args[0].lower()) if args else ""
    if kind not in _CLEAR_TYPES:
        if kind:
            print_error(f"Type inconnu : {args[0]}")
        console.print("[bold]Usage :[/bold] /config cache clear <type>   (un seul type à la fois)")
        for name, (desc, _fn) in _CLEAR_TYPES.items():
            console.print(f"  [bold {C.LABEL}]{name:<11}[/bold {C.LABEL}] {desc}")
        return
    try:
        print_ok(_CLEAR_TYPES[kind][1](ctx))
    except Exception as e:
        print_error(f"Effacement « {kind} » impossible : {e}")


def _cache(args: list[str], ctx) -> None:
    """/config cache ttl <secondes> | clear <type> — durée de validité du cache, ou effacement d'un type de données."""
    if not args:
        print_error("Usage: /config cache ttl <secondes>  |  /config cache clear <type>")
        return

    sub = args[0].lower()

    if sub == "clear":
        _cache_clear(args[1:], ctx)

    elif sub == "ttl":
        if len(args) < 2:
            print_error("Usage: /config cache ttl <secondes>")
            return
        try:
            ttl = int(args[1])
            ctx.cfg.setdefault("cache", {})["ttl_static"] = ttl
            ctx.cache.ttl_static = ttl
            settings.save(ctx.cfg)
            print_ok(f"TTL statique : {ttl}s ({ttl // 3600}h{(ttl % 3600) // 60:02d}min)")
        except ValueError:
            print_error("Valeur entière attendue (secondes)")

    else:
        print_error(f"Sous-commande inconnue : {sub}  (ttl|clear)")


# ── Scan ─────────────────────────────────────────────────────────────────────

def _scan(args: list[str], ctx) -> None:
    """/config scan <clé> <valeur> — réglages du scan (mode, dossier des captures, position automatique…)."""
    if not args:
        _show(ctx.cfg, ctx)
        return
    key = args[0].lower()

    if key == "mode":
        if len(args) < 2 or args[1].lower() not in ("ocr", "log", "confirm"):
            print_error("Usage: /config scan mode ocr|log|confirm")
            return
        ctx.cfg["scan"]["mode"] = args[1].lower()
        settings.save(ctx.cfg)
        print_ok(f"Mode de scan : {args[1].lower()}")

    elif key == "tesseract":
        if len(args) < 2:
            print_error("Usage: /config scan tesseract <path>")
            return
        path = " ".join(args[1:]).strip("\"'")
        ctx.cfg["scan"]["tesseract_exe"] = path
        settings.save(ctx.cfg)
        print_ok(f"tesseract_exe = {path}")

    elif key == "logpath":
        if len(args) < 2:
            print_error("Usage: /config scan logpath <path>")
            return
        path = " ".join(args[1:]).strip("\"'")
        ctx.cfg["scan"]["sc_log_path"] = path
        settings.save(ctx.cfg)
        print_ok(f"sc_log_path = {path}")

    elif key == "screenshots":
        if len(args) < 2:
            print_error("Usage: /config scan screenshots <path>")
            return
        path = " ".join(args[1:]).strip("\"'")
        ctx.cfg["scan"]["sc_screenshots_dir"] = path
        settings.save(ctx.cfg)
        print_ok(f"sc_screenshots_dir = {path}")

    elif key == "auto_ocr":
        if len(args) < 2:
            print_error("Usage: /config scan auto_ocr on|off")
            return
        enabled = args[1].lower() in ("on", "true", "oui", "1", "yes")
        ctx.cfg.setdefault("scan", {})["auto_ocr"] = enabled
        settings.save(ctx.cfg)
        print_ok(f"OCR automatique : {'activé' if enabled else 'désactivé'}")

    elif key == "hour":
        if len(args) < 2:
            print_error("Usage: /config scan hour <n>  — fenêtre de recherche en heures")
            return
        try:
            h = max(1, int(args[1]))
            ctx.cfg.setdefault("scan", {})["hour"] = h
            settings.save(ctx.cfg)
            print_ok(f"Fenêtre de recherche missions : {h}h")
        except ValueError:
            print_error("Valeur entière attendue (heures)")

    elif key == "session_gap":
        if len(args) < 2:
            print_error("Usage: /config scan session_gap <minutes>  — gap entre sessions")
            return
        try:
            gap = max(5, int(args[1]))
            ctx.cfg.setdefault("scan", {})["session_gap"] = gap
            settings.save(ctx.cfg)
            print_ok(f"Gap de session : {gap} min")
        except ValueError:
            print_error("Valeur entière attendue (minutes)")

    else:
        # Peut être une clé qui n'existe qu'en notation pointée (scan.autopos,
        # scan.log.autopos) — laisser cmd_config retenter avant d'échouer.
        return False


# ── Overlay close ────────────────────────────────────────────────────────────

def _overlay_close(args: list[str], ctx) -> None:
    """/config close normal|dblclick — effet de la croix : fermer, ou masquer (double-clic pour fermer)."""
    if not args or args[0].lower() not in ("normal", "dblclick"):
        print_error("Usage : /config close normal|dblclick")
        console.print(f"  [{C.DIM}]normal   — ✕ ferme immédiatement la fenêtre[/{C.DIM}]")
        console.print(f"  [{C.DIM}]dblclick — ✕ masque la fenêtre ; double-clic sur ✕ = fermer[/{C.DIM}]")
        return
    mode = args[0].lower()
    ctx.cfg.setdefault("overlay", {})["close"] = mode
    settings.save(ctx.cfg)
    if mode == "normal":
        print_ok("Fermeture : mode normal (✕ ferme)")
    else:
        print_ok("Fermeture : mode dblclick (✕ masque · double-clic ferme)")
    console.print(f"[{C.DIM}]Effectif au prochain lancement de l'overlay.[/{C.DIM}]")


def _clock(args: list[str], ctx) -> None:
    """/config clock on|off — horloge en fond de l'overlay."""
    if not args or args[0].lower() not in ("on", "off"):
        current = ctx.cfg.get("overlay", {}).get("clock", True)
        print_error("Usage : /config clock on|off")
        console.print(f"  [{C.DIM}]Valeur actuelle : {'on' if current else 'off'}[/{C.DIM}]")
        return
    enabled = args[0].lower() == "on"
    ctx.cfg.setdefault("overlay", {})["clock"] = enabled
    settings.save(ctx.cfg)
    if enabled:
        print_ok("Horloge de fond : activée")
    else:
        print_ok("Horloge de fond : désactivée")
    send_fn = getattr(ctx, "_overlay_send_fn", None)
    if send_fn:
        send_fn({"type": "set_clock", "value": enabled})


def _ui_mode(args: list[str], ctx) -> None:
    """/config mode console|mixte|souris — ligne de commande, boutons, ou les deux."""
    from uexinfo.overlay.menus import MODES
    mode = args[0].lower() if args else ""
    if mode not in MODES:
        current = ctx.cfg.get("overlay", {}).get("mode", "console")
        print_error("Usage : /config mode console|mixte|souris")
        console.print(f"  [{C.DIM}]Valeur actuelle : {current}[/{C.DIM}]")
        return
    ctx.cfg.setdefault("overlay", {})["mode"] = mode
    settings.save(ctx.cfg)
    print_ok(f"Mode de l'overlay : {mode}")
    send_fn = getattr(ctx, "_overlay_send_fn", None)
    if send_fn:
        send_fn({"type": "set_mode", "value": mode})


def _edit_form(args: list[str], ctx) -> None:
    """/config edit [onglet] — ouvre les réglages en formulaire dans l'overlay (comme ⚙)."""
    from uexinfo.overlay.settings_form import TABS
    tab = args[0].lower() if args else ""
    ids = [t["id"] for t in TABS]
    if tab and tab not in ids:
        print_error(f"Onglet inconnu : {tab}  ({' | '.join(ids)})")
        return
    send_fn = getattr(ctx, "_overlay_send_fn", None)
    if not send_fn:
        print_warn("Le formulaire des réglages s'ouvre dans l'overlay — /config affiche la liste")
        return
    send_fn({"type": "settings_open", "tab": tab})


# ── Clés pointées génériques  (ex: voyage.calc.nbsaut) ───────────────────────

# Clés acceptées avec leur type attendu et description
_DOT_KEYS: dict[str, tuple[type, str]] = {
    "scan.autopos":        (str,   "Mise à jour auto-position depuis tout scan OCR/log (on|off)"),
    "scan.log.autopos":    (str,   "Mise à jour auto-position depuis log Datarunner (on|off|quick)"),
    "commodities.shipammun": (str, "Afficher Ship Ammunition/Decoy/Noise Countermeasures — niche ravitailleurs (on|off)"),
    "gamelog.enabled":            (str, "Lire Game.log en direct pour la zone/juridiction (on|off)"),
    "gamelog.install_path_live":  (str, r"Dossier d'install LIVE (ex: C:\...\StarCitizen\LIVE)"),
    "gamelog.install_path_ptu":   (str, r"Dossier d'install PTU (optionnel)"),
    "gamelog.position":           (str, "À une arrivée : auto (position suivie) | propose (bandeau) | off"),
    "gamelog.telemetry":          (str, "Télémétrie du jeu, lecture seule (on|off)"),
    "contracts.auto_capture":     (str, "Mode scan des offres dès le lancement (on|off)"),
    "contracts.beep":             (str, "Bip quand une offre est lue (on|off)"),
    "contracts.read_on_click":    (str, "Lire l'offre après chaque clic (on|off)"),
    "contracts.hotkey":           (str, 'Touche du mode scan des offres (ex: f9, alt+shift+m ; "" = aucune)'),
    "contracts.lot_destinations": (int, "Meilleur lot : lieux de livraison distincts au plus (0 = sans limite)"),
    "contracts.lot_one_per_destination": (str, "Meilleur lot : un contrat par destination, bug 5.0 de l'ascenseur de fret (on|off)"),
    "contracts.stop_minutes":     (float, "Chemin des contrats pris : minutes comptées par arrêt"),
    "contracts.keep_images":      (int, "Images de l'écran Contrats gardées pour le dépannage (0 = aucune)"),
    "log.days":                   (int, "Jours de journal du programme gardés"),
    "voyage.calc.nbsaut":  (int,   "Nb max de missions par proposition"),
    "voyage.calc.prop":    (int,   "Nb de propositions (1=critère seul, ≥2=dist+benef+roi)"),
    "voyage.calc.options": (str,   'Options par défaut (ex: "--boucle --station")'),
    "voyage.calc.gap_max": (float, "Transit ⚠ au-delà de N Gm (défaut 3.0)"),
    "voyage.calc.favoris": (list,  "Lieux à privilégier — valeurs séparées par des espaces"),
    "voyage.calc.exclure": (list,  "Lieux à exclure — valeurs séparées par des espaces"),
}


def _set_dotkey(key: str, args: list[str], ctx) -> None:
    """Lecture/écriture d'une clé de config en notation pointée."""
    if key not in _DOT_KEYS:
        print_error(f"Clé inconnue : {key}")
        console.print(f"  [{C.DIM}]Clés disponibles : {', '.join(_DOT_KEYS)}[/{C.DIM}]")
        return

    expected_type, desc = _DOT_KEYS[key]
    parts = key.split(".")

    # Lecture de la valeur actuelle (navigation dans le dict imbriqué)
    node = ctx.cfg
    for p in parts[:-1]:
        node = node.setdefault(p, {})
    current = node.get(parts[-1])

    if not args:
        # Affichage seul
        console.print(f"  [bold]{key} :[/bold]  [{C.UEX}]{current!r}[/{C.UEX}]")
        console.print(f"  [{C.DIM}]{desc}[/{C.DIM}]")
        return

    # Écriture
    raw = " ".join(args)
    try:
        if expected_type is list:
            # Chaque argument = un élément de la liste
            value = [a.replace("_", " ") for a in args if a.strip()]   # "" vide la liste
        elif expected_type is int:
            value = int(raw)
        elif expected_type is float:
            value = float(raw.replace(",", "."))
        else:
            value = raw
    except ValueError:
        print_error(f"Valeur invalide pour {key} (attendu {expected_type.__name__}) : {raw!r}")
        return

    node[parts[-1]] = value
    settings.save(ctx.cfg)
    print_ok(f"{key} = {value!r}")


# ── Overlay hotkey ───────────────────────────────────────────────────────────

# Modificateurs reconnus (format config → format pynput)
_HK_MODIFIERS = {"alt", "alt_l", "alt_r", "shift", "shift_l", "shift_r",
                 "ctrl", "ctrl_l", "ctrl_r", "control", "win", "super", "cmd"}

# Touches spéciales courantes
_HK_SPECIAL = {
    "f1","f2","f3","f4","f5","f6","f7","f8","f9","f10","f11","f12",
    "esc","escape","tab","enter","return","space","backspace","delete",
    "home","end","pageup","pagedown","insert","pause","printscreen",
    "up","down","left","right","numlock","capslock","scrolllock",
}


def _validate_hotkey(raw: str) -> tuple[bool, str, str]:
    """Valide et parse une hotkey.

    Retourne (ok, pynput_str, message_erreur).
    pynput_str est vide si validation impossible.
    """
    from uexinfo.overlay import _parse_hotkey

    if not raw.strip():
        return False, "", "Combinaison vide"

    normalized = raw.lower().strip()
    parts = [p.strip() for p in normalized.split("+") if p.strip()]
    if not parts:
        return False, "", "Aucune touche détectée"

    mods    = [p for p in parts if p in _HK_MODIFIERS]
    regkeys = [p for p in parts if p not in _HK_MODIFIERS]

    warnings: list[str] = []

    if not mods:
        warnings.append("⚠ Aucun modificateur (alt/ctrl/shift) — risque de conflit clavier")
    if not regkeys:
        return False, "", "Aucune touche principale (ex: u, f3, esc…)"
    if len(regkeys) > 1:
        warnings.append(f"⚠ Plusieurs touches principales : {regkeys} — seule la première sera utilisée")

    # Conversion au format pynput
    pynput_str = _parse_hotkey(normalized)

    # Test pynput si disponible
    try:
        from pynput.keyboard import HotKey
        HotKey.parse(pynput_str)          # lève ValueError si invalide
    except ImportError:
        warnings.append("(pynput non disponible — test non effectué)")
    except Exception as e:
        return False, pynput_str, f"Format invalide pour pynput : {e}"

    msg = "\n".join(warnings) if warnings else ""
    return True, pynput_str, msg


def _hotkey(args: list[str], ctx) -> None:
    """/config hotkey <touches> — raccourci global qui affiche ou masque l'overlay ; sans argument, montre le réglage et le format."""
    current = ctx.cfg.get("overlay", {}).get("hotkey", "alt+shift+u")

    if not args:
        from uexinfo.overlay import _parse_hotkey
        console.print(f"  [bold]overlay.hotkey :[/bold]  [{C.UEX}]{current}[/{C.UEX}]"
                      f"  [{C.DIM}]→ pynput : {_parse_hotkey(current)}[/{C.DIM}]")
        console.print(
            f"\n  [{C.LABEL}]Format :[/{C.LABEL}]\n"
            f"    [{C.DIM}]Séparateur : [bold]+[/bold]   Modificateurs : [bold]alt  ctrl  shift[/bold][/{C.DIM}]\n"
            f"    [{C.DIM}]Lettres   : [bold]a-z[/bold]  (minuscule)[/{C.DIM}]\n"
            f"    [{C.DIM}]Fonctions : [bold]f1-f12[/bold] (pas de chevrons, ex: [bold]alt+f3[/bold])[/{C.DIM}]\n"
            f"    [{C.DIM}]Spéciales : [bold]esc  tab  space  home  end  pageup  pagedown[/bold][/{C.DIM}]\n"
            f"\n  [{C.LABEL}]Exemples valides :[/{C.LABEL}]\n"
            f"    [{C.DIM}]alt+shift+u      ctrl+shift+x      alt+f3      ctrl+f9[/{C.DIM}]\n"
            f"\n  [{C.LABEL}]Exemples invalides :[/{C.LABEL}]\n"
            f"    [{C.DIM}]<F3>     (ne pas mettre de chevrons — tapez : [bold]f3[/bold])[/{C.DIM}]\n"
            f"    [{C.DIM}]F3       (sera interprété [bold]f3[/bold] — mais sans modificateur : risque de conflit)[/{C.DIM}]\n"
            f"    [{C.DIM}]Alt+F3   (majuscules acceptées mais converties en minuscule)[/{C.DIM}]\n"
            f"\n  [{C.DIM}]Usage : /config hotkey <combinaison>[/{C.DIM}]"
        )
        return

    new_hk = args[0].strip()
    # Nettoyer les chevrons si l'utilisateur les a tapés (ex: <F3> → f3)
    import re as _re
    new_hk = _re.sub(r"<([^>]+)>", r"\1", new_hk).lower()

    if not new_hk:
        print_error("Combinaison vide")
        return

    ok, pynput_str, msg = _validate_hotkey(new_hk)

    if not ok:
        print_error(f"Hotkey invalide : {msg}")
        console.print(
            f"  [{C.DIM}]Exemples : alt+shift+u  ·  ctrl+f3  ·  alt+f9[/{C.DIM}]\n"
            f"  [{C.DIM}]/config hotkey  pour voir les formats acceptés[/{C.DIM}]"
        )
        return

    # Avertissements non bloquants
    if msg:
        for line in msg.splitlines():
            console.print(f"  [{C.WARNING}]{line}[/{C.WARNING}]")

    ctx.cfg.setdefault("overlay", {})["hotkey"] = new_hk
    settings.save(ctx.cfg)
    print_ok(f"Hotkey enregistrée : [{C.UEX}]{new_hk}[/{C.UEX}]")
    if pynput_str:
        console.print(f"  [{C.DIM}]Format pynput : [bold]{pynput_str}[/bold][/{C.DIM}]")
    console.print(f"  [{C.DIM}]Effectif au prochain lancement de l'overlay.[/{C.DIM}]")
    console.print(f"  [{C.DIM}]Ou : uexinfo --hotkey {new_hk}  pour forcer au lancement.[/{C.DIM}]")


# ── Player config ─────────────────────────────────────────────────────────────

def _player_config(args: list[str], ctx) -> None:
    """Affiche la config joueur — modification via /player."""
    player = ctx.cfg.get("player", {})
    section("Configuration joueur")
    console.print(f"  [bold]username :[/bold]    {player.get('username') or '—'}")
    console.print(f"  [bold]active_ship :[/bold] {player.get('active_ship') or '—'}")
    console.print(f"  [bold]location :[/bold]    {player.get('location') or '—'}")
    console.print(f"  [bold]destination :[/bold] {player.get('destination') or '—'}")
    ships = player.get("ships", [])
    if ships:
        ship_list = ", ".join(
            f"{s['name']} ({s['scu']} {C.SCU})" if s.get("scu") else s["name"]
            for s in ships
        )
        console.print(f"  [bold]ships :[/bold]       {ship_list}")
    console.print(f"  [{C.DIM}]Modifier via /player ship add|set|scu|remove[/{C.DIM}]")
