"""Commande /mission — catalogue de missions."""
from __future__ import annotations

import re
from pathlib import Path

from rich.table import Table

from uexinfo.cli.commands import register
from uexinfo.display import colors as C
from uexinfo.display.adaptive import ColSpec, adaptive_table
from uexinfo.display.formatter import console, print_error, print_ok, print_warn, section
from uexinfo.cli.places import ensure_mission_places, mission_node_map, place_link, player_places, player_system
from uexinfo.models.mission import Mission, MissionObjective

_SUBS = frozenset({
    "list", "add", "edit", "remove", "scan", "view", "+", "offres", "offers",
    "clear", "vider", "effacer", "lieux", "places", "route", "chemin", "pris", "taken",
    "fenetre", "fenêtre", "window",
    # alias français
    "liste", "ajouter", "modifier", "supprimer", "voir",
})

_IMAGE_EXTS = frozenset({".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp"})


@register("mission", "m")
def cmd_mission(args: list[str], ctx) -> None:
    """Catalogue de missions."""
    sub = args[0].lower() if args else ""

    if not sub or sub not in _SUBS:
        _show_help()
        return

    if sub in ("list", "liste"):
        _cmd_list(ctx)

    elif sub in ("add", "ajouter"):
        rest = args[1:]
        if not rest:
            _cmd_add_from_scan(ctx)
        elif _is_image(rest[0]):
            _cmd_add_from_file(rest[0], ctx)
        else:
            _cmd_add(rest, ctx)

    elif sub in ("edit", "modifier"):
        _cmd_edit(args[1:], ctx)

    elif sub in ("remove", "supprimer"):
        _cmd_remove(args[1:], ctx)

    elif sub in ("view", "voir"):
        _cmd_view(args[1:], ctx)

    elif sub == "+":
        _cmd_add_to_voyage(args[1:], ctx)

    elif sub in ("clear", "vider", "effacer"):
        _cmd_clear(ctx)

    elif sub == "scan":
        _cmd_scan_db(args[1:], ctx)

    elif sub in ("offres", "offers"):
        _cmd_offers(args[1:], ctx)

    elif sub in ("lieux", "places"):
        _cmd_places(args[1:], ctx)

    elif sub in ("route", "chemin"):
        _cmd_route(args[1:], ctx)

    elif sub in ("pris", "taken"):
        _cmd_taken(ctx)

    elif sub in ("fenetre", "fenêtre", "window"):
        _cmd_window(args[1:], ctx)


_WINDOW_TABS = {"offres": "offres", "offers": "offres", "lot": "lot", "chemin": "chemin", "route": "chemin"}


def _cmd_window(args: list[str], ctx) -> None:
    """/mission fenetre [offres|lot|chemin|fermer] — fenêtre Contrats, séparée et déplaçable."""
    control = getattr(ctx, "contracts_window", None)
    if control is None:
        print_warn("Fenêtre Contrats disponible seulement dans l'overlay.")
        return
    word = args[0].lower() if args else ""
    if word in ("fermer", "close"):
        print_ok(control(close=True))
    else:
        print_ok(control(_WINDOW_TABS.get(word, "")))


# ── Lieux à préciser (D11) ────────────────────────────────────────────────────

def _store_places(m, ctx, *, ask: bool = True) -> None:
    """Relie les lieux de la mission `m` (règle 3 de D11) et signale ceux restés à préciser."""
    left = ensure_mission_places(m, ctx, ask=ask)
    if left:
        print_warn(f"Mission #{m.id or '?'} : lieu(x) à préciser — {', '.join(left)}  (/mission lieux)")


def _cmd_places(args: list[str], ctx) -> None:
    """/mission lieux [id…] — fait départager les lieux de missions restés à préciser.

    Un lieu lu sur un contrat qui ne désigne pas un seul lieu sûr n'est jamais deviné :
    il reste « à préciser » (« ? » dans les listes) jusqu'au choix du joueur ici.
    """
    mm = ctx.mission_manager
    missions = [m for a in args for m in [_pick_mission(a, ctx)] if m] if args else mm.missions
    todo = [m for m in missions if m.unresolved_places]
    if not todo:
        print_ok("Tous les lieux des missions sont reliés.")
        return
    left_total = 0
    for m in todo:
        console.print(f"[{C.LABEL}]#{m.id} {m.name}[/{C.LABEL}]  "
                      f"[{C.DIM}]{', '.join(m.unresolved_places)}[/{C.DIM}]")
        left = ensure_mission_places(m, ctx, ask=True)
        mm.update(m)
        left_total += len(left)
    if left_total:
        print_warn(f"{left_total} lieu(x) toujours à préciser.")
    else:
        print_ok("Lieux reliés.")


# ── Clear catalogue ───────────────────────────────────────────────────────────

def _cmd_clear(ctx) -> None:
    """Efface toutes les missions du catalogue (sans toucher à la DB screenshots)."""
    mm = ctx.mission_manager
    n = len(mm.missions)
    if n == 0:
        print_warn("Le catalogue est déjà vide.")
        return
    n_removed = mm.clear()
    print_ok(f"{n_removed} mission(s) effacée(s) du catalogue.")
    console.print(
        f"[{C.DIM}]La base de captures (scan) est inchangée — "
        f"/mission scan pour réimporter.[/{C.DIM}]"
    )


# ── Scan depuis la DB screenshots ─────────────────────────────────────────────

def _cmd_scan_db(args: list[str], ctx) -> None:
    """Lit la ScreenshotDB et affiche les missions capturées pour sélection."""
    import time

    db = getattr(ctx, "screenshot_db", None)
    if db is None:
        # CLI pur : instancier la DB localement (pas d'OcrWorker actif)
        try:
            from uexinfo.cache.screenshot_db import ScreenshotDB
            db = ScreenshotDB()
            ctx.screenshot_db = db
        except Exception as e:
            print_error(f"Impossible d'accéder à la base screenshots : {e}")
            return

    # Paramètre : "all", "today", ou rien (fenêtre scan.hour)
    scope = args[0].lower() if args else ""
    hours = ctx.cfg.get("scan", {}).get("hour", 2)

    if scope == "all":
        since = 0.0
        scope_label = "toute la base"
    elif scope == "today":
        from datetime import datetime
        since = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        scope_label = "aujourd'hui"
    elif scope == "terminal":
        _show_terminal_scans(db, ctx)
        return
    else:
        since = time.time() - hours * 3600
        scope_label = f"{hours}h"

    missions = db.missions(since=since)
    pending  = [e for e in db.pending_entries() if e.file_mtime >= since]

    if not missions and not pending:
        print_warn(f"Aucune mission dans la DB ({scope_label})")
        console.print(f"[{C.DIM}]Les screenshots sont analysés automatiquement toutes les 10s.[/{C.DIM}]")
        console.print(f"[{C.DIM}]Config : /config scan.hour {hours}  /config scan.auto_ocr on[/{C.DIM}]")
        return

    # Overlay disponible ? → envoyer mission_scan_list
    select_fn = getattr(ctx, "select_fn", None)
    send_fn   = getattr(ctx, "_overlay_send_fn", None)
    if send_fn is not None:
        _send_mission_scan_list(send_fn, missions, pending, scope_label, ctx)
        return

    # CLI pur → affichage tableau + saisie
    _display_mission_scan_cli(missions, pending, scope_label, ctx)


def _send_mission_scan_list(send_fn, missions, pending, scope_label, ctx) -> None:
    """Envoie le message mission_scan_list à l'overlay."""
    from uexinfo.ocr.ocr_worker import category_label
    from uexinfo.cache.mission_scan import already_imported_set, compute_entry_distances

    mm = getattr(ctx, "mission_manager", None)
    imported = already_imported_set(mm) if mm else set()
    graph = ctx.cache.transport_graph

    items = []
    for e in missions:
        dist = compute_entry_distances(e, graph)
        items.append({
            "file":            e.file,
            "session_id":      e.session_id,
            "category":        e.category,
            "category_label":  category_label(e.category),
            "title":           e.title,
            "reward":          e.reward,
            "total_scu":       e.total_scu,
            "sources":         e.sources,
            "destinations":    e.destinations,
            "availability":    e.data.get("availability", ""),
            "contracted_by":   e.data.get("contracted_by", ""),
            "objectives":      e.data.get("objectives", []),
            "hour":            e.timestamp.strftime("%H:%M"),
            "errors":          e.errors,
            "already_imported": e.file in imported,
            "distances":       dist,
        })

    send_fn({
        "type":        "mission_scan_list",
        "scope":       scope_label,
        "n_missions":  len(missions),
        "n_pending":   len(pending),
        "items":       items,
    })


