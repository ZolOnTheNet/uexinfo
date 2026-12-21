"""Fenêtre Contrats (overlay/contracts_view.py) : état envoyé à la page, commandes permises,
choix du joueur pour le lot (`/mission offres garder|exclure|auto`) — offres fictives."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from uexinfo.models.player import Player, Ship
from uexinfo.models.transport_network import TransportGraph
from uexinfo.ocr.contract_watch import Offer, OffersBoard
from uexinfo.overlay import contracts_view as cv

GRAPH = Path(__file__).parents[1] / "uexinfo" / "data" / "transport_network.json"
SERAPHIM = "Seraphim Station above Crusader"
TRESSLER = "Port Tressler at MicroTech"


@pytest.fixture(scope="module")
def graph():
    return TransportGraph.from_json(json.loads(GRAPH.read_text(encoding="utf-8")))


@pytest.fixture()
def ctx(graph, uex_cache, monkeypatch, tmp_path):
    from uexinfo.cache import mission_manager, place_aliases, voyage_manager
    monkeypatch.setattr(mission_manager, "DATA_FILE", tmp_path / "missions.json")
    monkeypatch.setattr(voyage_manager, "DATA_FILE", tmp_path / "voyages.json")
    monkeypatch.setattr(place_aliases, "_STORE_FILE", tmp_path / "place_aliases.json")
    cache = SimpleNamespace(**{**vars(uex_cache), "transport_graph": graph})
    p = Player()
    p.ships = [Ship(name="Test Hauler", scu=48), Ship(name="Autre")]
    p.active_ship = "Test Hauler"
    # offres toutes vers le même lieu : la règle « un contrat par destination » (testée à part) est
    # coupée ici
    c = SimpleNamespace(cache=cache, player=p, select_fn=None,
                        cfg={"contracts": {"lot_one_per_destination": "off"}},
                        mission_manager=mission_manager.MissionManager(),
                        voyage_manager=voyage_manager.VoyageManager(),
                        offers_board=OffersBoard(tmp_path / "offres.json"))
    for o in (_offer("Alpha Haul", 90_000, 24), _offer("Beta Haul", 60_000, 24), _offer("Gamma Haul", 30_000, 16)):
        c.offers_board.offers[o.key] = o
    return c


def _offer(title, reward, scu):
    return Offer(title=title, reward=reward, recognized=True, seen_at=1.0, scu=scu,
                 pickups=[SERAPHIM], drops=[TRESSLER],
                 legs=[{"commodity": "Carbon", "scu": scu, "pickup": SERAPHIM, "drop": TRESSLER}],
                 objectives=[f"{scu} SCU Carbon → {TRESSLER}"])


def _by_title(state):
    return {o["title"]: o for o in state["offers"]}


def test_state_lists_offers_lot_and_fleet(ctx):
    st = cv.state(ctx, 10.0, scan_on=True)
    json.dumps(st)                                     # envoyable tel quel
    assert st["type"] == "contracts" and st["scan"] is True
    assert st["fleet"] == ["Test Hauler", "Autre"] and st["ship"] == "Test Hauler"
    offers = _by_title(st)
    assert [o["num"] for o in st["offers"]] == [1, 2, 3]
    assert offers["Alpha Haul"]["per_scu"] == 3750 and offers["Alpha Haul"]["objectives"]
    # soute 48 : Alpha + Beta (150 000) ; Gamma écartée, avec sa raison
    assert offers["Alpha Haul"]["in_lot"] and offers["Beta Haul"]["in_lot"]
    assert not offers["Gamma Haul"]["in_lot"] and "soute" in offers["Gamma Haul"]["why"]
    lot = st["lot"]
    assert lot["reward"] == 150_000 and lot["scu"] == 48 and lot["capacity"] == 48
    assert {i["num"] for i in lot["items"]} == {1, 2}
    assert st["route"] is None                          # aucun contrat pris


def test_pin_commands_change_the_lot(ctx):
    from uexinfo.cli.commands.mission import cmd_mission
    cmd_mission(["offres", "garder", "3"], ctx)        # Gamma gardée
    st = cv.state(ctx, 10.0)
    offers = _by_title(st)
    assert offers["Gamma Haul"]["pin"] == "in" and offers["Gamma Haul"]["in_lot"]
    assert st["lot"]["reward"] == 90_000 + 30_000       # Gamma (16) + Alpha (24) : 40 SCU
    assert any(i["kept"] for i in st["lot"]["items"])
    cmd_mission(["offres", "exclure", "1"], ctx)       # Alpha exclue
    offers = _by_title(cv.state(ctx, 10.0))
    assert offers["Alpha Haul"]["pin"] == "out" and not offers["Alpha Haul"]["in_lot"]
    assert offers["Alpha Haul"]["why"] == "exclue par toi"
    cmd_mission(["offres", "auto", "1,3"], ctx)
    offers = _by_title(cv.state(ctx, 10.0))
    assert offers["Alpha Haul"]["pin"] == offers["Gamma Haul"]["pin"] == ""
    # choix gardé sur disque avec la moisson
    cmd_mission(["offres", "exclure", "2"], ctx)
    b = OffersBoard(ctx.offers_board.path)
    b.load(10.0)
    assert {o.title: o.pin for o in b.offers.values()}["Beta Haul"] == "out"


def test_taken_offer_gives_a_route(ctx):
    from uexinfo.cli.commands.mission import cmd_mission
    cmd_mission(["offres", "prendre", "1"], ctx)
    st = cv.state(ctx, 10.0)
    assert _by_title(st)["Alpha Haul"]["taken"]
    r = st["route"]
    assert [s["node"] for s in r["stops"]] == ["Seraphim", "Port Tressler"]
    assert r["stops"][0]["load"] == "24 Carbon (A)" and r["stops"][1]["unload"] == "24 Carbon (A)"
    assert r["taken"][0]["objectives"][0]["state"] == "à charger"
    assert r["total"].startswith("⏱")
    # l'offre prise sort du lot
    assert 1 not in {i["num"] for i in st["lot"]["items"]}


def test_no_ship_no_offers(ctx):
    ctx.player.active_ship = ""
    st = cv.state(ctx, 10.0)
    assert "Soute inconnue" in st["lot"]["error"] and st["ship"] == ""
    ctx.offers_board.offers.clear()
    assert "Aucune offre lue" in cv.state(ctx, 10.0)["lot"]["error"]


@pytest.mark.parametrize("cmd", [
    "/mission offres", "/mission offres on", "/mission offres off", "/mission offres vider",
    "/mission offres lot", "/mission offres lot dest 2", "/mission offres prendre 3",
    "/mission offres garder 12", "/mission offres exclure 1", "/mission offres auto 4",
    "/mission route", "/mission route suivant", "/mission route fin", "/mission route libre",
    "/mission pris", "/mission fenetre", '/ship set "C2 Hercules"', "/config contracts.lot_destinations 0",
    "/config contracts.lot_one_per_destination on", "/config contracts.lot_one_per_destination off",
])
def test_window_commands_allowed(cmd):
    assert cv.allowed(cmd)


@pytest.mark.parametrize("cmd", [
    "/quit", "/mission clear", "/config cache clear api", "/mission offres prendre 3; /quit",
    '/ship set "a" remove', "/config contracts.hotkey f9", "/ship remove \"C2\"", "",
    "/mission offres garder 3\n/quit",
])
def test_window_commands_refused(cmd):
    assert not cv.allowed(cmd)


def test_window_command_without_overlay(ctx, capsys):
    from uexinfo.cli.commands.mission import cmd_mission
    cmd_mission(["fenetre"], ctx)                       # pas de crash hors overlay
    calls = []
    ctx.contracts_window = lambda tab="", close=False: calls.append((tab, close)) or "ok"
    cmd_mission(["fenetre", "chemin"], ctx)
    cmd_mission(["fenetre", "fermer"], ctx)
    assert calls == [("chemin", False), ("", True)]


def test_server_session_sends_state_and_relays_clicks(ctx):
    """Vrai serveur WebSocket : la page Contrats reçoit son état ; un clic permis part vers la
    fenêtre principale (`run_cmd`), un clic refusé nulle part."""
    import asyncio
    import socket
    import websockets
    from uexinfo.overlay.server import OverlayServer

    class Main:                                         # fenêtre principale simulée
        def __init__(self):
            self.sent = []

        async def send(self, msg):
            self.sent.append(json.loads(msg))

    async def scenario():
        srv = OverlayServer()
        srv.ctx, srv.token = ctx, "jeton"
        main = Main()
        srv._clients.add(main)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        task = asyncio.create_task(srv.serve("127.0.0.1", port))
        for _ in range(50):
            try:
                ws = await websockets.connect(f"ws://127.0.0.1:{port}/?t=jeton&w=contracts")
                break
            except OSError:
                await asyncio.sleep(0.05)
        first = json.loads(await asyncio.wait_for(ws.recv(), 5))
        await ws.send(json.dumps({"type": "contracts_cmd", "text": "/quit"}))
        await ws.send(json.dumps({"type": "contracts_cmd", "text": "/mission offres garder 2"}))
        await ws.send(json.dumps({"type": "contracts_get"}))
        again = json.loads(await asyncio.wait_for(ws.recv(), 5))
        await ws.close()
        others = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
        for t in others:                                # serveur et statut périodique
            t.cancel()
        await asyncio.wait(others, timeout=3)
        return first, again, main.sent

    first, again, relayed = asyncio.run(scenario())
    assert first["type"] == again["type"] == "contracts"
    assert [o["title"] for o in first["offers"]] == ["Alpha Haul", "Beta Haul", "Gamma Haul"]
    assert relayed == [{"type": "run_cmd", "text": "/mission offres garder 2", "src": "fenêtre Contrats"}]


def test_one_contract_per_destination_setting(ctx):
    """Réglage on (défaut) : une seule des trois offres vers Tressler, le lieu d'un contrat pris
    est évité ; le bouton de la fenêtre envoie une commande permise."""
    from uexinfo.cli.commands.mission import cmd_mission
    del ctx.cfg["contracts"]["lot_one_per_destination"]              # défaut : on
    st = cv.state(ctx, 10.0)
    assert st["lot"]["one_per_dest"] is True
    assert [i["num"] for i in st["lot"]["items"]] == [1]              # Alpha seule (la mieux payée)
    assert "un contrat par destination" in _by_title(st)["Beta Haul"]["why"]
    cmd_mission(["offres", "prendre", "1"], ctx)                     # Alpha prise : Tressler occupé
    st = cv.state(ctx, 10.0)
    assert st["lot"]["items"] == [] and "contrat pris" in _by_title(st)["Beta Haul"]["why"]
    ctx.cfg["contracts"]["lot_one_per_destination"] = "off"
    assert cv.state(ctx, 10.0)["lot"]["one_per_dest"] is False
    assert not cv.allowed("/config contracts.lot_one_per_destination peut-être")
