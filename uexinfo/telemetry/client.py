"""Suivi du flux de télémétrie du jeu dans un fil d'arrière-plan (lecture seule).

    client = TelemetryClient(install_dir=lambda: Path(...), wanted=lambda: True)
    client.start()
    client.status()   # {"state": "connected", "text": "..."}
    client.latest()   # snapshot() de la dernière trame, ou None
    client.recent_events()

Seul appel fait au jeu : `TelemetryStream`. La phrase secrète est relue dans le profil du jeu à
chaque connexion ; elle n'est ni affichée, ni journalisée, ni gardée ailleurs qu'en mémoire.
"""
from __future__ import annotations

import re
import threading
import time
from collections import deque
from pathlib import Path
from typing import Callable

HOST = "127.0.0.1"
PORT = 2942
_METHOD = "/sc.game.telemetry.v1.GameTelemetryService/TelemetryStream"
_ATTR_FILE = ("user", "client", "0", "Profiles", "default", "attributes.xml")
_PASS_RE = re.compile(r'<Attr\s+name="GameTelemetryPassphrase"\s+value="([^"]*)"')
_ENABLED_RE = re.compile(r'<Attr\s+name="GameTelemetryEnabled"\s+value="([^"]*)"')


def attributes_path(install_dir: Path) -> Path:
    """Fichier des options du joueur, où le jeu range la phrase secrète."""
    return Path(install_dir).joinpath(*_ATTR_FILE)


def read_passphrase(install_dir: Path | None) -> tuple[str | None, str]:
    """(phrase, "") ou (None, raison lisible). Ne renvoie jamais la phrase dans la raison."""
    if not install_dir:
        return None, "dossier du jeu non configuré (/config gamelog.install_path_live)"
    p = attributes_path(install_dir)
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None, f"options du joueur introuvables ({p.name})"
    en = _ENABLED_RE.search(text)
    if en is not None and en.group(1) not in ("1", "true"):
        return None, "télémétrie désactivée dans les options du jeu"
    m = _PASS_RE.search(text)
    if not m or not m.group(1):
        return None, "pas encore de phrase secrète (lancer le jeu avec la télémétrie activée)"
    return m.group(1), ""