def _display_mission_scan_cli(missions, pending, scope_label, ctx) -> None:
    """Affichage CLI du tableau des missions + saisie sélection."""
    from uexinfo.ocr.ocr_worker import category_label

    if pending:
        console.print(f"[{C.WARNING}]⏳ {len(pending)} screenshot(s) en attente d'OCR...[/{C.WARNING}]")

    if not missions:
        print_warn(f"Aucune mission traitée ({scope_label})")
        return

    section(f"Missions détectées — {scope_label} — {len(missions)} screenshot(s)")

    tbl = Table(show_header=True, box=None, padding=(0, 1),
                row_styles=["", "on grey7"])
    tbl.add_column("#",          style=C.DIM,    width=3,  justify="right")
    tbl.add_column("Heure",      style=C.DIM,    width=5)
    tbl.add_column("Catégorie",  style=C.LABEL,  max_width=22)
    tbl.add_column("Titre",      style="bold",   max_width=38)
    tbl.add_column("SCU",        justify="right", width=5)
    tbl.add_column("Récompense", justify="right", width=12)
    tbl.add_column("Départ",     style=C.UEX,    max_width=20)
    tbl.add_column("→",          style=C.DIM,    width=1)
    tbl.add_column("Arrivée",    style=C.UEX,    max_width=20)

    for i, e in enumerate(missions, 1):
        scu_str    = f"{e.total_scu:.0f}{C.SCU}" if e.total_scu else "—"
        reward_str = f"{e.reward:,}".replace(",", " ") if e.reward else "—"
        srcs = ", ".join(e.sources[:2]) or "—"
        dsts = ", ".join(e.destinations[:2]) or "—"
        cat  = category_label(e.category)
        err  = f" [{C.WARNING}]⚠[/{C.WARNING}]" if e.errors else ""
        tbl.add_row(
            str(i), e.timestamp.strftime("%H:%M"), cat,
            e.title + err, scu_str, reward_str, srcs, "→", dsts,
        )

    console.print(tbl)
    console.print()

    # Saisie sélection
    console.print(f"[{C.LABEL}]Sélection[/{C.LABEL}] [{C.DIM}](ex: 1,3,5-8  ou  all  ou  Entrée pour annuler) :[/{C.DIM}] ", end="")
    try:
        raw = input().strip()
    except (EOFError, KeyboardInterrupt):
        return

    if not raw or raw.lower() in ("n", "non", "annuler", "cancel", ""):
        return

    selected = _parse_selection(raw, len(missions))
    if not selected:
        print_warn("Aucune sélection valide")
        return

    console.print()
    console.print(f"[{C.DIM}]Ajouter au : [bold]catalogue[/bold] seulement (c)  ou  catalogue + [bold]voyage actif[/bold] (v) ?[/{C.DIM}] ", end="")
    try:
        dest = input().strip().lower()
    except (EOFError, KeyboardInterrupt):
        dest = "c"

    add_to_voyage = dest in ("v", "voyage")
    added = _add_selected_missions(missions, selected, add_to_voyage, ctx)
    console.print()
    if add_to_voyage and ctx.voyage_manager.get_active():
        v = ctx.voyage_manager.get_active()
        print_ok(f"{added} mission(s) ajoutée(s) au catalogue et au voyage « {v.name} »")
    else:
        print_ok(f"{added} mission(s) ajoutée(s) au catalogue")


def _parse_selection(raw: str, max_n: int) -> list[int]:
    """Parse '1,3,5-8' ou 'all' → liste d'indices 0-based."""
    if raw.lower() == "all":
        return list(range(max_n))
    indices = []
    for part in raw.split(","):
        part = part.strip()
        if "-" in part:
            try:
                a, b = part.split("-", 1)
                for n in range(int(a), int(b) + 1):
                    if 1 <= n <= max_n:
                        indices.append(n - 1)
            except ValueError:
                pass
        else:
            try:
                n = int(part)
                if 1 <= n <= max_n:
                    indices.append(n - 1)
            except ValueError:
                pass
    # dédupliquer en conservant l'ordre
    seen = set()
    return [i for i in indices if not (i in seen or seen.add(i))]


def _add_selected_missions(missions, indices: list[int], add_to_voyage: bool, ctx) -> int:
    """Ajoute les missions sélectionnées au catalogue (et éventuellement au voyage)."""
    from uexinfo.cache.mission_scan import entry_to_mission_result, source_raw_from_entry
    mm = ctx.mission_manager
    vm = ctx.voyage_manager
    added = 0

    for i in indices:
        if i >= len(missions):
            continue
        e = missions[i]
        # Reconstruire MissionResult depuis le dict data de la DB
        mr = entry_to_mission_result(e)
        if mr is None:
            print_warn(f"#{i+1} : données manquantes, ignoré")
            continue
        kwargs = mr.to_mission_kwargs()
        kwargs["source_raw"] = source_raw_from_entry(e)
        kwargs["scanned_at"] = e.file_mtime
        from uexinfo.models.mission import Mission
        m = Mission(id=0, **kwargs)
        _store_places(m, ctx)
        mm.add(m)
        added += 1
        console.print(f"  [{C.SUCCESS}]✓[/{C.SUCCESS}] [{C.LABEL}]#{m.id}[/{C.LABEL}] {m.name}")

        if add_to_voyage:
            active = vm.get_active()
            if active:
                active.mission_ids.append(m.id)
                vm.update(active)

    return added


def _show_terminal_scans(db, ctx) -> None:
    """Affiche les terminaux scannés dans la DB."""
    from uexinfo.ocr.ocr_worker import category_label
    terminals = db.terminals()
    if not terminals:
        print_warn("Aucun terminal scanné dans la base")
        return
    section(f"Terminaux scannés — {len(terminals)} captures")
    tbl = Table(show_header=True, box=None, padding=(0, 1),
                row_styles=["", "on grey7"])
    tbl.add_column("Heure",    style=C.DIM,   width=8)
    tbl.add_column("Terminal", style=C.LABEL, max_width=30)
    tbl.add_column("Type",     style=C.DIM,   width=12)
    tbl.add_column("Commodités", justify="right", width=5)
    for e in terminals:
        n_comm = len(e.data.get("commodities", []))
        tbl.add_row(
            e.timestamp.strftime("%d/%m %H:%M"),
            e.data.get("terminal", e.file),
            category_label(e.category),
            str(n_comm),
        )
    console.print(tbl)


def _is_image(path: str) -> bool:
    """Vrai si l'argument désigne une image (extension connue) ou un fichier existant."""
    p = Path(path)
    return p.suffix.lower() in _IMAGE_EXTS or p.exists()


# ── Affichage liste ───────────────────────────────────────────────────────────

