"""Fenêtre « Contrats » : état envoyé à la page `static/contracts.html` (message `contracts`).

Trois onglets, tirés des mêmes calculs que les commandes :
- **Offres** : tableau des offres lues par le mode scan (`OffersBoard.ordered`, mêmes numéros que
  `/mission offres prendre N`), marques ★ ⚑, choix du joueur pour le lot (`pin`) ;
- **Lot** : meilleur lot pour la soute (`mission.lot_for`, comme `/mission offres lot`) ;
- **Chemin** : chemin des contrats pris (`circuit.compute`, comme `/mission route`).

La page n'exécute rien elle-même : chaque clic devient une commande (`COMMAND_RE`), passée par la
fenêtre principale, notée au journal et visible dans la sortie.
"""
from __future__ import annotations

import re

# Commandes que la fenêtre Contrats peut faire exécuter (tout le reste est refusé)
COMMAND_RE = re.compile(
    r"^/(mission (offres( (on|off|vider|lot( dest \d+)?|prendre \d+|garder \d+|exclure \d+|auto \d+))?"
    r"|route( (suivant|fin|libre))?|pris|fenetre)"
    r'|ship set "[^"\r\n]+"'
    r"|config contracts\.lot_destinations \d+"
    r"|config contracts\.lot_one_per_destination (on|off))$")


def allowed(cmd: str) -> bool:
    """Vrai si la fenêtre Contrats a le droit de faire exécuter `cmd`."""
    return bool(COMMAND_RE.match((cmd or "").strip()))


def _offers(board, now: float, here: str, there: str, lot) -> list[dict]:
    """Lignes de l'onglet Offres, dans l'ordre et avec les numéros du tableau des offres."""
    from uexinfo.ocr.contract_watch import _offer_marks
    in_lot = {it.key for it in lot.items} if lot else set()
    why = {it.key: w for it, w in lot.left_out} if lot else {}
    out = []
    for num, o in enumerate(board.ordered(now, here, there), 1):
        at_here, to_there = _offer_marks(o, here, there)
        scu = o.scu or o.scu_max or o.scu_min or 0
        out.append({
            "num": num, "title": o.title, "reward": o.reward or 0, "scu": o.scu_text, "scu_n": scu,
            "exact": bool(o.scu), "per_scu": round(o.reward / scu) if o.reward and scu else 0,
            "container": o.container or 0, "rank": o.rank, "xp": o.xp or 0, "bp": bool(o.blueprint),
            "recognized": bool(o.recognized), "expires_at": o.expires_at or 0,
            "here": at_here, "there": to_there, "taken": o.mission_id or 0, "pin": o.pin or "",
            "in_lot": o.key in in_lot, "why": why.get(o.key, ""),
            "objectives": list(o.objectives), "dests": len(o.drops),
        })
    return out


def _lot(res: dict, nums: dict) -> dict:
    """Onglet Lot : résumé du meilleur lot (`mission.lot_for`)."""
    lot = res["lot"]
    out = {"error": res["error"], "capacity": res["capacity"], "ship": res["ship"],
           "max_box": res["max_box"] or 0, "max_dest": res["max_dest"],
           "one_per_dest": bool(res.get("one_per_dest"))}
    if lot is None:
        return out
    out.update({
        "reward": lot.reward, "scu": lot.scu, "estimated": lot.estimated,
        "destinations": lot.destinations, "pickups": lot.pickups,
        "items": [{"num": nums.get(it.key, 0), "title": it.title, "reward": it.reward,
                   "scu": it.scu or 0, "exact": it.exact, "per_scu": round(it.per_scu),
                   "container": it.container or 0, "pickups": list(it.pickups), "drops": list(it.drops),
                   "kept": it.key in res["forced"]} for it in lot.items],
        "left_out": [{"num": nums.get(it.key, 0), "title": it.title, "reward": it.reward, "why": w}
                     for it, w in lot.left_out],
    })
    return out


