"""Reconnaissance des événements de Game.log — pur, sans I/O.

Chaque reconnaisseur a un pré-filtre par sous-chaîne (rapide) puis une regex.
Formats et niveau de confiance : docs/ai/GAMELOG_SPEC.md (V = vérifié, S = à confirmer).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Iterable

from uexinfo.gamelog import parser as _verified   # regex vérifiées sur un vrai log
from uexinfo.gamelog.lines import LogLine, is_spam, parse_line


@dataclass
class GameEvent:
    """Un événement reconnu dans une ligne de Game.log.

    `kind` : type (login, spawn, qt_target…) ; `data` : champs extraits ;
    `raw` : ligne d'origine.
    """
    kind: str
    ts: datetime | None
    summary: str                     # phrase lisible (fr)
    data: dict = field(default_factory=dict)
    verified: bool = False           # format confirmé sur un vrai Game.log de l'utilisateur
    raw: str = ""


@dataclass(frozen=True)
class Recognizer:
    """Règle de reconnaissance d'un type d'événement.

    `marker` filtre vite les lignes candidates, `regex` extrait les champs, `build`
    fabrique le résumé et les données. `verified` : format confirmé sur un vrai Game.log.
    """
    kind: str
    marker: str | tuple[str, ...]    # pré-filtre : une sous-chaîne ou plusieurs variantes
    regex: re.Pattern
    build: Callable[[re.Match], tuple[str, dict]]
    verified: bool = False
    strict: bool = True              # marqueur présent ⇒ la regex doit réussir (sinon : format changé ?)

    def seen(self, raw: str) -> bool:
        """Vrai si la ligne contient l'un des marqueurs (filtre rapide avant la regex)."""
        markers = (self.marker,) if isinstance(self.marker, str) else self.marker
        return any(m in raw for m in markers)


def _vehicle_model(code: str) -> str:
    """'DRAK_Cutlass_Black_200000002998' → 'DRAK Cutlass Black' (id numérique retiré)."""
    parts = code.split("_")
    if parts and parts[-1].isdigit():
        parts = parts[:-1]
    return " ".join(parts)


# Segment « | MODELE_id[id] | » des lignes de navigation (vérifié 4.10) — cherché à part,
# pour que l'absence ou le déplacement du segment ne fasse pas échouer l'événement.
_RE_VEH_SEGMENT = re.compile(r"\|\s*(?P<veh>[A-Za-z][A-Za-z0-9_]*?)\[\d+\]\s*\|")


def _vehicle_in(raw: str) -> dict:
    """Modèle de vaisseau lu dans le segment « | MODELE_id[id] | » de la ligne, ou {} s'il est absent."""
    m = _RE_VEH_SEGMENT.search(raw)
    return {"vehicle": _vehicle_model(m["veh"])} if m else {}


def _num(text: str) -> float:
    """Nombre lu dans le texte, 0.0 s'il n'est pas lisible."""
    try:
        return float(text)
    except ValueError:
        return 0.0


def _qty(text: str) -> dict:
    """'100 cSCU' → {qty: 100, unit: 'cSCU', scu: 1.0} ; '100' → unité inconnue."""
    m = re.match(r"\s*([\d.]+)\s*(\S*)", text or "")
    if not m:
        return {"qty_raw": text}
    q, unit = _num(m.group(1)), m.group(2)
    out = {"qty": q, "unit": unit or "?"}
    if unit.lower() == "cscu":
        out["scu"] = q / 100
    elif unit.lower() == "scu":
        out["scu"] = q
    return out


def _clean_notification(text: str) -> str:
    """Texte de notification HUD sans balises (`<EM4>625 exp.</EM4>`) ni « : » final."""
    text = re.sub(r"</?EM\d>", "", text)
    return re.sub(r"\s+", " ", text).strip().rstrip(":").strip()


_RE_MISSION_ID = re.compile(r"MissionId: \[(?P<id>[0-9a-fA-F-]+)\]")


def _mission_id(raw: str) -> dict:
    """Identifiant du contrat en fin de notification (« MissionId: [uuid] »), ou {} (absent ou nul)."""
    m = _RE_MISSION_ID.search(raw)
    return {"mission_id": m["id"]} if m and m["id"].strip("0-") else {}


def _fields(msg: str) -> dict:
    """Champs `cle[valeur]` d'une ligne → dict."""
    return {k: v for k, v in re.findall(r"(\w+)\[([^\]]*)\]", msg)}