def _cmd_list(ctx) -> None:
    """/mission list — tableau du catalogue : récompense, SCU, départs, arrivées, synergies."""
    mm = ctx.mission_manager
    if not mm.missions:
        print_warn("Aucune mission dans le catalogue (missions enregistrées). Les offres lues "
                   "dans le mobiGlas : /mission offres (bouton « Offres du mobiGlas »).")
        console.print(f"[{C.DIM}]/mission add <nom> reward:<n> obj:<commodité> from:<source> to:<dest> scu:<n>[/{C.DIM}]")
        return

    section("Catalogue de missions")

    # Colonnes fixes : # 3, Scan 16, Dist 6, SCU 5, Récompense 12, Syn 4 = 46
    # Colonnes flexibles : Nom / Départ / Arrivée — poids égaux (1/1/1)
    tbl = adaptive_table([
        ColSpec("#",          width=3,  justify="right", style=C.DIM),
        ColSpec("Scan",       width=16,                  style=C.DIM),
        ColSpec("Nom",        flex=1,   min_flex=12,     style=C.LABEL),
        ColSpec("Départ",     flex=1,   min_flex=10,     style=C.UEX),
        ColSpec("Arrivée",    flex=1,   min_flex=10,     style=C.UEX),
        ColSpec("Dist",       width=6,  justify="right"),
        ColSpec("SCU",        width=5,  justify="right"),
        ColSpec("Récompense", width=12, justify="right"),
        ColSpec("Syn",        width=4),
    ], row_styles=["", "on grey7"])

    graph = ctx.cache.transport_graph
    player = getattr(ctx, "player", None)
    player_loc = player.location if player and player.location else None
    player_node = _player_graph_node(ctx, graph)
    nodes = mission_node_map(mm.missions, graph)     # lieux par référence (D11)
    shown, hidden = _visible_missions(ctx, mm.missions, nodes, graph)
    _dist_cache: dict = {}
    from datetime import datetime as _dt

    for m in shown:
        refs = m.place_refs()
        scu_str    = f"{m.total_scu:.0f}{C.SCU}" if m.total_scu else "—"
        reward_str = f"{m.reward_uec // 1000}K{C.AUEC}" if m.reward_uec >= 1000 else f"{m.reward_uec}{C.AUEC}"
        tags       = " ".join(mm.synergies(m))

        # Date de scan + clé screenshot (ex: "8FE" depuis "ocr:ScreenShot-...-8FE.jpg")
        if m.scanned_at:
            scan_str = _dt.fromtimestamp(m.scanned_at).strftime("%d/%m %H:%M")
        elif m.source_raw == "manual":
            scan_str = "manuel"
        elif m.source_raw == "trade":
            scan_str = "trade"
        else:
            scan_str = "—"
        if m.source_raw and m.source_raw.startswith("ocr:"):
            _km = re.search(r'-([0-9A-Fa-f]{3,4})\.jpg$', m.source_raw)
            if _km:
                scan_str += f" {_km.group(1)}"

        srcs_parts = []
        for loc in m.all_sources[:3]:
            short = place_link(loc, refs.get(loc), _short_loc(loc))
            d = _player_dist(player_node, nodes.get(loc), graph, _dist_cache) if player_node else None
            srcs_parts.append(f"{short} ({d})" if d else short)

        dsts_parts = []
        for loc in m.all_destinations[:3]:
            short = place_link(loc, refs.get(loc), _short_loc(loc))
            d = _player_dist(player_node, nodes.get(loc), graph, _dist_cache) if player_node else None
            dsts_parts.append(f"{short} ({d})" if d else short)

        srcs_str = "\n".join(srcs_parts) if srcs_parts else "—"
        dsts_str = "\n".join(dsts_parts) if dsts_parts else "—"

        # Distance src→dst de la mission
        dist_str = "?"
        for src_loc in m.all_sources[:1]:
            for dst_loc in m.all_destinations[:1]:
                sn = nodes.get(src_loc)
                dn = nodes.get(dst_loc)
                if sn and dn:
                    try:
                        r = graph.find_shortest_path(sn, dn)
                        if r and r.total_distance is not None:
                            dist_str = _fmt_dist(r.total_distance)
                    except Exception:
                        pass

        has_delay = any(o.time_cost for o in m.objectives)
        name_display = m.name + (f" [{C.WARNING}]⏱[/{C.WARNING}]" if has_delay else "")

        tbl.add_row(
            str(m.id), scan_str,
            name_display, srcs_str, dsts_str,
            dist_str, scu_str, reward_str, tags,
        )

    player_hint = f" · depuis {player_node or _short_loc(player_loc)}" if player_loc else ""
    active_voyage = ctx.voyage_manager.get_active() if hasattr(ctx, "voyage_manager") else None

    if hidden:
        print_warn(f"{hidden} mission(s) masquée(s) par le filtre de systèmes ({_system_filter_text(ctx)}) "
                   "— /select clear system pour tout voir")
    if not shown:
        print_warn("Aucune mission dans les systèmes choisis. Les offres lues dans le mobiGlas sont "
                   "dans /mission offres (bouton « Offres du mobiGlas »).")
        return
    overlay_fn = getattr(ctx, "_overlay_send_fn", None)
    if overlay_fn is not None:
        _send_mission_list_actions(overlay_fn, mm, ctx, active_voyage)
    else:
        console.print(tbl)
        if active_voyage:
            console.print(f"\n[{C.DIM}]{len(mm.missions)} mission(s){player_hint} · "
                          f"[bold {C.LABEL}]+<id>[/bold {C.LABEL}] [{C.DIM}]ajoute au voyage «[/{C.DIM}] "
                          f"[{C.LABEL}]{active_voyage.name}[/{C.LABEL}] [{C.DIM}]»[/{C.DIM}]")
            console.print(f"[{C.DIM}]  ex: /mission + 42  ou  /voyage mission add 42[/{C.DIM}]")
        else:
            console.print(f"\n[{C.DIM}]{len(mm.missions)} mission(s){player_hint} · /mission add <fichier> ou <nom> · /voyage pour planifier[/{C.DIM}]")



def _send_mission_list_actions(send_fn, mm, ctx, active_voyage=None) -> None:
    """Envoie le catalogue de missions à l'overlay pour affichage avec boutons d'action inline."""
    from datetime import datetime as _dt

    graph = ctx.cache.transport_graph
    player = getattr(ctx, "player", None)
    player_loc = player.location if player and player.location else None
    player_node = _player_graph_node(ctx, graph)
    nodes = mission_node_map(mm.missions, graph)     # lieux par référence (D11)
    shown, _ = _visible_missions(ctx, mm.missions, nodes, graph)
    _dist_cache: dict = {}

    # Résoudre les chemins absolus pour les screenshots
    try:
        from uexinfo.cache.screenshot_db import ScreenshotDB as _SDB
        _sdb = getattr(ctx, "screenshot_db", None) or _SDB()
    except Exception:
        _sdb = None

    items = []
    for m in shown:
        scu_str    = f"{m.total_scu:.0f}" if m.total_scu else ""
        reward_str = f"{m.reward_uec // 1000}K" if m.reward_uec and m.reward_uec >= 1000 else str(m.reward_uec or 0)
        tags       = " ".join(mm.synergies(m))

        if m.scanned_at:
            scan_str = _dt.fromtimestamp(m.scanned_at).strftime("%d/%m %H:%M")
        elif m.source_raw == "manual":
            scan_str = "manuel"
        elif m.source_raw == "trade":
            scan_str = "trade"
        else:
            scan_str = "—"

        screenshot_key  = None
        screenshot_path = None
        if m.source_raw and m.source_raw.startswith("ocr:"):
            filename = m.source_raw[4:]
            km = re.search(r'-([0-9A-Fa-f]{3,4})\.jpg$', filename, re.IGNORECASE)
            if km:
                screenshot_key = km.group(1)
                scan_str += f" {screenshot_key}"
            if _sdb:
                try:
                    entry = _sdb.get(filename)
                    if entry and entry.path:
                        screenshot_path = entry.path
                except Exception:
                    pass

        srcs = list(m.all_sources[:3])
        dsts = list(m.all_destinations[:3])

        dist_str = ""
        for src_loc in m.all_sources[:1]:
            for dst_loc in m.all_destinations[:1]:
                sn = nodes.get(src_loc)
                dn = nodes.get(dst_loc)
                if sn and dn:
                    try:
                        r = graph.find_shortest_path(sn, dn)
                        if r and r.total_distance is not None:
                            dist_str = _fmt_dist(r.total_distance)
                    except Exception:
                        pass

        refs = m.place_refs()
        items.append({
            "id":              m.id,
            "name":            m.name or "",
            "scan":            scan_str,
            "scu":             scu_str,
            "reward":          reward_str,
            "sources":         srcs,
            "destinations":    dsts,
            # Référence de chaque lieu (« node:… ») ; "" = lieu à préciser (D11)
            "source_refs":      [refs.get(x, "") for x in srcs],
            "destination_refs": [refs.get(x, "") for x in dsts],
            "dist":            dist_str,
            "synergies":       tags,
            "has_delay":       any(o.time_cost for o in m.objectives),
            "screenshot_key":  screenshot_key,
            "screenshot_path": screenshot_path,
        })

    send_fn({
        "type":          "mission_actions_inline",
        "missions":      items,
        "active_voyage": active_voyage.name if active_voyage else None,
    })


def _mission_systems(m, nodes: dict, graph) -> set[str]:
    """Systèmes des lieux reliés d'une mission (minuscules) ; vide si aucun lieu n'est relié."""
    out = set()
    for loc in list(m.all_sources) + list(m.all_destinations):
        n = nodes.get(loc)
        node = graph.nodes.get(n) if (graph is not None and n) else None
        if node is not None and node.system and node.system != "Unknown":
            out.add(node.system.lower())
    return out


def _visible_missions(ctx, missions, nodes: dict, graph) -> tuple[list, int]:
    """Missions gardées par le filtre `/select system` (+inclus, -exclus) et nombre masquées.
    Une mission sans lieu relié reste visible (système inconnu : rien n'est deviné)."""
    from uexinfo.cli.commands.select import _get_filters
    sf = _get_filters(ctx).get("system") or {}
    inc = {str(x).lower() for x in sf.get("include", [])}
    exc = {str(x).lower() for x in sf.get("exclude", [])}
    shown = []
    for m in missions:
        ss = _mission_systems(m, nodes, graph)
        if ss and ((inc and not ss & inc) or (exc and ss <= exc)):
            continue
        shown.append(m)
    return shown, len(missions) - len(shown)


def _system_filter_text(ctx) -> str:
    """« +pyro -nyx » : filtre de systèmes actif."""
    from uexinfo.cli.commands.select import _get_filters
    sf = _get_filters(ctx).get("system") or {}
    return " ".join([f"+{x}" for x in sf.get("include", [])] + [f"-{x}" for x in sf.get("exclude", [])])


def _player_graph_node(ctx, graph):
    """Nœud du graphe de la position du joueur, retrouvé par identifiant (D11)."""
    from uexinfo.cli.commands.nav import _player_node
    return _player_node(ctx, graph) if graph is not None else None