def _route(ctx) -> dict | None:
    """Onglet Chemin : arrêts du chemin des contrats pris (`circuit.compute`) ; None sans voyage."""
    from uexinfo.cli import circuit
    from uexinfo.rules.route_plan import fmt_duration
    res = circuit.compute(ctx)
    if res is None:
        return None
    route, hold = res["route"], res["capacity"]
    letters = circuit.letters(route)

    def legs(ls) -> str:
        """« 24 Gold (A), 24 Iron (B) »."""
        total: dict = {}
        for l in ls:
            k = (letters.get(l.key[0], "?"), l.commodity or "SCU")
            total[k] = total.get(k, 0) + l.scu
        return ", ".join(f"{v:g} {c} ({k})" for (k, c), v in total.items())

    stops = []
    for i, st in enumerate(route.stops, 1):
        if i == 1 and not res["start"]:
            fly = "—"
        elif st.travel_s is None:
            fly = "? ⚠"
        elif st.distance_gm:
            fly = f"{st.distance_gm:.0f} Gm · {fmt_duration(st.travel_s)}"
        else:
            fly = "sur place"
        order = st.load_order(route.stops)
        stops.append({
            "n": i, "node": st.node, "fly": fly, "unload": legs(st.unload), "load": legs(st.load),
            "cargo": f"{st.cargo_after:g}" + (f"/{hold}" if hold else ""),
            "handle": fmt_duration(st.handle_s),
            "order": (", ".join(f"{letters.get(l.key[0], '?')} {l.scu:g}" for l in order)
                      if len({l.key[0] for l in order}) > 1 else ""),
        })
    state = {None: "à charger", "picked": "à bord", "delivered": "livré"}
    taken = []
    for mid, m in res["missions"].items():
        taken.append({"id": mid, "letter": letters.get(mid, ""), "name": m.name, "reward": m.reward_uec,
                      "objectives": [{"text": (f"{o.quantity_scu:g} SCU " if o.quantity_scu else "")
                                      + f"{o.commodity or ''} {o.source or '?'} → {o.destination or '?'}",
                                      "state": state.get(o.progress, o.progress or "")}
                                     for o in m.objectives]})
    notes = [f"écartée : {l.label} {l.scu:g} SCU — {why}" for l, why in route.left_out]
    notes += [f"écartée : #{m.id} {m.name} ({o.destination or '?'}) — {why}"
              + (" (/mission lieux)" if "préciser" in why else "") for m, o, why in res["skipped"]]
    if route.unknown:
        notes.append("Trajet sans distance connue (⚠) : compté 30 min.")
    if not route.exhaustive:
        notes.append("Beaucoup de livraisons : chemin approché (le meilleur trouvé).")
    return {
        "voyage": res["voyage"].name, "start": res["start"] or "", "end": route.end or "",
        "end_at_dest": bool(getattr(ctx, "_route_end_dest", False)),
        "ship": res["ship"], "capacity": hold, "stops": stops,
        "total": circuit.total_text(res) if route.stops else "", "taken": taken, "notes": notes,
    }


def state(ctx, now: float, scan_on: bool = False) -> dict:
    """Message `contracts` complet pour la page de la fenêtre Contrats."""
    from uexinfo.cli import circuit
    from uexinfo.cli.commands.mission import lot_for
    from uexinfo.cli.places import player_places
    board = circuit.board(ctx)
    here, there = player_places(ctx)
    res = lot_for(ctx)
    offers = _offers(board, now, here, there, res["lot"])
    nums = {o.key: i for i, o in enumerate(board.ordered(now, here, there), 1)}
    try:
        route = _route(ctx)
    except Exception as e:                       # chemin indisponible : les offres restent utiles
        route = {"error": f"chemin indisponible : {e}"}
    p = ctx.player
    return {
        "type": "contracts", "now": now, "scan": bool(scan_on), "here": here, "there": there,
        "fleet": [s.name for s in getattr(p, "ships", []) or []], "ship": p.active_ship or "",
        "offers": offers, "lot": _lot(res, nums), "route": route,
    }