def _trade(kind_fr: str):
    """Fabrique la fonction `build` des achats ou ventes en boutique ; `kind_fr` : « Achat de » ou « Vente de »."""
    def build(m: re.Match) -> tuple[str, dict]:
        """Résumé lisible et données (boutique, prix, quantité) d'une ligne d'achat ou de vente."""
        f = _fields(m.string)
        # Achat : price[…] ; vente : amount[…] (vérifié 4.10, 2026-10-31)
        d = {"shop": f.get("shopName", ""), "price": _num(f.get("price") or f.get("amount") or "0"),
             "resource_guid": f.get("resourceGUID", ""), **_qty(f.get("quantity", ""))}
        q = f"{d['scu']:g} SCU" if "scu" in d else f.get("quantity", "?")
        return f"{kind_fr} {q} au shop {d['shop']} pour {d['price']:,.0f} aUEC".replace(",", " "), d
    return build


RECOGNIZERS: tuple[Recognizer, ...] = (
    # ── Vérifiés (regex de uexinfo.gamelog.parser) ───────────────────────────
    Recognizer("login", "AccountLoginCharacterStatus_Character", _verified.RE_LOGIN,
               lambda m: (f"Connexion de {m['name']}", {"name": m["name"]}), True),
    Recognizer("spawn", "OnClientSpawned", _verified.RE_SPAWN,
               lambda m: ("Apparition en jeu", {}), True),
    Recognizer("shard", "<Join PU>", _verified.RE_JOIN_PU,
               lambda m: (f"Shard {m['shard']}", {"shard": m["shard"]}), True),
    Recognizer("location", "Projected Start Location", _verified.RE_ROUTE_START,
               lambda m: (f"Position (départ de route QT) : {m['loc'].strip()}", {"loc": m["loc"].strip()}), True),
    Recognizer("routing_names", "routing from", _verified.RE_ROUTING_NAMES,
               lambda m: (f"Route QT {m['origin'].strip()} → {m['dest'].strip()}",
                          {"origin": m["origin"].strip(), "dest": m["dest"].strip()}), True),
    Recognizer("docking", "CDockingAnimatorComponent", _verified.RE_DOCKING,
               lambda m: ("Docking", {}), True),
    Recognizer("handle", "Legacy login response", re.compile(r"Handle\[(?P<name>[^\]]+)\]"),
               lambda m: (f"Pseudo : {m['name']}", {"name": m["name"]}), True),
    # En-tête du fichier (vérifié 4.10) : version de l'exécutable et environnement.
    Recognizer("game_version", "FileVersion:", re.compile(r"FileVersion:\s*(?P<v>\d+(?:\.\d+)+)"),
               lambda m: (f"Version du jeu : {m['v']}", {"version": m["v"]}), True),
    Recognizer("build", "BackupNameAttachment", re.compile(r"Build\((?P<b>\d+)\)"),
               lambda m: (f"Build {m['b']}", {"build": m["b"]}), True),
    Recognizer("environment", "Environment:", re.compile(r"\]\s*Environment:\s*(?P<env>\w+)"),
               lambda m: (f"Environnement : {m['env']}", {"env": m["env"]}), True),
    Recognizer("ship_leave", "ClearDriver",
               re.compile(r"releasing control token for '(?P<veh>[^']+)'"),
               lambda m: (f"Quitte les commandes de {_vehicle_model(m['veh'])}", {"vehicle": _vehicle_model(m["veh"])}), True),
    Recognizer("near_location", "RequestLocationInventory",
               re.compile(r"Location\[(?P<loc>[^\]]+)\]"),
               lambda m: (f"Lieu proche (inventaire) : {m['loc']}", {"loc_code": m["loc"]}), True),
    Recognizer("session_end", "<SystemQuit>", re.compile(r"<SystemQuit>"),
               lambda m: ("Fin de session", {}), True),
    # Zone d'un lieu (station, ville) : `Landing [a] -> [b]`, b ≠ 0 = entrée, b = 0 = sortie
    # (a garde le lieu quitté). Vérifié 4.10 (2026-10-22, 2026-10-31), voir GAMELOG_SPEC.md.
    Recognizer("place_zone", "<Update Inventory Location>",
               re.compile(r"Landing \[(?P<a>\d+)\] -> \[(?P<b>\d+)\]\. Location \[(?P<c>\d+)\] -> \[(?P<d>\d+)\]"),
               lambda m: (("Entrée dans la zone d'un lieu" if m["b"] != "0" else "Sortie de la zone d'un lieu"),
                          {"from": int(m["a"]), "to": int(m["b"])}), True),
    # Réponse du contrôle aérien : « Hangar Request Completed » (vérifié 2026-10-31, à l'arrivée
    # comme au départ) ; la forme pour un pad n'a pas encore été vue.
    Recognizer("landing_request", "Added notification",
               re.compile(r'Added notification "(?P<text>[^"]*\b(?:Hangar|Landing|Pad)\b[^"]*\bRequest[^"]*)"', re.I),
               lambda m: (lambda t: (f"Contrôle aérien : {t}",
                                     {"text": t, "hangar": "hangar" in t.lower()}))(_clean_notification(m["text"])),
               True, strict=False),
    # Ascenseur à vaisseau d'un hangar chargé : sa taille est celle du hangar attribué quand la ligne
    # précède de quelques secondes « Hangar Request Completed » (les hangars voisins se chargent aussi).
    Recognizer("ship_elevator", "LoadingPlatformManager_ShipElevator_Hangar",
               re.compile(r"Loading references for platform manager 'LoadingPlatformManager_ShipElevator_Hangar(?P<size>XL|Large|Medium|Small)"),
               lambda m: (f"Ascenseur de hangar ({m['size']})", {"size": m["size"]}), True, strict=False),
    Recognizer("qt_target", "as their destination",
               re.compile(r"selected point (?P<loc_id>\S+) as their destination"),
               lambda m: (lambda v: (f"Cible QT : {m['loc_id']}"
                                     + (f" (vaisseau {v['vehicle']})" if v else ""),
                                     {"loc_id": m["loc_id"], **v}))(_vehicle_in(m.string)), True),
    Recognizer("qt_arrived", ("Quantum Drive Arrived", "OnQuantumDriveArrived"),
               re.compile(r"arrived at final destination", re.I),
               lambda m: (lambda v: ("Arrivée du saut quantique"
                                     + (f" ({v['vehicle']})" if v else ""), v))(_vehicle_in(m.string)), True),
    # Retour au menu principal : au lancement du jeu et après une déconnexion. Le « Spawned! »
    # qui suit est l'apparition dans le menu, pas dans l'univers (vérifié 4.10, 2026-10-19).
    Recognizer("menu", "RequestFrontEnd] Started",
               re.compile(r'RequestFrontEndReason="(?P<reason>[^"]*)"'),
               lambda m: (f"Menu principal ({m['reason']})", {"reason": m["reason"]}), True),
    # Crash : 35 occurrences sur 317 Game.log, toujours « PlayerPilot: 1 » (vérifié 4.10).
    Recognizer("crash", "<FatalCollision>",
               re.compile(r"Fatal Collision occured for vehicle (?P<veh>[A-Za-z0-9_]+) \[.*?Zone: (?P<zone>[^,\]]+)"),
               lambda m: (f"Crash : {_vehicle_model(m['veh'])}",
                          {"vehicle": _vehicle_model(m["veh"]), "zone": m["zone"].strip(),
                           "player_pilot": "PlayerPilot: 1" in m.string}), True),
    # Mort dans un vaisseau détruit (seule forme de « [ActorState] Dead » vue sur 317 Game.log).
    Recognizer("player_dead", "<[ActorState] Dead>",
               re.compile(r"Actor '(?P<name>[^']+)'"),
               lambda m: (f"Mort de {m['name']}"
                          + (" (vaisseau détruit)" if "destroyed vehicle" in m.string else ""),
                          {"name": m["name"], "ship_destroyed": "destroyed vehicle" in m.string}), True),
    # Écran de chargement : toujours avant l'apparition à la connexion, jamais avant la
    # réapparition après une mort (9 morts vérifiées, 4.10, 15-28/10/2026).
    # Déconnexion : la raison (cause=30010 « Nub destroyed » et 30016 sont des sorties normales),
    # puis la fenêtre d'erreur, écrite seulement quand le jeu l'affiche (vérifié sur 340 Game.log).
    Recognizer("disconnect", "<Channel Process Disconnection>",
               re.compile(r'cause=(?P<cause>\d+) reason="(?P<reason>[^"]*)"'),
               lambda m: (f"Déconnexion (cause {m['cause']}) : {m['reason']}",
                          {"cause": int(m["cause"]), "reason": m["reason"]}), True),
    Recognizer("error_popup", "<Error Popup Opened>",
               re.compile(r"errorCode=(?P<code>\d+)"),
               lambda m: (f"Erreur {m['code']} affichée", {"code": int(m["code"])}), True),
    Recognizer("loading_screen", "CLoadingScreenComponent::Enter",
               re.compile(r"CLoadingScreenComponent::Enter"),
               lambda m: ("Écran de chargement", {}), True),
    # Équipement du joueur mis en récupération : une ligne par objet, on ne garde que le corps.
    # Écrit à la mise à terre comme à la mort ; la réapparition qui suit confirme la mort.
    Recognizer("down", "ItemRecoveryEntitlement]> Item 'body_",
               re.compile(r"Item 'body_"),
               lambda m: ("À terre ou mort (équipement mis en récupération)", {}), True),
    # ── À confirmer (formats relevés, voir GAMELOG_SPEC.md) ──────────────────
    Recognizer("system_change", "Changing Solar System",
               re.compile(r"changing system from (?P<a>\S+) to (?P<b>\S+)"),
               lambda m: (f"Changement de système : {m['a']} → {m['b']}", {"from": m["a"], "to": m["b"]})),
    Recognizer("ship_enter", "SetDriver",
               re.compile(r"requesting control token for '(?P<veh>[^']+)'"),
               lambda m: (f"Aux commandes de {_vehicle_model(m['veh'])}", {"vehicle": _vehicle_model(m["veh"]), "code": m["veh"]})),
    Recognizer("ship_spawn", "OnVehicleSpawned",
               re.compile(r"OnVehicleSpawned \d+ \((?P<veh>[^)]+)\) by player (?P<geid>\d+)"),
               lambda m: (f"Vaisseau sorti : {_vehicle_model(m['veh'])}", {"vehicle": _vehicle_model(m["veh"]), "geid": m["geid"]})),
    Recognizer("commodity_buy", "SendCommodityBuyRequest", re.compile(r"SendCommodityBuyRequest"),
               _trade("Achat de")),
    Recognizer("commodity_sell", "SendCommoditySellRequest", re.compile(r"SendCommoditySellRequest"),
               _trade("Vente de")),
    # Refus d'une demande d'achat ou de vente, écrit < 1 s après elle (vérifié 4.10, 2026-10-31) ;
    # sans cette ligne, la transaction a réussi.
    Recognizer("trade_refused", "Commodity Transaction Response Error",
               re.compile(r"result\[(?P<res>\w+)\] type\[(?P<type>\w+)\]"),
               lambda m: (f"Transaction refusée ({m['res']})",
                          {"result": m["res"], "selling": m["type"] == "Selling"}), True),
    # Argent reçu ou retiré, annoncé dans le HUD (vérifié 4.10) : « Awarded 50250 aUEC », « Fined 500 UEC ».
    Recognizer("reward", 'Added notification "Awarded',
               re.compile(r'"Awarded (?P<n>[\d,]+) a?UEC'),
               lambda m: (lambda n: (f"Récompense : {n:,} aUEC".replace(",", " "), {"amount": n}))(int(m["n"].replace(",", ""))),
               True),
    Recognizer("fine", 'Added notification "Fined',
               re.compile(r'"Fined (?P<n>[\d,]+) a?UEC'),
               lambda m: (lambda n: (f"Amende : {n:,} aUEC".replace(",", " "), {"amount": n}))(int(m["n"].replace(",", ""))),
               True),
    # client_price[…] = prix total (3 soins : 795 = 3 × 265, vérifié 2026-11-01)
    Recognizer("item_buy", ("SendStandardItemBuyRequest", "SendShopBuyRequest"), re.compile(r"Send(?:StandardItem|Shop)BuyRequest"),
               lambda m: (lambda f: (f"Achat d'objet {f.get('itemName', '?')} au shop {f.get('shopName', '?')}"
                                     f" pour {_num(f.get('client_price', '0')):,.0f} aUEC".replace(",", " "),
                                     {"item": f.get("itemName", ""), "shop": f.get("shopName", ""),
                                      "price": _num(f.get("client_price", "0"))}))(_fields(m.string))),
    # Vérifié 4.10 (2026-10-19) : « Ending mission for player. MissionId[…] Player[…] … CompletionType[Complete] ».
    Recognizer("mission_end", "<EndMission>",
               re.compile(r"MissionId\[(?P<id>[^\]]*)\].*?CompletionType\[(?P<type>[^\]]*)\]"),
               lambda m: (f"Fin de mission ({m['type']})", {"mission_id": m["id"], "completion": m["type"]}), True),
    # « Contract Accepted/Shared/Complete/Failed », « New Objective » vérifiés 4.10 (2026-10-19).
    Recognizer("notification", "Added notification",
               re.compile(r'Added notification "(?P<text>(?:Contract Accepted|Contract Shared|Contract Failed|New Objective|Nouvelle mission|Nouvel objectif|Contract Complete|Contrat)[^"]*)"', re.I),
               lambda m: (lambda t: (f"Mission : {t}", {"text": t, **_mission_id(m.string)}))(_clean_notification(m["text"])),
               True, strict=False),
    Recognizer("death", "<Actor Death>",
               re.compile(r"CActor::Kill: '(?P<victim>[^']+)'.*?killed by '(?P<killer>[^']+)'.*?damage type '(?P<dmg>[^']+)'"),
               lambda m: (f"Mort : {m['victim']} tué par {m['killer']} ({m['dmg']})",
                          {"victim": m["victim"], "killer": m["killer"], "damage": m["dmg"]})),
    Recognizer("vehicle_destroyed", "<Vehicle Destruction>",
               re.compile(r"Vehicle '(?P<veh>[^']+)'.*?destroy level (?P<a>\d+) to (?P<b>\d+)"),
               lambda m: (f"Vaisseau endommagé : {_vehicle_model(m['veh'])} niveau {m['a']} → {m['b']}",
                          {"vehicle": _vehicle_model(m["veh"]), "level": int(m["b"])})),
)