def _pick_among(missions: list, ctx, title: str):
    """Mission choisie par le joueur dans `missions` (sélecteur de l'overlay) ; None si
    annulé. Hors overlay : la liste est affichée et rien n'est choisi."""
    from uexinfo.cli.selector import SelectItem, pick
    items = [SelectItem(label=f"#{m.id} {m.name}",
                        value=m,
                        meta=f"{(m.all_sources or ['?'])[0]} → {(m.all_destinations or ['?'])[0]}")
             for m in missions]
    if callable(getattr(ctx, "select_fn", None)):
        chosen = pick(ctx, items, title=title, mode="single")
        if chosen:
            return chosen[0].value
        print_warn("Choix annulé.")
        return None
    console.print(f"[{C.WARNING}]{title} — précisez le numéro :[/{C.WARNING}]")
    for it in items:
        console.print(f"  [{C.LABEL}]{it.label}[/{C.LABEL}]  [{C.DIM}]{it.meta}[/{C.DIM}]")
    return None


def _pick_mission(ref: str, ctx, quiet: bool = False):
    """Mission désignée par `ref` (id, nom exact ou partie de nom), règle 3 (D11) :
    plusieurs missions ⇒ liste au joueur. None si introuvable (message sauf `quiet`) ou annulé."""
    found = ctx.mission_manager.find(ref)
    if len(found) == 1:
        return found[0]
    if not found:
        if not quiet:
            print_warn(f"Mission introuvable : {ref}")
        return None
    return _pick_among(found, ctx, f"Plusieurs missions pour « {ref} »")


from uexinfo.display.loc import loc_display as _loc_display


def _short_loc(name: str, max_chars: int = 20) -> str:
    """Code court d'un lieu — délègue à loc_display (alimente le registre overlay)."""
    return _loc_display(name, max_chars=max_chars, short=True)


def _fmt_dist(d_gm: float) -> str:
    """Distance compacte : 65.2 Gm → '65G',  0.012 Gm → '12M',  ~0 → 'ici'."""
    if d_gm < 0.0005:
        return "ici"
    if d_gm >= 1:
        return f"{d_gm:.0f}G"
    return f"{d_gm * 1000:.0f}M"


def _player_dist(player_node: str, node: str | None, graph, cache: dict) -> str | None:
    """Retourne la distance formatée player_node → node (avec cache) ; None si le lieu
    n'est pas relié au graphe (à préciser)."""
    key = (player_node, node)
    if key in cache:
        return cache[key]
    result_str = None
    if node:
        try:
            r = graph.find_shortest_path(player_node, node)
            if r and r.total_distance is not None:
                result_str = _fmt_dist(r.total_distance)
        except Exception:
            pass
    cache[key] = result_str
    return result_str


# ── Add depuis dernier scan ───────────────────────────────────────────────────

def _cmd_add_from_scan(ctx) -> None:
    """/mission add sans argument — ajoute la mission du dernier scan s'il s'agit d'un écran de contrat."""
    from uexinfo.models.mission_result import MissionResult
    last = ctx.last_scan
    if last is None:
        print_warn("Aucun scan disponible")
        console.print(f"[{C.DIM}]Usage : /mission add <fichier.jpg>  ou  /scan <fichier> puis /mission add[/{C.DIM}]")
        return
    if not isinstance(last, MissionResult):
        print_warn("Le dernier scan est un terminal de commerce, pas une mission")
        console.print(f"[{C.DIM}]Usage : /mission add <fichier.jpg> pour scanner directement[/{C.DIM}]")
        return
    _add_mission_result(last, ctx)


def _cmd_add_from_file(path_str: str, ctx) -> None:
    """Scanne un fichier image et ajoute la mission au catalogue."""
    from pathlib import Path as _Path
    p = _Path(path_str)
    if not p.exists():
        print_error(f"Fichier introuvable : {path_str}")
        return

    from uexinfo.cli.commands.scan import _scan_image_file
    from uexinfo.models.mission_result import MissionResult

    console.print(f"[{C.DIM}]Scan de {p.name}...[/{C.DIM}]")
    try:
        result = _scan_image_file(ctx, p)
    except Exception as e:
        print_error(f"Erreur OCR : {e}")
        return

    if result is None:
        print_error("OCR n'a rien extrait")
        return
    if not isinstance(result, MissionResult):
        print_warn(f"Ce screenshot ({p.name}) est un terminal de commerce, pas une mission")
        return

    ctx.last_scan = result
    _add_mission_result(result, ctx)


def _add_mission_result(mr, ctx) -> None:
    """Crée une mission à partir d'un scan de contrat et l'ajoute au catalogue."""
    from uexinfo.models.mission_result import MissionResult
    if not mr.parsed_objectives:
        print_warn("Pas d'objectifs parsés dans ce scan")
        console.print(f"[{C.DIM}]Utilisez /scan debug <fichier> pour diagnostiquer.[/{C.DIM}]")
        return

    kwargs = mr.to_mission_kwargs()
    mm = ctx.mission_manager
    m = Mission(id=0, **kwargs)
    _store_places(m, ctx)
    mm.add(m)

    reward_str = f"{m.reward_uec:,}".replace(",", " ")
    print_ok(f"Mission #{m.id} ajoutée : {m.name}  [{C.DIM}]{reward_str} aUEC  {len(m.objectives)} objectif(s)[/{C.DIM}]")
    for o in mr.parsed_objectives:
        if o.kind == "collect":
            console.print(f"  [{C.DIM}]↑ Collect {o.commodity} depuis {o.location}[/{C.DIM}]")
        elif o.kind == "deliver":
            hint = f" above {o.location_hint}" if o.location_hint else ""
            console.print(f"  [{C.DIM}]↓ Deliver {o.quantity_scu} SCU → {o.location}{hint}[/{C.DIM}]")


# ── Add ───────────────────────────────────────────────────────────────────────

def _cmd_add(args: list[str], ctx) -> None:
    """/mission add <nom> reward:<n> [obj:… from:… to:… scu:…]+ — saisie manuelle.

    Le nom va jusqu'au premier argument « clé:valeur » ; chaque `obj:` ouvre un nouvel objectif.
    """
    mm = ctx.mission_manager
    if not args:
        _show_add_help()
        return

    # Premier token non-kv = nom de la mission
    name_parts = []
    rest = []
    for i, a in enumerate(args):
        if ":" in a or a.lower() in ("tdd", "shop"):
            rest = args[i:]
            break
        name_parts.append(a)

    if not name_parts:
        print_error("Nom de mission manquant")
        _show_add_help()
        return

    name = " ".join(name_parts)
    reward = 0
    objectives: list[MissionObjective] = []
    current: dict = {}

    for arg in rest:
        low = arg.lower()
        if low.startswith("reward:"):
            try:
                reward = int(arg[7:].replace(",", "").replace(" ", "").replace("k", "000"))
            except ValueError:
                print_warn(f"Récompense invalide : {arg[7:]}")
        elif low.startswith("obj:"):
            if current:
                objectives.append(MissionObjective(**current))
            current = {"commodity": arg[4:] or None}
        elif low.startswith("from:"):
            current["source"] = arg[5:] or None
        elif low.startswith("to:"):
            current["destination"] = arg[3:] or None
        elif low.startswith("scu:"):
            try:
                current["quantity_scu"] = float(arg[4:])
            except ValueError:
                print_warn(f"SCU invalide : {arg[4:]}")
        elif low in ("tdd", "shop"):
            current["time_cost"] = low
        elif low.startswith("delay:"):
            current["time_cost"] = arg[6:]
        elif low.startswith("note:"):
            current["notes"] = arg[5:]

    if current:
        objectives.append(MissionObjective(**current))

    m = Mission(id=0, name=name, reward_uec=reward, objectives=objectives, source_raw="manual")
    _store_places(m, ctx)
    mm.add(m)

    reward_str = f"{reward:,}".replace(",", " ")
    print_ok(f"Mission #{m.id} ajoutée : {name}  [{C.DIM}]{reward_str} aUEC  {len(objectives)} objectif(s)[/{C.DIM}]")


# ── Edit ──────────────────────────────────────────────────────────────────────