class TelemetryClient:
    """Fil qui suit `TelemetryStream`, se reconnecte et garde la dernière trame décodée."""

    def __init__(self, install_dir: Callable[[], Path | None], wanted: Callable[[], bool] = lambda: True,
                 host: str = HOST, port: int = PORT):
        self._install_dir = install_dir
        self._wanted = wanted
        self._target = f"{host}:{port}"
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._call = None
        self._frame = None
        self._frame_at = 0.0
        self._frames = 0
        self._contract: dict | None = None
        self._events: deque[tuple[float, str]] = deque(maxlen=50)
        self._state, self._text = "off", "arrêtée"

    # ── interface ──────────────────────────────────────────────────────────
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="telemetry")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._cancel()
        self._set("off", "arrêtée")

    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and not self._stop.is_set())

    def status(self) -> dict:
        with self._lock:
            age = time.time() - self._frame_at if self._frame_at else None
            return {"state": self._state, "text": self._text, "frames": self._frames,
                    "age_s": round(age, 1) if age is not None else None}

    def latest(self) -> dict | None:
        """État lisible de la dernière trame (voir `snapshot.snapshot`), None avant la première."""
        from uexinfo.telemetry.snapshot import snapshot
        with self._lock:
            frame, contract = self._frame, self._contract
        return snapshot(frame, contract) if frame is not None else None

    def recent_events(self) -> list[tuple[float, str]]:
        with self._lock:
            return list(self._events)

    # ── fil ────────────────────────────────────────────────────────────────
    def _set(self, state: str, text: str) -> None:
        with self._lock:
            self._state, self._text = state, text

    def _cancel(self) -> None:
        call = self._call
        if call is not None:
            try:
                call.cancel()
            except Exception:
                pass

    def _sleep(self, seconds: float) -> None:
        self._stop.wait(seconds)

    def _run(self) -> None:
        try:
            import grpc
            from uexinfo.telemetry.proto import api_pb2
        except Exception as exc:  # grpcio ou protobuf absent / incompatible
            self._set("unavailable", f"module manquant : {exc.__class__.__name__} ({exc})"[:160])
            return
        while not self._stop.is_set():
            if not self._wanted():
                self._set("off", "désactivée (/game telemetrie on)")
                self._sleep(2)
                continue
            phrase, why = read_passphrase(self._install_dir())
            if phrase is None:
                self._set("waiting", why)
                self._sleep(15)
                continue
            self._set("connecting", f"connexion à {self._target}…")
            channel = grpc.insecure_channel(self._target)
            try:
                stream = channel.unary_stream(
                    _METHOD,
                    request_serializer=api_pb2.TelemetryStreamRequest.SerializeToString,
                    response_deserializer=api_pb2.TelemetryStreamResponse.FromString)
                self._call = stream(api_pb2.TelemetryStreamRequest(),
                                    metadata=[("authorization", f"Bearer {phrase}")])
                del phrase
                self._follow(self._call)
                if not self._stop.is_set():
                    self._set("waiting", "flux terminé par le jeu, nouvelle tentative…")
                    self._sleep(5)
            except grpc.RpcError as exc:
                if self._stop.is_set():
                    break
                self._set(*_explain(exc, grpc))
                self._sleep(_delay(exc, grpc))
            finally:
                self._call = None
                channel.close()

    def _follow(self, call) -> None:
        from uexinfo.telemetry.snapshot import contract_details, events
        checked = time.time()
        for frame in call:
            now = time.time()
            evs = events(frame)
            contract = contract_details(frame, self._contract)
            with self._lock:
                if self._state != "connected":
                    self._state, self._text = "connected", f"connectée à {self._target}"
                self._frame, self._frame_at = frame, now
                self._frames += 1
                self._contract = contract
                self._events.extend((now, e) for e in evs)
            if now - checked > 1.0:
                checked = now
                if self._stop.is_set() or not self._wanted():
                    call.cancel()
                    return


def enabled(cfg: dict) -> bool:
    """`[gamelog] telemetry` : on par défaut ; off, 0, false, non, no l'arrêtent."""
    v = str(cfg.get("gamelog", {}).get("telemetry", "on")).strip().lower()
    return v not in ("off", "0", "false", "non", "no")


def ensure_client(ctx) -> TelemetryClient:
    """Client de télémétrie de l'application (`ctx.telemetry`), créé et démarré au besoin."""
    client = getattr(ctx, "telemetry", None)
    if client is None:
        from uexinfo.gamelog.follow import game_log_path

        def install_dir() -> Path | None:
            p = game_log_path(ctx.cfg)
            return p.parent if p else None

        client = TelemetryClient(install_dir, wanted=lambda: enabled(ctx.cfg))
        ctx.telemetry = client
    client.start()
    return client


def _explain(exc, grpc) -> tuple[str, str]:
    code = exc.code()
    if code == grpc.StatusCode.UNAVAILABLE:
        return "waiting", "jeu non lancé ou télémétrie pas prête"
    if code == grpc.StatusCode.UNAUTHENTICATED:
        return "waiting", "phrase secrète refusée (changée dans le jeu ?) : relue à la prochaine tentative"
    if code == grpc.StatusCode.RESOURCE_EXHAUSTED:
        return "waiting", "trop de tentatives, pause"
    if code == grpc.StatusCode.CANCELLED:
        return "waiting", "flux interrompu"
    return "error", f"erreur {code.name}"


def _delay(exc, grpc) -> float:
    code = exc.code()
    if code == grpc.StatusCode.RESOURCE_EXHAUSTED:
        return 2
    if code in (grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.UNAUTHENTICATED):
        return 10
    return 5
