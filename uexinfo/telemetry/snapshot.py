"""Trame de télémétrie → dictionnaire simple, sans dépendre de gRPC.

`snapshot(frame, contract)` lit une `TelemetryStreamResponse` déjà décodée. Le contrat suivi
n'est envoyé qu'une fois par révision : `contract_details(frame, last)` garde le dernier reçu.
"""
from __future__ import annotations

from uexinfo.telemetry.proto import types_pb2 as T

_EVENT_TEXT = {
    "ACTOR_SPAWN": "apparition",
    "ACTOR_DEAD": "mort",
    "ACTOR_ENTER_SEAT": "assis",
    "ACTOR_LEAVE_SEAT": "debout",
    "ACTOR_RESPAWN": "réapparition",
    "ACTOR_DOWNED": "à terre",
}


def _enum(enum_type, value: int, prefix: str) -> str:
    """Nom court d'une valeur d'énumération (`QUANTUM_TRAVEL_STATE_TRAVELING` → `traveling`) ; "" si inconnue."""
    try:
        name = enum_type.Name(value)
    except ValueError:
        return ""
    name = name[len(prefix):] if name.startswith(prefix) else name
    return "" if name == "UNSPECIFIED" else name.lower()


def _ratio(gauge) -> float | None:
    return round(gauge.current / gauge.max, 3) if gauge.max > 0 else None


def events(frame) -> list[str]:
    """Événements de la trame, en texte (`mort`, `à terre`…)."""
    if not frame.HasField("events"):
        return []
    out = []
    for ev in frame.events.events:
        key = _enum(T.GameEvent.GameEventType, ev.type, "GAME_EVENT_TYPE_").upper()
        if key:
            out.append(_EVENT_TEXT.get(key, key.lower()))
    return out


def contract_details(frame, last: dict | None) -> dict | None:
    """Contrat suivi : celui de la trame s'il y est, sinon `last` de même révision ; None sans contrat suivi."""
    if not frame.HasField("actor") or not frame.actor.state.HasField("tracked_contract"):
        return None
    tc = frame.actor.state.tracked_contract
    if not tc.HasField("details"):
        return last if last and last.get("revision") == tc.revision else {"revision": tc.revision}
    d = tc.details
    return {
        "revision": tc.revision,
        "id": d.contract_id,
        "title": d.title,
        "giver": d.giver_name,
        "objective": d.current_objective.text if d.HasField("current_objective") else "",
        "done": d.objectives_completed,
        "total": d.objectives_total,
        "ends_at_ms": d.ends_at_unix_ms if d.HasField("ends_at_unix_ms") else None,
    }


def snapshot(frame, contract: dict | None = None) -> dict:
    """État lisible d'une trame. Les champs absents de la trame valent None ou ""."""
    s: dict = {
        "seq": frame.header.sequence,
        "game_time_ms": frame.header.game_time_unix_ms,
        "game": _enum(T.GameState, frame.game.state, "GAME_STATE_") if frame.HasField("game") else "",
        "menu": frame.game.menu_open if frame.HasField("game") else False,
        "places": [], "jurisdiction": "", "armistice": False,
        "locomotion": "", "balance": None, "crime_stat": 0,
        "health": None, "oxygen": None, "breathable": None, "pressure": None, "outside_temp": None,
        "vehicle": "", "qt": None, "contract": contract,
    }
    if frame.HasField("actor"):
        a = frame.actor
        st = a.state
        s["locomotion"] = _enum(T.ActorLocomotionState, st.locomotion, "ACTOR_LOCOMOTION_STATE_")
        s["balance"] = st.uec_balance
        s["crime_stat"] = st.crime_stat
        if st.HasField("location"):
            s["places"] = [(p.id, p.display_name or p.id) for p in st.location.hierarchy]
            if st.location.HasField("jurisdiction"):
                s["jurisdiction"] = st.location.jurisdiction.display_name or st.location.jurisdiction.id
            s["armistice"] = st.location.armistice_zone
        if a.HasField("vitals"):
            s["health"] = _ratio(a.vitals.health)
            s["oxygen"] = _ratio(a.vitals.oxygen)
            s["pressure"] = round(a.vitals.pressure, 3)
        if a.HasField("environment"):
            s["breathable"] = a.environment.breathable_atmosphere
            s["outside_temp"] = round(a.environment.external_temperature, 1)
    if frame.HasField("vehicle"):
        v = frame.vehicle.state
        s["vehicle"] = v.name or v.class_name
        if v.HasField("quantum_travel"):
            q = v.quantum_travel
            s["qt"] = {
                "state": _enum(T.QuantumTravelState, q.state, "QUANTUM_TRAVEL_STATE_"),
                "destination": (q.destination.display_name or q.destination.id) if q.HasField("destination") else "",
                "eta_s": round(q.eta_seconds, 1) if q.HasField("eta_seconds") else None,
                "remaining_m": q.remaining_distance_m if q.HasField("remaining_distance_m") else None,
            }
    return s