def _cmd_edit(args: list[str], ctx) -> None:
    """/mission edit [id | a-b | liste] — ouvre le formulaire d'édition de l'overlay pour ces missions."""
    mm = ctx.mission_manager
    all_missions = mm.missions
    if not all_missions:
        print_error("Aucune mission enregistrée")
        return

    # Parse args: no args → all, range "1-5", or list of IDs
    if not args:
        missions = all_missions
    else:
        refs: list[str] = []
        for a in args:
            iv = re.match(r"^(\d+)-(\d+)$", a)
            if iv:
                refs += [str(x) for x in range(int(iv.group(1)), int(iv.group(2)) + 1)]
            else:
                refs.append(a)
        missions = []
        for ref in refs:
            m = _pick_mission(ref, ctx)
            if m:
                missions.append(m)
        if not missions:
            return

    # Build location names from graph + LocationIndex
    loc_names: list[str] = []
    try:
        graph = ctx.cache.load_transport_graph()
        loc_names += list(graph.keys())
    except Exception:
        pass
    if ctx.location_index:
        for e in ctx.location_index._entries:
            n = e.name.strip()
            if n and n not in loc_names:
                loc_names.append(n)

    # Mode overlay : envoyer les données via WebSocket, pas de TUI terminal
    overlay_fn = getattr(ctx, "_overlay_send_fn", None)
    if overlay_fn is not None:
        # Résoudre les chemins absolus via ScreenshotDB
        try:
            from uexinfo.cache.screenshot_db import ScreenshotDB as _SDB
            _sdb = getattr(ctx, "screenshot_db", None) or _SDB()
        except Exception:
            _sdb = None

        def _mission_dict(m):
            """Mission sous la forme attendue par le formulaire d'édition, avec sa capture d'écran si elle est connue."""
            d = {
                "id":           m.id,
                "name":         m.name or "",
                "reward":       m.reward_uec or 0,
                "scu":          m.total_scu or 0,
                "sources":      list(m.all_sources),
                "destinations": list(m.all_destinations),
                "screenshot_key":  None,
                "screenshot_path": None,
            }
            src = m.source_raw or ""
            if src.startswith("ocr:"):
                filename = src[4:]
                km = re.search(r"-([0-9A-Fa-f]{3,4})\.jpg", filename, re.IGNORECASE)
                if km:
                    d["screenshot_key"] = km.group(1)
                # Résoudre le chemin absolu
                if _sdb:
                    try:
                        entry = _sdb.get(filename)
                        if entry and entry.path:
                            d["screenshot_path"] = entry.path
                    except Exception:
                        pass
            return d

        overlay_fn({
            "type":           "mission_edit",
            "missions":       [_mission_dict(m) for m in missions],
            "location_names": loc_names,
        })
        return

    print_warn("Édition des missions uniquement disponible depuis l'overlay.")


# ── Remove ────────────────────────────────────────────────────────────────────

def _cmd_remove(args: list[str], ctx) -> None:
    """/mission remove <id | a-b …> — supprime une ou plusieurs missions (intervalles acceptés)."""
    mm = ctx.mission_manager
    if not args:
        print_error("Identifiant de mission manquant")
        return

    # Développer les intervalles  ex: "5-23" → ["5","6",...,"23"]
    refs: list[str] = []
    for a in args:
        iv = re.match(r"^(\d+)-(\d+)$", a)
        if iv:
            lo, hi = int(iv.group(1)), int(iv.group(2))
            if lo > hi:
                lo, hi = hi, lo
            refs.extend(str(i) for i in range(lo, hi + 1))
        else:
            refs.append(a)

    removed, not_found = 0, []
    for ref in refs:
        if mm.remove(ref):
            removed += 1
        else:
            not_found.append(ref)

    if removed:
        print_ok(f"{removed} mission(s) supprimée(s)")
    if not_found:
        if len(refs) == 1:
            print_error(f"Mission introuvable : {not_found[0]}")
        else:
            print_warn(f"Introuvable(s) : {', '.join(not_found)}")


# ── View ─────────────────────────────────────────────────────────────────────

def _cmd_view(args: list[str], ctx) -> None:
    """Affiche le détail d'une mission + distances croisées sources × destinations."""
    mm = ctx.mission_manager
    if not mm.missions:
        print_warn("Aucune mission dans le catalogue")
        return

    # Mission désignée, sinon choisie dans le sélecteur de l'overlay (pas de saisie terminal)
    m = (_pick_mission(" ".join(args), ctx) if args
         else _pick_among(mm.missions, ctx, "Choisir une mission"))
    if not m:
        return

    graph = ctx.cache.transport_graph
    player = getattr(ctx, "player", None)
    player_loc = player.location if player and player.location else None
    player_node = _player_graph_node(ctx, graph)
    nodes = mission_node_map([m], graph)     # lieux par référence (D11)
    refs = m.place_refs()

    # ── En-tête mission ────────────────────────────────────────────────────
    section(f"Mission #{m.id} — {m.name}")
    reward_str = f"{m.reward_uec // 1000}K{C.AUEC}" if m.reward_uec >= 1000 else f"{m.reward_uec}{C.AUEC}"
    scu_str    = f"{m.total_scu:.0f}{C.SCU}" if m.total_scu else ""
    console.print(f"  [{C.LABEL}]Récompense:[/{C.LABEL}] {reward_str}" +
                  (f"   [{C.LABEL}]Fret:[/{C.LABEL}] {scu_str}" if scu_str else ""))

    sources      = m.all_sources      or []
    destinations = m.all_destinations or []

    if not sources and not destinations:
        console.print(f"  [{C.DIM}]Aucun objectif de transport.[/{C.DIM}]")
        return

    _dist_cache: dict = {}
    from_label = player_node or (_short_loc(player_loc) if player_loc else "?")

    # ── Distance joueur → sources (ou destinations si pas de sources) ──────
    locs_for_player = sources if sources else destinations
    locs_label = "départs" if sources else "destinations"
    if player_node and locs_for_player:
        console.print()
        console.print(f"  [{C.LABEL}]Distance depuis {from_label} vers {locs_label} :[/{C.LABEL}]")
        for loc in locs_for_player:
            d = _player_dist(player_node, nodes.get(loc), graph, _dist_cache)
            console.print(f"    → [{C.UEX}]{place_link(loc, refs.get(loc), _short_loc(loc))}[/{C.UEX}]  {d or '?'}")

    # ── Table croisée sources × destinations ──────────────────────────────
    if sources and destinations:
        console.print()

        matrix: dict[tuple, tuple[float | None, str]] = {}
        for src in sources:
            src_node = nodes.get(src)
            for dst in destinations:
                dst_node = nodes.get(dst)
                raw_d, fmt_d = None, "?"
                if src_node and dst_node:
                    try:
                        r = graph.find_shortest_path(src_node, dst_node)
                        if r and r.total_distance is not None:
                            raw_d = r.total_distance
                            fmt_d = _fmt_dist(raw_d)
                    except Exception:
                        pass
                matrix[(src, dst)] = (raw_d, fmt_d)

        raw_vals = [v[0] for v in matrix.values() if v[0] is not None]
        min_d = min(raw_vals) if raw_vals else None

        tbl = Table(show_header=True, box=None, padding=(0, 1))
        tbl.add_column("Départ \\ Arrivée", style=C.LABEL, min_width=12)
        for dst in destinations:
            tbl.add_column(_short_loc(dst), justify="right", min_width=8)

        for src in sources:
            row = [place_link(src, refs.get(src), _short_loc(src))]
            for dst in destinations:
                raw_d, fmt_d = matrix[(src, dst)]
                is_min = (raw_d is not None and min_d is not None
                          and abs(raw_d - min_d) < 0.001)
                row.append(f"[bold green]{fmt_d}[/bold green]" if is_min else fmt_d)
            tbl.add_row(*row)

        console.print(tbl)


# ── Ajout rapide au voyage ────────────────────────────────────────────────────

def _cmd_add_to_voyage(args: list[str], ctx) -> None:
    """Ajoute une ou plusieurs missions au voyage actif."""
    vm = ctx.voyage_manager
    active = vm.get_active()
    if not active:
        print_warn("Aucun voyage actif — activez-en un avec /voyage on <id>")
        return

    mm = ctx.mission_manager
    if not args:
        print_error("Identifiant(s) de mission manquant(s)  ex: /mission + 42")
        return

    # Développer les intervalles
    refs: list[str] = []
    for a in args:
        iv = re.match(r"^(\d+)-(\d+)$", a)
        if iv:
            lo, hi = int(iv.group(1)), int(iv.group(2))
            if lo > hi:
                lo, hi = hi, lo
            refs.extend(str(i) for i in range(lo, hi + 1))
        else:
            refs.append(a)

    added, not_found = 0, []
    for ref in refs:
        m = _pick_mission(ref, ctx, quiet=True)
        if not m:
            if not mm.find(ref):
                not_found.append(ref)
            continue
        if m.id not in active.mission_ids:
            active.mission_ids.append(m.id)
            added += 1
        else:
            console.print(f"  [{C.DIM}]#{m.id} déjà dans le voyage[/{C.DIM}]")

    if added:
        vm.update(active)
        print_ok(f"{added} mission(s) ajoutée(s) au voyage « {active.name} »")
    if not_found:
        print_warn(f"Introuvable(s) : {', '.join(not_found)}")


# ── Aide ─────────────────────────────────────────────────────────────────────

# ── Offres lues dans les captures de la liste des contrats ───────────────────

def _screenshot_db(ctx):
    """Base des captures du contexte, ouverte au premier appel."""
    db = getattr(ctx, "screenshot_db", None)
    if db is None:
        from uexinfo.cache.screenshot_db import ScreenshotDB
        db = ScreenshotDB()
        ctx.screenshot_db = db
    return db


