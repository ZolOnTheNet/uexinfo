"""Télémétrie du jeu : lecture des trames, phrase secrète, commande /game telemetrie (données fictives, sans réseau)."""
from __future__ import annotations

import pytest

pytest.importorskip("google.protobuf")

from uexinfo.telemetry.client import enabled, read_passphrase
from uexinfo.telemetry.proto import api_pb2
from uexinfo.telemetry.proto import types_pb2 as T
from uexinfo.telemetry.snapshot import contract_details, events, snapshot

SECRET = "phrase-fictive-123"


def frame(contract_revision=None, with_details=True, **kw):
    f = api_pb2.TelemetryStreamResponse()
    f.header.sequence = 7
    f.game.state = T.GAME_STATE_IN_GAME
    st = f.actor.state
    st.locomotion = T.ACTOR_LOCOMOTION_STATE_ON_FOOT
    st.uec_balance = 125_000
    for pid, name in (("SysA", "Système A"), ("AStar", "A"), ("PlanetB", "Planète B"), ("PortC", "Port C")):
        h = st.location.hierarchy.add()
        h.id, h.display_name = pid, name
    st.location.jurisdiction.display_name = "Juridiction D"
    st.location.armistice_zone = True
    f.actor.vitals.oxygen.current, f.actor.vitals.oxygen.max = kw.get("oxygen", 1.0), 1.0
    f.actor.vitals.health.current, f.actor.vitals.health.max = 80.0, 100.0
    f.actor.environment.breathable_atmosphere = kw.get("breathable", True)
    if contract_revision is not None:
        tc = st.tracked_contract
        tc.revision = contract_revision
        if with_details:
            tc.details.contract_id = "id-1"
            tc.details.title = "Transport fictif"
            tc.details.current_objective.text = "Livrer 0/10 SCU à Port C"
            tc.details.objectives_total = 1
    for ev in kw.get("events", ()):
        f.events.events.add().type = ev
    return f


def test_snapshot_reads_place_vitals_and_balance():
    s = snapshot(frame(oxygen=0.4, breathable=False))
    assert s["game"] == "in_game" and s["seq"] == 7
    assert [n for _, n in s["places"]] == ["Système A", "A", "Planète B", "Port C"]
    assert s["jurisdiction"] == "Juridiction D" and s["armistice"] is True
    assert s["locomotion"] == "on_foot" and s["balance"] == 125_000
    assert s["oxygen"] == 0.4 and s["breathable"] is False and s["health"] == 0.8
    assert s["vehicle"] == "" and s["qt"] is None


def test_snapshot_quantum_travel():
    f = frame()
    q = f.vehicle.state.quantum_travel
    f.vehicle.state.name = "Vaisseau fictif"
    q.state = T.QUANTUM_TRAVEL_STATE_TRAVELING
    q.destination.display_name = "Port C"
    q.eta_seconds = 42.0
    s = snapshot(f)
    assert s["vehicle"] == "Vaisseau fictif"
    assert s["qt"] == {"state": "traveling", "destination": "Port C", "eta_s": 42.0, "remaining_m": None}


def test_tracked_contract_is_kept_until_its_revision_changes():
    first = contract_details(frame(contract_revision=3), None)
    assert first["title"] == "Transport fictif" and first["objective"].startswith("Livrer")
    # les trames suivantes n'envoient plus le détail : on garde le dernier reçu
    assert contract_details(frame(contract_revision=3, with_details=False), first) is first
    # nouvelle révision sans détail encore : on ne garde pas l'ancien
    assert contract_details(frame(contract_revision=4, with_details=False), first) == {"revision": 4}
    # plus de contrat suivi
    assert contract_details(frame(), first) is None


def test_events_are_named():
    f = frame(events=[T.GameEvent.GAME_EVENT_TYPE_ACTOR_DEAD, T.GameEvent.GAME_EVENT_TYPE_ACTOR_DOWNED])
    assert events(f) == ["mort", "à terre"]
    assert events(frame()) == []


def _profile(tmp_path, text):
    p = tmp_path / "user" / "client" / "0" / "Profiles" / "default"
    p.mkdir(parents=True)
    (p / "attributes.xml").write_text(text, encoding="utf-8")
    return tmp_path


def test_passphrase_read_from_game_profile(tmp_path):
    d = _profile(tmp_path, f'<Attributes>\n <Attr name="GameTelemetryEnabled" value="1"/>\n'
                           f' <Attr name="GameTelemetryPassphrase" value="{SECRET}"/>\n</Attributes>')
    assert read_passphrase(d) == (SECRET, "")


@pytest.mark.parametrize("text, why", [
    (f'<Attr name="GameTelemetryEnabled" value="0"/><Attr name="GameTelemetryPassphrase" value="{SECRET}"/>',
     "désactivée"),
    ('<Attr name="GameTelemetryEnabled" value="1"/>', "pas encore de phrase"),
])
def test_passphrase_refusals_never_show_it(tmp_path, text, why):
    phrase, reason = read_passphrase(_profile(tmp_path, text))
    assert phrase is None and why in reason and SECRET not in reason


def test_passphrase_without_game_folder(tmp_path):
    assert read_passphrase(None)[0] is None
    assert "introuvables" in read_passphrase(tmp_path)[1]


def test_setting_on_by_default():
    assert enabled({}) is True
    assert enabled({"gamelog": {"telemetry": "off"}}) is False


class FakeClient:
    def __init__(self, f):
        self.s = snapshot(f, contract_details(f, None))

    def status(self):
        return {"state": "connected", "text": "connectée", "frames": 3, "age_s": 0.1}

    def latest(self):
        return self.s

    def recent_events(self):
        return [(0.0, "mort")]


def test_command_shows_what_the_game_sends():
    import uexinfo.cli.commands.game as G

    class Ctx:
        cfg = {"gamelog": {"telemetry": "on"}}
        telemetry = FakeClient(frame(contract_revision=1, oxygen=0.5, breathable=False))

    with G.console.capture() as cap:
        G.cmd_game(["telemetrie"], Ctx())
    out = cap.get()
    assert "Système A › Planète B › Port C" in out     # l'étoile n'est pas répétée
    assert "zone d'armistice" in out
    assert "50 %" in out and "non" in out
    assert "Transport fictif" in out and "Livrer 0/10 SCU" in out
    assert "mort" in out