def recognize(line: str | LogLine, debug: Callable[[str], None] | None = None) -> GameEvent | None:
    """Premier événement reconnu dans la ligne, ou None. `debug(msg)` trace chaque correspondance."""
    ll = line if isinstance(line, LogLine) else parse_line(line)
    raw = ll.raw
    if not raw or is_spam(raw):
        return None
    for r in RECOGNIZERS:
        if not r.seen(raw):
            continue
        m = r.regex.search(raw)
        if not m:
            continue
        summary, data = r.build(m)
        ev = GameEvent(r.kind, ll.ts, summary, data, r.verified, raw)
        if debug:
            debug(f"[{r.kind}] {raw[:160]}  →  {summary}")
        return ev
    # Zone/juridiction (vérifié) : seulement « Entered … »
    if "SHUDEvent_OnNotification" in raw:
        m = _verified.RE_ZONE.search(raw)
        if m and m["zone"].strip().startswith(_verified._ZONE_PREFIXES):
            zone = _clean_notification(m["zone"])
            ev = GameEvent("zone", ll.ts, f"Zone : {zone}", {"zone": zone}, True, raw)
            if debug:
                debug(f"[zone] {raw[:160]}  →  {ev.summary}")
            return ev
    return None


def recognize_all(lines: Iterable[str], debug=None) -> list[GameEvent]:
    """Événements reconnus dans une suite de lignes (les lignes non reconnues sont ignorées)."""
    return [ev for ev in (recognize(l, debug) for l in lines) if ev]