def _scope(args: list[str], ctx) -> tuple[float, str]:
    """« today », « all » ou rien (fenêtre scan.hour) → (depuis, libellé)."""
    import time
    from datetime import datetime
    scope = args[0].lower() if args else ""
    if scope == "all":
        return 0.0, "toute la base"
    if scope == "today":
        return datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp(), "aujourd'hui"
    hours = ctx.cfg.get("scan", {}).get("hour", 2)
    return time.time() - hours * 3600, f"{hours}h"


def _entry_cards(entry) -> list:
    """Cartes d'une capture : champ « contracts » (lecteur actuel), sinon ancienne « mission_list »."""
    from uexinfo.ocr.contract_list import ContractCard
    data = entry.data if isinstance(entry.data, dict) else {}
    names = {f for f in ContractCard.__dataclass_fields__}
    cards = [ContractCard(**{k: v for k, v in d.items() if k in names}) for d in data.get("contracts") or []]
    if not cards:
        cards = [ContractCard(title=d.get("title", ""), reward=d.get("reward_k") or None)
                 for d in data.get("mission_list") or [] if d.get("title")]
    return cards


def _ship_hold(ctx) -> tuple[int, int | None, str]:
    """(SCU, plus grande caisse chargeable, nom) du vaisseau actif ; (0, None, « ») sans vaisseau."""
    p = ctx.player
    ship = next((s for s in p.ships if s.name == p.active_ship), None)
    if ship is None:
        return 0, None, ""
    sizes = [int(k) for k, n in (ship.cargo_config or {}).items() if n]
    return int(ship.scu or 0), (max(sizes) if sizes else None), ship.name


def lot_for(ctx, args: list[str] = ()) -> dict:
    """Meilleur lot des offres lues, pour la commande et la fenêtre Contrats.

    `args` : `[scu] [dest N] [max N]` de `/mission offres lot`. Renvoie un dict : `lot` (None si
    rien à calculer), `capacity`, `max_box`, `ship`, `max_dest`, `one_per_dest`, `busy`,
    `forced`, `excluded`, `error`.

    Un contrat par destination (`[contracts] lot_one_per_destination`, on par défaut) : contourne
    le bug Alpha 5.0 STARC-226529 (ascenseur de fret qui refuse tout quand plusieurs contrats
    livrent le même lieu) ; les lieux des contrats déjà pris comptent.
    """
    import time
    from uexinfo.cli import circuit
    from uexinfo.rules.cargo_lot import MAX_CONTRACTS, best_lot

    board = circuit.board(ctx)
    now = time.time()
    items = board.lot_items(now)
    capacity, max_box, ship = _ship_hold(ctx)
    max_count = MAX_CONTRACTS
    try:
        max_dest = int(ctx.cfg.get("contracts", {}).get("lot_destinations", 0) or 0)
    except (TypeError, ValueError):
        max_dest = 0
    one = one_per_destination(ctx)
    busy = circuit.busy_destinations(ctx) if one else []
    words = [str(a).lower() for a in args]
    for i, w in enumerate(words):
        if w.isdigit() and (i == 0 or words[i - 1] not in ("dest", "max")):
            capacity, max_box, ship = int(w), None, ""
        elif w == "dest" and i + 1 < len(words) and words[i + 1].isdigit():
            max_dest = int(words[i + 1])
        elif w == "max" and i + 1 < len(words) and words[i + 1].isdigit():
            max_count = int(words[i + 1])
    forced, excluded = board.pins(now)
    out = {"lot": None, "capacity": capacity, "max_box": max_box, "ship": ship, "max_dest": max_dest,
           "one_per_dest": one, "busy": busy, "forced": forced, "excluded": excluded, "error": ""}
    if not items:
        out["error"] = ("Aucune offre lue : lance le mode scan (bouton Scan Mis.) et ouvre les offres "
                        "dans Contrats (onglet OFFERS).")
    elif not capacity:
        out["error"] = ("Soute inconnue : choisis ton vaisseau (V: en bas) ou donne les SCU : "
                        "/mission offres lot 96")
    else:
        out["lot"] = best_lot(items, capacity, max_count, max_box, max_dest or None, forced, excluded,
                              one_per_destination=one, busy=busy)
    return out


def one_per_destination(ctx) -> bool:
    """Réglage `[contracts] lot_one_per_destination` (on par défaut)."""
    v = str((ctx.cfg.get("contracts") or {}).get("lot_one_per_destination", "on")).strip().lower()
    return v not in ("off", "0", "false", "non", "no")


def _cmd_offers_lot(args: list[str], ctx) -> None:
    """/mission offres lot [scu] [dest N] — offres qui rapportent le plus en tenant dans la soute,
    N lieux de livraison distincts au plus (`[contracts] lot_destinations` par défaut, 0 = sans limite)."""
    from rich.table import Table

    res = lot_for(ctx, args)
    if res["error"]:
        print_warn(res["error"])
        return
    lot, capacity, max_box, ship, max_dest = (res[k] for k in ("lot", "capacity", "max_box", "ship", "max_dest"))
    fmt = lambda n: f"{n:,}".replace(",", " ")
    where = f"{ship} — " if ship else ""
    console.print(f"[bold]Meilleur lot[/bold] [{C.DIM}]({where}soute {capacity} SCU"
                  + (f", caisses ≤ {max_box} SCU" if max_box else "")
                  + (f", {max_dest} destination(s) au plus" if max_dest else ", destinations sans limite")
                  + (", un contrat par destination" if res["one_per_dest"] else "")
                  + f")[/{C.DIM}]")
    if not lot.items:
        print_warn("Aucune offre ne tient dans la soute.")
    else:
        t = Table(show_header=True, header_style="bold", box=None, padding=(0, 1))
        for col, just in (("Contrat", "left"), ("Montant", "right"), ("SCU", "right"),
                          ("aUEC/SCU", "right"), ("Caisse", "right"), ("Collecte → livraisons", "left")):
            t.add_column(col, justify=just)
        for it in lot.items:
            scu = f"{it.scu}" if it.exact else f"≤ {it.scu}"
            route = (", ".join(it.pickups) or "?") + " → " + (", ".join(it.drops) or "?")
            title = it.title + (" 📌" if it.key in res["forced"] else "")
            t.add_row(title, fmt(it.reward), scu, fmt(round(it.per_scu)),
                      str(it.container or ""), route if (it.pickups or it.drops) else f"[{C.DIM}]détail non lu[/{C.DIM}]")
        console.print(t)
        free = capacity - lot.scu
        console.print(f"[{C.PROFIT}]Total : {fmt(lot.reward)} aUEC[/{C.PROFIT}] pour "
                      f"{'≤ ' if lot.estimated else ''}{lot.scu} SCU sur {capacity} "
                      f"({len(lot.items)} contrat(s), {free} SCU libres)")
        dests = lot.destinations
        console.print(f"Destinations : {len(dests)} — {', '.join(dests)}")
        if len(lot.pickups) > 1:
            console.print(f"[{C.DIM}]Collectes : {', '.join(lot.pickups)}[/{C.DIM}]")
        if lot.estimated:
            console.print(f"[{C.DIM}]≤ : SCU estimés au plus haut (catalogue) — clique l'offre en jeu pour "
                          f"lire sa cargaison exacte.[/{C.DIM}]")
        if res["one_per_dest"]:
            console.print(f"[{C.DIM}]Un contrat par destination : contourne le bug 5.0 de l'ascenseur de fret "
                          f"(STARC-226529) — /config contracts.lot_one_per_destination off pour l'enlever[/{C.DIM}]")
        if res["forced"]:
            console.print(f"[{C.DIM}]📌 gardée par toi (/mission offres auto N pour rendre le choix au calcul)[/{C.DIM}]")
    if lot.left_out:
        console.print(f"[{C.DIM}]Écartées :[/{C.DIM}]")
        for it, why in lot.left_out:
            console.print(f"[{C.DIM}]  · {it.title} ({fmt(it.reward) if it.reward else '?'}) — {why}[/{C.DIM}]")


_PIN_WORDS = {"garder": "in", "keep": "in", "exclure": "out", "exclude": "out", "auto": ""}


def _cmd_offers_pin(word: str, args: list[str], ctx) -> None:
    """/mission offres garder|exclure|auto <N…> — offre gardée dans le meilleur lot, exclue, ou
    rendue au calcul (numéros du tableau des offres)."""
    import time as _time
    from uexinfo.cli import circuit
    board = circuit.board(ctx)
    rows = board.ordered(_time.time(), *player_places(ctx))
    nums = _parse_selection(",".join(args), len(rows)) if args else []
    if not nums:
        print_warn(f"Numéro de l'offre (colonne N° du tableau) : /mission offres {word} 3")
        return
    pin = _PIN_WORDS[word]
    done = []
    for i in nums:
        o = rows[i]
        if o.mission_id:
            print_warn(f"Offre {i + 1} ({o.title}) déjà prise : hors du lot")
            continue
        o.pin = pin
        done.append(f"{i + 1} {o.title}")
    board.save()
    if done:
        what = {"in": "gardée(s) dans le lot", "out": "exclue(s) du lot", "": "rendue(s) au calcul"}[pin]
        print_ok(f"Offre(s) {what} : " + " · ".join(done))
    send = getattr(ctx, "_overlay_send_fn", None)
    if send is not None:
        send({"type": "offers", "html": board.html(_time.time(), *player_places(ctx))})


def _cmd_offers_take(args: list[str], ctx) -> None:
    """/mission offres prendre <N…> — contrats acceptés en jeu (numéros du tableau) → chemin."""
    import time as _time
    from uexinfo.cli import circuit
    board = circuit.board(ctx)
    rows = board.ordered(_time.time(), *player_places(ctx))
    nums = _parse_selection(",".join(args), len(rows)) if args else []
    if not nums:
        print_warn("Numéro de l'offre prise (colonne N° du tableau) : /mission offres prendre 3")
        return
    for i in nums:
        o = rows[i]
        if o.mission_id:
            print_warn(f"Offre {i + 1} ({o.title}) déjà prise : mission #{o.mission_id}")
            continue
        m, left = circuit.take_offer(ctx, o)
        print_ok(f"Contrat pris : {o.title} → mission #{m.id}, ajoutée au chemin"
                 + ("" if o.legs else " (détail non lu : livraisons inconnues)"))
        if left:
            print_warn(f"Lieux à préciser : {', '.join(left)}  (/mission lieux)")
    send = getattr(ctx, "_overlay_send_fn", None)
    if send is not None:
        send({"type": "offers", "html": board.html(_time.time(), *player_places(ctx))})
    console.print(f"[{C.DIM}]Chemin : /mission route[/{C.DIM}]")


def _cmd_taken(ctx) -> None:
    """/mission pris — contrats du chemin (voyage actif) et leur avancement."""
    from uexinfo.cli import circuit
    v = circuit.circuit_voyage(ctx)
    missions = circuit._circuit_missions(ctx, v)
    if not missions:
        print_warn("Aucun contrat pris : bouton « Pris » du tableau des offres, ou prends-le en jeu "
                   "(Game.log suivi).")
        return
    state = {None: "à charger", "picked": "à bord", "delivered": "livré"}
    console.print(f"[bold]Contrats pris[/bold] [{C.DIM}]— voyage {v.name}[/{C.DIM}]")
    for m in missions:
        reward = f"{m.reward_uec:,}".replace(",", " ")
        console.print(f"  #{m.id} {m.name}  [{C.DIM}]{reward} aUEC[/{C.DIM}]")
        refs = m.place_refs()
        for o in m.objectives:
            src = place_link(o.source, refs.get(o.source)) if o.source else "?"
            dst = place_link(o.destination, refs.get(o.destination)) if o.destination else "?"
            qty = f"{o.quantity_scu:g} SCU " if o.quantity_scu else ""
            console.print(f"     {qty}{o.commodity or ''} {src} → {dst}  "
                          f"[{C.DIM}]{state.get(o.progress, o.progress)}[/{C.DIM}]")
        if not m.objectives:
            console.print(f"     [{C.DIM}]livraisons inconnues (détail non lu)[/{C.DIM}]")


def _cmd_route(args: list[str], ctx) -> None:
    """/mission route [fin|libre|suivant] — chemin le plus rapide pour livrer les contrats pris."""
    from uexinfo.cli import circuit
    words = [a.lower() for a in args]
    if words and words[0] in ("aide", "help", "?"):
        from uexinfo.cli.commands.help import cmd_help
        cmd_help(["mission", "route"], ctx)
        return
    if "fin" in words or "dest" in words:
        ctx._route_end_dest = True
    elif "libre" in words:
        ctx._route_end_dest = False
    res = circuit.compute(ctx)
    if res is None:
        print_warn("Pas de chemin : aucun voyage actif (prends un contrat : bouton « Pris » du "
                   "tableau des offres) ou réseau de transport indisponible.")
        return
    route = res["route"]
    if "suivant" in words or "next" in words:
        if not route.stops:
            print_warn("Chemin terminé : plus rien à charger ni à livrer.")
            return
        s0 = route.stops[0]
        circuit.advance(ctx, s0, res["missions"])
        print_ok(f"Arrêt fait à {s0.node} : {circuit.stop_summary(s0)}.")
        res = circuit.compute(ctx)
        route = res["route"]
    _print_route(res, ctx)


def _print_route(res, ctx) -> None:
    """Tableau du chemin dans la console : arrêts, vol, livraisons, chargements, soute."""
    from uexinfo.cli import circuit
    from uexinfo.names.places import node_ref
    from uexinfo.rules.route_plan import fmt_duration
    route, hold = res["route"], res["capacity"]
    link = lambda n: place_link(n, node_ref(n)) if n else "?"
    console.print(
        f"[bold]Chemin[/bold] [{C.DIM}]— {res['voyage'].name}"
        + (f" · {res['ship']} {hold} SCU" if hold else " · soute inconnue (V: en bas)")
        + " · départ " + (link(res["start"]) if res["start"] else "au premier arrêt (/go pour ta position)")
        + (f" · fin {link(route.end)}" if route.end else "") + f"[/{C.DIM}]")
    letters = circuit.letters(route)
    if not route.stops:
        print_warn("Rien à livrer : contrats sans livraison connue, ou déjà livrés.")
    else:
        t = Table(show_header=True, header_style="bold", box=None, padding=(0, 1))
        for col, just in (("Ét.", "right"), ("Lieu", "left"), ("Vol", "right"), ("Livrer", "left"),
                          ("Charger", "left"), ("Soute", "right"), ("Arrêt", "right")):
            t.add_column(col, justify=just)
        def fmt(legs):
            """« 24 Gold (A), 24 Iron (B) » : un contrat et une marchandise par entrée."""
            total: dict = {}
            for l in legs:
                k = (letters[l.key[0]], l.commodity or "SCU")
                total[k] = total.get(k, 0) + l.scu
            return ", ".join(f"{v:g} {c} ({k})" for (k, c), v in total.items()) or "—"
        for i, st in enumerate(route.stops, 1):
            if i == 1 and not res["start"]:
                fly = "—"
            elif st.travel_s is None:
                fly = f"[{C.WARNING}]? ⚠[/{C.WARNING}]"
            elif st.distance_gm:
                fly = f"{st.distance_gm:.0f} Gm · {fmt_duration(st.travel_s)}"
            else:
                fly = "sur place"
            cargo = f"{st.cargo_after:g}" + (f"/{hold}" if hold else "")
            t.add_row(str(i), link(st.node), fly, fmt(st.unload), fmt(st.load), cargo, fmt_duration(st.handle_s))
        console.print(t)
        for i, st in enumerate(route.stops, 1):
            order = st.load_order(route.stops)
            if len({l.key[0] for l in order}) > 1:
                console.print(f"[{C.DIM}]  Ét. {i}, charger dans l'ordre : "
                              + ", ".join(f"{letters[l.key[0]]} {l.scu:g}" for l in order)
                              + " (ce qui est livré en dernier d'abord)[/{C.DIM}]")
        console.print(f"[{C.DIM}]" + " · ".join(f"{k} = {res['missions'][mid].name}"
                                               for mid, k in letters.items() if mid in res["missions"])
                      + f"[/{C.DIM}]")
        console.print(f"[{C.PROFIT}]{circuit.total_text(res)}[/{C.PROFIT}]")
        if route.unknown:
            print_warn("Trajet sans distance connue (⚠) : compté 30 min.")
        if not route.exhaustive:
            console.print(f"[{C.DIM}]Beaucoup de livraisons : chemin approché (le meilleur trouvé).[/{C.DIM}]")
    for l, why in route.left_out:
        console.print(f"[{C.DIM}]  · écartée : {l.label} {l.scu:g} SCU — {why}[/{C.DIM}]")
    for m, o, why in res["skipped"]:
        console.print(f"[{C.DIM}]  · écartée : #{m.id} {m.name} ({o.destination or '?'}) — {why}"
                      + (" (/mission lieux)" if "préciser" in why else "") + f"[/{C.DIM}]")
    console.print(f"[{C.DIM}]Arrêt fait : /mission route suivant (ou tout seul à l'arrivée, Game.log) · "
                  f"finir à la destination : /mission route fin · contrats : /mission pris[/{C.DIM}]")