@dataclass
class AuditRow:
    """Bilan d'un type d'événement sur un Game.log entier (audit de format de `/game`).

    Sert à repérer un format changé par une mise à jour du jeu : marqueur présent
    mais regex qui n'aboutit plus.
    """
    kind: str
    verified: bool
    marker_lines: int = 0            # lignes contenant le marqueur
    recognized: int = 0              # lignes dont la regex a réussi
    samples: list[str] = field(default_factory=list)   # lignes marquées mais non reconnues

    @property
    def suspect(self) -> bool:
        """Marqueur vu mais jamais reconnu : le format a probablement changé."""
        return self.marker_lines > 0 and self.recognized == 0


def audit(lines: Iterable[str], max_samples: int = 2) -> list[AuditRow]:
    """Pour chaque reconnaisseur : combien de lignes portent son marqueur, combien sont reconnues.

    Sert à détecter qu'une mise à jour du jeu a changé un format (marqueur présent,
    regex en échec), au lieu de perdre l'information en silence.
    """
    rows = {r.kind: AuditRow(r.kind, r.verified) for r in RECOGNIZERS}
    for raw in lines:
        if not raw or is_spam(raw):
            continue
        for r in RECOGNIZERS:
            if not r.seen(raw):
                continue
            row = rows[r.kind]
            row.marker_lines += 1
            if r.regex.search(raw):
                row.recognized += 1
            elif r.strict and len(row.samples) < max_samples:
                row.samples.append(raw)
    for r in RECOGNIZERS:
        if not r.strict:
            rows[r.kind].samples.clear()
            if rows[r.kind].recognized == 0:
                rows[r.kind].marker_lines = 0
    return list(rows.values())