def _cmd_offers(args: list[str], ctx) -> None:
    """/mission offres [on|off|today|all|maj] — mode scan des offres, ou contrats vus dans les captures."""
    from datetime import datetime
    from uexinfo.cache import contract_catalog as cc

    if args and args[0].lower() in ("on", "off", "scan", "etat", "état"):
        control = getattr(ctx, "offers_scan", None)
        if control is None:
            print_warn("Mode scan des offres disponible seulement dans l'overlay.")
            return
        word = args[0].lower()
        print_ok(control(True if word in ("on", "scan") else False if word == "off" else None))
        return

    if args and args[0].lower() in ("aide", "help", "?"):
        from uexinfo.cli.commands.help import cmd_help
        cmd_help(["mission", "offres"], ctx)
        return

    if args and args[0].lower() in ("lot", "best"):
        _cmd_offers_lot(args[1:], ctx)
        return

    if args and args[0].lower() in ("prendre", "pris", "take"):
        _cmd_offers_take(args[1:], ctx)
        return

    if args and args[0].lower() in _PIN_WORDS:
        _cmd_offers_pin(args[0].lower(), args[1:], ctx)
        return

    if args and args[0].lower() in ("vider", "clear"):
        board = getattr(ctx, "offers_board", None)
        n = board.clear() if board is not None else 0
        if board is not None:
            board.save()
        print_ok(f"Tableau des offres vidé ({n} offre(s) retirée(s)).")
        return

    if args and args[0].lower() in ("maj", "update"):
        try:
            path = cc.download_scmdb()
        except Exception as e:
            print_error(f"Téléchargement scmdb impossible : {e}")
            return
        print_ok(f"Données de contrats à jour : {path.name}")
        console.print(f"[{C.DIM}]{cc.SCMDB_CREDIT}[/{C.DIM}]")
        return

    board = getattr(ctx, "offers_board", None)
    if (not args or args[0].lower() in ("voir", "show", "tableau")) and board is not None and board.offers:
        # offres lues par le mode scan (gardées en mémoire, même mode arrêté) ; les anciennes
        # captures d'écran : /mission offres captures
        import time as _time
        send = getattr(ctx, "_overlay_send_fn", None)
        rows = board.rows(_time.time())
        if send is not None:
            send({"type": "offers", "html": board.html(_time.time(), *player_places(ctx))})
        print_ok(f"{len(rows)} offre(s) lue(s) par le mode scan — Meilleur lot : /mission offres lot · "
                 "anciennes captures : /mission offres captures")
        return
    if args and args[0].lower() in ("captures", "voir", "show", "tableau"):
        args = args[1:]

    try:
        db = _screenshot_db(ctx)
    except Exception as e:
        print_error(f"Impossible d'accéder à la base screenshots : {e}")
        return
    since, label = _scope(args, ctx)
    entries = db.missions(since=since)
    if not entries:
        print_warn(f"Aucune capture de contrats ({label})")
        console.print(f"[{C.DIM}]Ouvre Contrats dans le mobiGlas et fais une capture de la liste (Impr. écran).[/{C.DIM}]")
        return

    catalog = cc.load_catalog(ctx.cfg)
    if catalog is None:
        print_warn("Aucun catalogue de contrats : /mission offres maj (scmdb.net) "
                   "ou /config gamelog.install_path_live <dossier LIVE> (global.ini du jeu)")
        return

    seen: dict[tuple, tuple] = {}            # contrat (+ récompense) → (résultat, heure de capture)
    for e in entries:
        for r in catalog.recognize(_entry_cards(e), system=player_system(ctx)):
            key = (r.contract.debug_name or r.contract.title, r.reward) if r.recognized else ("?", r.card.title)
            seen[key] = (r, e.file_mtime)

    rows = sorted(seen.values(), key=lambda rt: (not rt[0].recognized, -(rt[0].xp or 0)))
    section(f"Offres de contrats — {len(rows)} ({label}, {len(entries)} capture(s))")
    t = Table(box=None, pad_edge=False, show_header=True, header_style=f"bold {C.LABEL}")
    for col, just in (("Contrat", "left"), ("Catégorie", "left"), ("Points", "right"),
                      ("Récompense", "right"), ("Vu à", "right")):
        t.add_column(col, justify=just)
    split_seen = False
    for r, ts in rows:
        c = r.contract if r.recognized else None
        title = c.title if c else f"[{C.DIM}]{r.card.title}  (non reconnu)[/{C.DIM}]"
        pts = f"{r.xp}" if r.xp else "—"
        if c and c.split_party:
            pts += " ✂"
            split_seen = True
        rw = f"¤ {r.reward:,}".replace(",", " ") if r.reward else "—"
        if r.reward_from_catalog and r.reward:
            rw += "*"
        when = datetime.fromtimestamp(ts)
        t.add_row(title, c.category if c else "", pts, rw,
                  when.strftime("%H:%M" if when.date() == datetime.now().date() else "%d/%m %H:%M"))
    console.print(t)
    if split_seen:
        console.print(f"  [{C.DIM}]✂ points divisés entre les membres du groupe : à faire en solo pour les points[/{C.DIM}]")
    if any(r.reward_from_catalog for r, _ in rows):
        console.print(f"  [{C.DIM}]* récompense non lue à l'écran : valeur du catalogue[/{C.DIM}]")
    if catalog.source == "scmdb":
        console.print(f"  [{C.DIM}]{cc.SCMDB_CREDIT}[/{C.DIM}]")
    else:
        console.print(f"  [{C.DIM}]Catalogue : titres du global.ini du jeu (sans catégories ni récompenses) — "
                      f"/mission offres maj pour les données scmdb.net[/{C.DIM}]")


def _show_help() -> None:
    """Affiche l'aide de /mission."""
    section("Aide — /mission")
    lines = [
        ("list",             "Liste le catalogue de missions"),
        ("view [id]",        "Détail + distances croisées d'une mission"),
        ("add",              "Depuis le dernier scan (/scan d'abord)"),
        ("add <fichier>",    "Scanne directement un screenshot de contrat"),
        ("add <nom> ...",    "Saisie manuelle (voir ci-dessous)"),
        ("edit <id>",        "Modifie une mission existante"),
        ("remove <id|a-b>",  "Supprime une mission ou un intervalle (ex: 5-23)"),
        ("+ <id>",           "Ajoute la mission au voyage actif"),
        ("lieux [id]",       "Fait préciser les lieux non reconnus (« ? » dans les listes)"),
        ("scan",             "Liste les missions des screenshots récents (DB OCR)"),
        ("scan all",         "Toute la base de screenshots"),
        ("scan today",       "Captures d'aujourd'hui"),
        ("scan terminal",    "Terminaux scannés"),
        ("offres",           "Tableau des offres lues par le mode scan (aide : /mission offres aide)"),
        ("offres on|off",    "Mode scan : uexinfo lit les offres à chaque clic dans l'écran Contrats"),
        ("offres lot [scu] [dest N]", "Meilleur lot d'offres lues pour la soute (vaisseau actif ou scu donnés), N destinations au plus"),
        ("offres vider",     "Vide le tableau des offres lues"),
        ("offres captures",  "Contrats lus dans les anciennes captures (today|all : journée / toute la base)"),
        ("offres maj",       "Télécharge les données de contrats scmdb.net (une fois par version du jeu)"),
        ("offres prendre N", "Contrat n° N accepté en jeu → chemin (bouton « Pris »)"),
        ("route [suivant|fin]", "Chemin le plus rapide pour livrer les contrats pris (aide : /help mission route)"),
        ("pris",             "Contrats pris et leur avancement"),
        ("fenetre [offres|lot|chemin|fermer]", "Fenêtre Contrats séparée : offres, meilleur lot, chemin"),
        ("offres garder|exclure|auto N", "Offre n° N gardée dans le meilleur lot, exclue, ou rendue au calcul"),
    ]
    for cmd, desc in lines:
        console.print(f"  [bold {C.LABEL}]/mission {cmd:<20}[/bold {C.LABEL}]  [{C.DIM}]{desc}[/{C.DIM}]")
    console.print()
    _show_add_help()
    console.print(f"  [{C.DIM}]Pour planifier un trajet, utilisez /voyage[/{C.DIM}]")


def _show_add_help() -> None:
    """Affiche la syntaxe de la saisie manuelle de /mission add."""
    console.print(f"  [{C.DIM}]Syntaxe add manuelle :[/{C.DIM}]")
    console.print(f"  [bold {C.LABEL}]/mission add <nom> reward:<aUEC>[/bold {C.LABEL}]")
    console.print(f"  [bold {C.LABEL}]    [obj:<commodité> from:<source> to:<dest> scu:<n> [tdd|shop|delay:<r>]]+[/bold {C.LABEL}]")
    console.print()
    console.print(f"  [{C.DIM}]Exemple :[/{C.DIM}]")
    console.print(
        f"  [{C.LABEL}]/mission add \"Livraison Quant\" reward:50000 "
        f"obj:Quantainium from:HUR-L2 to:GrimHEX scu:12 tdd[/{C.LABEL}]"
    )
    console.print()
    console.print(f"  [{C.DIM}]time_cost : tdd = TDD requis · shop = achat boutique · delay:<raison> = libre[/{C.DIM}]")
    console.print(f"  [{C.DIM}]Synergies : ⊙ même départ · ⊕ même arrivée · ⇄ mission relais[/{C.DIM}]")
