"""Serveur WebSocket overlay — reçoit les commandes du frontend HTML et retourne
la sortie Rich structurée (HTML natif) + les mises à jour de statut.

IMPORTANT : ce module doit être importé AVANT tout autre module uexinfo qui
utilise `uexinfo.display.formatter.console`, car il remplace cette console.
"""
from __future__ import annotations

# ── 1. Remplace console AVANT l'import des commandes ─────────────────────────
import logging as _logging
_applog = _logging.getLogger("uexinfo.overlay")
import uexinfo.display.formatter as _fmt_mod
from uexinfo.display.capturing_console import CapturingConsole as _CapturingConsole

_fmt_mod.console = _CapturingConsole(width=100)

# ── 2. Imports normaux ────────────────────────────────────────────────────────
import asyncio
import json
import os
import re
import threading
from pathlib import Path

import websockets
import websockets.exceptions

# Enregistrer toutes les commandes CLI
import uexinfo.cli.commands.help         # noqa: F401
import uexinfo.cli.commands.config       # noqa: F401
import uexinfo.cli.commands.refresh      # noqa: F401
import uexinfo.cli.commands.go           # noqa: F401
import uexinfo.cli.commands.select       # noqa: F401
import uexinfo.cli.commands.player       # noqa: F401
import uexinfo.cli.commands.scan         # noqa: F401
import uexinfo.cli.commands.info         # noqa: F401
import uexinfo.cli.commands.explore      # noqa: F401
import uexinfo.cli.commands.trade        # noqa: F401
import uexinfo.cli.commands.nav          # noqa: F401
import uexinfo.cli.commands.history_cmd  # noqa: F401
import uexinfo.cli.commands.debug        # noqa: F401
import uexinfo.cli.commands.auto         # noqa: F401
import uexinfo.cli.commands.undo         # noqa: F401
import uexinfo.cli.commands.mission      # noqa: F401
import uexinfo.cli.commands.voyage       # noqa: F401
import uexinfo.cli.commands.calc         # noqa: F401
import uexinfo.cli.commands.sync         # noqa: F401
import uexinfo.cli.commands.note         # noqa: F401
import uexinfo.cli.commands.evolution    # noqa: F401
import uexinfo.cli.commands.game         # noqa: F401

from uexinfo.cli.runner import run_command
from uexinfo.cli.context import AppContext
from uexinfo.cache.manager import CacheManager
from uexinfo.cache.mission_manager import MissionManager
from uexinfo.cache.voyage_manager import VoyageManager
from uexinfo.cache.screenshot_db import ScreenshotDB
from uexinfo.location.index import LocationIndex
from uexinfo.models.player import Player
from uexinfo.ocr.ocr_worker import OcrWorker
import uexinfo.config.settings as _settings
import uexinfo.cli.history as _history_mod

_RE_ANSI    = re.compile(r"\x1b\[[0-9;]*[mK]")
_WARN_COLOR = "yellow"
_DIM_COLOR  = "dim"

# Commandes qui nécessitent une mise à jour de la barre de statut
_STATUS_CMDS = frozenset({"player", "p", "go", "lieu", "ship", "config", "dest", "arriver", "arrivé", "arrived",
                          "mission", "m", "voyage", "v", "scan", "s"})
_QUIT_CMDS   = frozenset({"quit", "exit", "bye", "quitter", "/quit", "/exit", "/bye", "/quitter"})


def _resolve_game_log_path(cfg: dict) -> Path | None:
    """Chemin vers Game.log selon l'environnement actif (live/ptu, cf. [version])."""
    from uexinfo.gamelog.follow import game_log_path
    return game_log_path(cfg)


def _clipboard_win(text: str) -> None:
    """Copie text dans le presse-papiers via PowerShell Set-Clipboard (fallback WS)."""
    import sys
    if sys.platform != "win32":
        return
    try:
        import subprocess
        subprocess.run(
            [
                "powershell", "-NoProfile", "-NonInteractive", "-STA",
                "-Command",
                "[Console]::InputEncoding = [System.Text.Encoding]::UTF8; "
                "Set-Clipboard -Value ([Console]::In.ReadToEnd())",
            ],
            input=text.encode("utf-8"),
            capture_output=True,
            timeout=8,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except Exception as exc:
        print(f"[overlay] clipboard error: {exc}", flush=True)


class OverlayServer:
    """Serveur WebSocket qui expose le moteur CLI au frontend HTML."""

    def __init__(self) -> None:
        """Serveur sans contexte : `init_context()` charge config et caches avant de servir."""
        self.ctx: AppContext | None = None
        self._clients: set = set()
        self._lock = threading.Lock()
        self._history: list[str] = []
        self.on_quit: callable | None = None  # callback appelé avant os._exit
        self.token = ""               # jeton exigé à la connexion (overlay/auth.py) ; "" = refus de tout
        self._presence = None         # PresenceTracker (gamelog/presence.py), créé à la demande
        self._wallet = None           # WalletTracker (gamelog/wallet.py) : mouvements d'argent
        self._contracts_clients: set = set()   # pages de la fenêtre Contrats (static/contracts.html)

        # ── Sélecteur interactif ──────────────────────────────────────────────
        # Utilisé pour suspendre _exec_sync en attendant la réponse JS.
        self._select_event  = threading.Event()
        self._select_indices: list[int] | None = None   # None = annulé
        self._loop: asyncio.AbstractEventLoop | None = None

        # ── Screenshot DB + OCR worker ────────────────────────────────────────
        self._screenshot_db: ScreenshotDB | None = None
        self._ocr_worker:    OcrWorker    | None = None

    # ── Initialisation du contexte CLI ────────────────────────────────────────

    def init_context(self) -> None:
        """Crée l'AppContext : configuration (créée si absente), caches UEX, joueur, missions, voyages, captures, versions et index des lieux."""
        cfg  = _settings.load()
        # Créer le fichier config s'il n'existe pas encore
        if not _settings.CONFIG_PATH.exists():
            try:
                _settings.save(cfg)
                print(f"[overlay] Config créée : {_settings.CONFIG_PATH}", flush=True)
            except Exception as e:
                print(f"[overlay] Impossible de créer la config : {e}", flush=True)
        else:
            print(f"[overlay] Config chargée : {_settings.CONFIG_PATH}", flush=True)
        ttl  = cfg.get("cache", {}).get("ttl_static", 86400)
        cache = CacheManager(ttl_static=ttl)
        try:
            cache.load()
        except Exception:
            pass
        self.ctx = AppContext(cfg=cfg, cache=cache)
        self.ctx.location_index = LocationIndex(cache)
        # Versions SC / changements d'univers (D3)
        try:
            from uexinfo.cache.evolution import EvolutionStore
            from uexinfo.cli.commands.evolution import run_check, sync_price_cache
            self.ctx.evolution = EvolutionStore()
            _vc = cfg.get("version", {})
            self.ctx.evolution.observe_version(_vc.get(_vc.get("active", "live"), ""))
            if not self.ctx.evolution.state["known_ids"] or self.ctx.evolution.watching():
                run_check(self.ctx)
            sync_price_cache(self.ctx)
        except Exception as _e:
            print(f"[overlay] evolution: {_e}", flush=True)
        self.ctx.player = Player.from_config(cfg.get("player", {}))
        # Migration clés terminaux → str(id) dans scan_prices.json
        try:
            from uexinfo.cache.scan_prices import ScanPriceStore
            n = ScanPriceStore().migrate_keys(self.ctx)
            if n:
                print(f"[overlay] scan_prices: {n} clé(s) terminal migrée(s) → ID", flush=True)
        except Exception as _e:
            print(f"[overlay] scan_prices migration: {_e}", flush=True)
        self.ctx.mission_manager = MissionManager()
        retention = self.ctx.cfg.get("voyages", {}).get("retention", 24)
        self.ctx.voyage_manager = VoyageManager(retention=retention)
        self._history = _history_mod.last_n(500)

        # ── Screenshot DB + OCR worker ────────────────────────────────────────
        self._screenshot_db = ScreenshotDB()
        self._ocr_worker    = OcrWorker(self._screenshot_db, self.ctx)
        self._ocr_worker.set_gap_minutes(
            self.ctx.cfg.get("scan", {}).get("session_gap", 60)
        )
        self._ocr_worker.on_processed(self._on_screenshot_processed)
        # Exposer la DB dans le contexte pour les commandes CLI
        self.ctx.screenshot_db = self._screenshot_db
        self._contract_watch = None     # offres de contrats lues au clic (ocr/contract_watch.py)

    # ── Handler WebSocket ─────────────────────────────────────────────────────

    async def handler(self, websocket) -> None:
        """Session WebSocket d'une page.

        Envoie d'abord statut, vocabulaire, historique et bannière, puis traite les messages
        reçus. Une seule commande s'exécute à la fois ; une seconde attend son tour, et
        « cancel » interrompt la commande en cours et vide l'attente.
        """
        from urllib.parse import parse_qs, urlsplit
        _path = getattr(getattr(websocket, "request", None), "path", "") or ""
        if parse_qs(urlsplit(_path).query).get("w", [""])[0] == "contracts":
            await self._contracts_session(websocket)
            return
        self._clients.add(websocket)
        _current_cmd: asyncio.Task | None = None
        _recv_task:   asyncio.Task | None = None
        _queued_cmd:  dict | None = None   # 1 commande en attente si occupé

        try:
            # Séquence d'initialisation : status → vocab → history → blocs écho → banner
            # Le banner est envoyé EN DERNIER pour appliquer l'opacité
            # seulement une fois le contenu chargé (évite le flash opaque au démarrage).
            from uexinfo import version_string
            ov_cfg     = self.ctx.cfg.get("overlay", {})
            opacity    = ov_cfg.get("opacity", 0.76)
            close_mode = ov_cfg.get("close", "normal")
            clock      = ov_cfg.get("clock", True)

            await self._send_status(websocket)
            await self._send_vocab(websocket)
            # Boutons du mode souris (catalogue fixe, uexinfo/overlay/menus.py)
            from uexinfo.overlay import menus as _menus
            await websocket.send(json.dumps({"type": "menus", "themes": _menus.THEMES}))
            # Réglages en formulaire (uexinfo/overlay/settings_form.py)
            from uexinfo.overlay import settings_form as _sf
            await websocket.send(json.dumps(_sf.schema(self.ctx)))
            await websocket.send(json.dumps(_sf.state(self.ctx)))

            # Envoyer l'historique de saisie (navigation ↑/↓)
            await websocket.send(json.dumps({"type": "history", "items": self._history}))

            # Afficher les N dernières commandes avec leurs résultats stockés (sans ré-exécution)
            cmdhistory_n = ov_cfg.get("cmdhistory", 5)
            # last_n_raw_with_output : plus récentes en premier → on inverse pour afficher du plus ancien au plus récent
            recent = list(reversed(_history_mod.last_n_raw_with_output(cmdhistory_n)))
            for entry in recent:
                await websocket.send(json.dumps({"type": "echo", "text": entry["cmd"]}))
                if entry["html"]:
                    await websocket.send(json.dumps({"type": "output_html", "html": entry["html"]}))
                await websocket.send(json.dumps({"type": "done"}))

            # Banner EN DERNIER → déclenche setAlpha → overlay devient visible
            await websocket.send(json.dumps({
                "type":       "banner",
                "text":       f"UEXInfo v{version_string()} — /help pour l'aide",
                "opacity":    opacity,
                "close_mode": close_mode,
                "clock":      clock,
                "ui_mode":    ov_cfg.get("mode", "console"),
            }))

            # Boucle principale : asyncio.wait permet de traiter "cancel"
            # pendant qu'une commande longue est en cours dans un thread.
            _recv_task = asyncio.create_task(websocket.recv())

            while True:
                waiters: set[asyncio.Task] = {_recv_task}
                if _current_cmd and not _current_cmd.done():
                    waiters.add(_current_cmd)

                done, _ = await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)

                # Commande terminée naturellement → exécuter la commande en attente si présente
                if _current_cmd in done:
                    _current_cmd = None
                    if _queued_cmd is not None:
                        _msg_to_run, _queued_cmd = _queued_cmd, None
                        self.ctx._cancel_flag.clear()
                        _current_cmd = asyncio.create_task(self._dispatch(websocket, _msg_to_run))

                # Pas de nouveau message — attendre la prochaine itération
                if _recv_task not in done:
                    continue

                # Nouveau message WebSocket
                try:
                    raw = _recv_task.result()
                except Exception:
                    break   # connexion fermée
                _recv_task = asyncio.create_task(websocket.recv())

                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue

                t = msg.get("type")

                # ── Réponse au sélecteur (toujours prioritaire) ───────────
                if t in ("select_confirm", "select_cancel"):
                    if t == "select_confirm":
                        self._select_indices = msg.get("indices", [])
                    else:
                        self._select_indices = None
                    self._select_event.set()
                    continue

                # ── Suivi en direct /game live : arrêt (bouton ■ ou Échap) ─
                if t == "game_live_stop":
                    self._stop_game_live()
                    continue

                # ── Annulation (double-Esc) ────────────────────────────────
                if t == "cancel":
                    _queued_cmd = None   # vider la file d'attente aussi
                    if _current_cmd and not _current_cmd.done():
                        self.ctx._cancel_flag.set()
                        _current_cmd.cancel()
                        try:
                            await asyncio.wait_for(
                                asyncio.shield(_current_cmd), timeout=2.0
                            )
                        except (asyncio.CancelledError, asyncio.TimeoutError):
                            pass
                        _current_cmd = None
                        import io as _io2
                        _cbuf = _io2.StringIO()
                        from rich.console import Console as _RC
                        _rc = _RC(file=_cbuf, force_terminal=True, markup=True,
                                  highlight=False, width=100)
                        _rc.print("\n[bold yellow]⚠ Commande annulée (Échap×2)[/bold yellow]")
                        await websocket.send(json.dumps({
                            "type": "output",
                            "ansi": _cbuf.getvalue(),
                        }))
                        await websocket.send(json.dumps({"type": "done"}))
                    self.ctx._cancel_flag.clear()

                # ── Nouvelle commande ──────────────────────────────────────
                elif _current_cmd is None or _current_cmd.done():
                    self.ctx._cancel_flag.clear()
                    _current_cmd = asyncio.create_task(self._dispatch(websocket, msg))
                elif msg.get("type") in ("cmd", "settings_set", "settings_ship"):
                    # Commande en cours : mettre en file d'attente (remplace la précédente)
                    _queued_cmd = msg

        except websockets.exceptions.ConnectionClosed:
            if _current_cmd:
                _current_cmd.cancel()
        finally:
            self._clients.discard(websocket)
            if _recv_task and not _recv_task.done():
                _recv_task.cancel()

    async def _dispatch(self, ws, msg: dict) -> None:
        """Aiguille un message de la page selon son `type` (cmd, complete, status, scan_confirm…)."""
        t = msg.get("type")
        if t not in ("cmd", "complete", "status", "cols", "opacity"):
            _applog.info("page : %s %s", t, json.dumps({k: v for k, v in msg.items() if k != "type"},
                                                        ensure_ascii=False)[:300])
        if t == "cmd":
            src = msg.get("src") or "saisie"
            _applog.info("commande (%s) : %s", src, msg.get("text", "").strip())
            await self._handle_cmd(ws, msg.get("text", "").strip())
        elif t in ("settings_set", "settings_ship"):
            from uexinfo.overlay import settings_form as _sf
            line = (_sf.set_line(msg.get("key", ""), msg.get("value", "")) if t == "settings_set"
                    else _sf.ship_line(msg.get("action", ""), msg.get("name", ""), msg))
            if line:
                await self._handle_cmd(ws, line)
        elif t == "complete":
            await self._handle_complete(ws, msg.get("text", ""), msg.get("cursor", -1))
        elif t == "status":
            await self._send_status(ws)
        elif t == "opacity":
            await self._handle_opacity(msg.get("value", 0.76))
        elif t == "ui_mode":
            await self._handle_ui_mode(msg.get("value", ""))
        elif t == "settings_width":
            from uexinfo.overlay import settings_form as _sf
            if _sf.store_width(self.ctx.cfg, msg.get("value")):
                _settings.save(self.ctx.cfg)
        elif t == "cols":
            cols = max(40, int(msg.get("value", 100)))
            _fmt_mod.console._width = cols
        elif t == "scan_confirm":
            await self._handle_scan_confirm(ws, msg.get("data", {}))
        elif t == "scan_existing_save":
            await self._handle_scan_existing_save(ws, msg.get("data", {}))
        elif t == "sell_calc":
            await self._handle_sell_calc(ws, msg.get("data", {}))
        elif t == "trade_chosen":
            await self._handle_trade_chosen(msg.get("idx"))
        elif t == "terminal_buy_chosen":
            await self._handle_terminal_buy_chosen(ws, msg.get("data", {}))
        elif t == "mission_scan_confirm":
            await self._handle_mission_scan_confirm(ws, msg.get("data", {}))
        elif t == "mission_edit_confirm":
            await self._handle_mission_edit_confirm(ws, msg.get("data", {}))
        elif t == "mission_list_reload":
            # Recharger la liste après suppression/modification
            output, _ = await asyncio.get_event_loop().run_in_executor(
                None, self._exec_sync, "/mission list"
            )
            await ws.send(json.dumps({"type": "done"}))
            await self._send_status(ws)
        elif t == "open_file":
            # Captures d'écran seulement : jamais un exécutable ou un script (overlay/auth.py).
            from uexinfo.overlay.auth import openable
            target = openable(msg.get("path", ""))
            if target is None:
                print(f"[overlay] open_file refusé : {msg.get('path', '')!r}", flush=True)
            else:
                import os, subprocess, sys
                try:
                    abs_path = str(target)
                    print(f"[overlay] open_file: {abs_path}", flush=True)
                    if sys.platform == "win32":
                        os.startfile(abs_path)
                    elif sys.platform == "darwin":
                        subprocess.Popen(["open", abs_path])
                    else:
                        subprocess.Popen(["xdg-open", abs_path])
                except Exception as e:
                    print(f"[overlay] open_file error: {e}", flush=True)
        elif t == "history":
            await ws.send(json.dumps({"type": "history", "items": self._history}))
        elif t == "copy":
            _clipboard_win(msg.get("text", ""))

    # ── Exécution des commandes ───────────────────────────────────────────────

    async def _handle_cmd(self, ws, line: str) -> None:
        """Exécute une ligne de commande saisie dans la page.

        Gère les commandes de sortie, l'historique, l'écho, puis exécute la commande dans
        un thread en injectant les fonctions de sélection et de progression propres à ce
        client ; renvoie le rendu HTML et les messages spéciaux produits.
        """
        if not line:
            return

        # Commandes de sortie — tuer le process directement (le plus fiable)
        _parts = line.lower().strip().split()
        _tbc = "-tbc" in _parts
        if _parts and _parts[0] in _QUIT_CMDS:
            print(f"[overlay] Commande de sortie reçue : {line!r} → os._exit(0)", flush=True)
            try:
                await ws.send(json.dumps({"type": "quit"}))
                await asyncio.sleep(0.15)   # laisser le message partir
            except Exception:
                pass
            if self.on_quit:
                self.on_quit(tbc=_tbc)    # lance _shutdown dans un thread → os._exit(0)
                await asyncio.sleep(2)    # attendre le os._exit(0) du thread
            os._exit(0)  # fallback au cas où on_quit ne tue pas

        # Ligne affichée et mémorisée : les références « #type:id » d'un clic deviennent
        # le nom de l'objet (D11) ; la commande s'exécute, elle, sur la référence.
        try:
            from uexinfo.cli.choose import display_line
            original_line = display_line(line, self.ctx)
        except Exception:
            original_line = line

        # Mise à jour de l'historique en mémoire (navigation ↑/↓)
        if not self._history or self._history[0] != original_line:
            self._history.insert(0, original_line)
            if len(self._history) > 500:
                self._history.pop()

        # Écho
        await ws.send(json.dumps({"type": "echo", "text": original_line, "raw": line}))

        # Capturer la longueur de l'historique AVANT exec pour détecter les nouveaux scans
        prev_history_len = len(getattr(self.ctx, "scan_history", []))
        # Capturer l'id de last_trade_entries / last_terminal_buy_entries pour détecter une mise à jour
        prev_trade_id = id(getattr(self.ctx, "last_trade_entries", None))
        prev_tbuy_id  = id(getattr(self.ctx, "last_terminal_buy_entries", None))

        # Injecter select_fn pour ce websocket (permet aux commandes d'ouvrir
        # le sélecteur overlay au lieu du TUI terminal)
        self.ctx.select_fn = lambda items, title="", mode="multi", confirm_label="": \
            self._overlay_select_sync(ws, items, title, mode, confirm_label)

        # Injecter _overlay_send_fn : permet à /mission scan d'envoyer mission_scan_list
        _send_q: list[dict] = []
        self.ctx._overlay_send_fn = _send_q.append

        # Exécution dans un thread (bloquant) + streaming de progression
        loop = asyncio.get_event_loop()

        # Injecter _overlay_progress_fn : mise à jour de progression en place (thread-safe)
        def _sync_progress(pct: int, label: str, done: int, total: int) -> None:
            """Envoie à la page une mise à jour de la barre de progression (appelable depuis le thread de la commande)."""
            asyncio.run_coroutine_threadsafe(
                ws.send(json.dumps({
                    "type": "progress_update",
                    "pct": pct, "label": label,
                    "done": done, "total": total,
                })),
                loop,
            )
        self.ctx._overlay_progress_fn = _sync_progress

        import time as _tm
        _t0 = _tm.time()
        try:
            output, needs_status = await loop.run_in_executor(
                None, self._exec_sync, line
            )
        except asyncio.CancelledError:
            _applog.info("commande annulée : %s", line)
            raise

        # Générer HTML depuis les renderables capturés (ou fallback ANSI→HTML)
        from uexinfo.display.render_html import rich_renderables_to_html as _r2h
        renderables = _fmt_mod.console.flush_renderables()
        from uexinfo.display.ansi_html import ansi_to_html as _ansi_to_html
        try:
            html_output = _r2h(renderables) if renderables else _ansi_to_html(output)
        except Exception as e:
            # rendu HTML impossible : le texte brut plutôt qu'une page qui attend sans fin
            _applog.warning("rendu HTML de %s impossible : %s", line, e)
            html_output = _ansi_to_html(output)

        # Sauvegarder la commande + son output HTML dans l'historique persistant
        _history_mod.append(original_line, html_output=html_output)
        from uexinfo.applog import text_of
        _applog.info("réponse à %s (%.1f s) :\n%s", line, _tm.time() - _t0,
                     text_of(html_output) or "(vide)")

        self.ctx.select_fn = None
        self.ctx._overlay_send_fn = None
        self.ctx._overlay_progress_fn = None
        await ws.send(json.dumps({"type": "progress_done"}))

        # Messages "pré-output" : formulaires qui remplacent l'output (scan_log_inline)
        # Messages "post-output" : boutons/actions inline qui suivent le tableau (tout le reste)
        pre_types  = {"scan_log_inline"}
        pre_msgs   = [m for m in _send_q if m.get("type") in pre_types]
        post_msgs  = [m for m in _send_q if m.get("type") not in pre_types]

        for msg in pre_msgs:
            await ws.send(json.dumps(msg))

        # Pour /scan log, le formulaire inline remplace l'output texte
        is_scan_log = line.strip().lstrip("/").lower().startswith("scan log")
        if html_output and not is_scan_log:
            await ws.send(json.dumps({"type": "output_html", "html": html_output}))

        # Messages post-output : boutons d'action inline (mission_actions_inline, voyage_calc_result…)
        for msg in post_msgs:
            await ws.send(json.dumps(msg))

        if needs_status:
            await self._send_status(ws)

        await ws.send(json.dumps({"type": "done"}))

        # /game live | /game stop
        live_req = getattr(self.ctx, "_game_live", None)
        if live_req:
            self.ctx._game_live = None
            self._stop_game_live()
            if not live_req.get("stop"):
                self._game_live_task = asyncio.create_task(
                    self._game_live_loop(ws, live_req["path"], live_req.get("filter", "")))

        # Envoyer un éditeur pour chaque nouveau ScanResult (tous les types de scan)
        new_scans = getattr(self.ctx, "scan_history", [])[prev_history_len:]
        for result in new_scans:
            await self._send_scan_edit(ws, result)

        # Envoyer trade_pick si les résultats trade ont changé
        new_trade = getattr(self.ctx, "last_trade_entries", None)
        if new_trade is not None and id(new_trade) != prev_trade_id:
            await ws.send(json.dumps({"type": "trade_pick", **new_trade}))

        # Envoyer terminal_buy_pick si les entrées d'achat terminal ont changé
        new_tbuy = getattr(self.ctx, "last_terminal_buy_entries", None)
        if new_tbuy is not None and id(new_tbuy) != prev_tbuy_id:
            await ws.send(json.dumps({"type": "terminal_buy_pick", **new_tbuy}))

        # Envoyer les messages overlay mis en file par les commandes
        pending = getattr(self.ctx, "_overlay_msgs", [])
        for msg in pending:
            await ws.send(json.dumps(msg))
        self.ctx._overlay_msgs = []

        # Le vocabulaire de la page (noms reconnus, cliquables) change après un refresh,
        # un voyage, une mission, ou un vaisseau ajouté ou retiré : le renvoyer
        first = line.strip().lstrip("/").split()[0].lower() if line.strip() else ""
        if first in ("refresh", "r", "voyage", "v", "mission", "m",
                     "ship", "sh", "player", "p", "config", "c"):
            await self._send_vocab(ws)
        if first in ("ship", "sh", "player", "p", "config", "c", "auto"):
            from uexinfo.overlay import settings_form as _sf
            await ws.send(json.dumps(_sf.state(self.ctx)))   # formulaire des réglages à jour
        await self._push_contracts()                          # fenêtre Contrats à jour

    # ── Fenêtre Contrats (overlay/contracts_view.py, static/contracts.html) ──────

    async def _contracts_session(self, ws) -> None:
        """Session de la fenêtre Contrats : reçoit son état à la connexion et à chaque changement ;
        ses clics (`contracts_cmd`) sont exécutés par la fenêtre principale, comme un bouton."""
        self._contracts_clients.add(ws)
        try:
            await self._push_contracts(ws)
            async for raw in ws:
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if msg.get("type") == "contracts_get":
                    await self._push_contracts(ws)
                elif msg.get("type") == "contracts_cmd":
                    await self._contracts_cmd(ws, msg.get("text", ""))
        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            self._contracts_clients.discard(ws)

    async def _contracts_cmd(self, ws, text: str) -> None:
        """Commande d'un clic de la fenêtre Contrats → fenêtre principale (`run_cmd`), qui l'exécute
        comme un bouton (écho, sortie, journal). Seules les commandes de `contracts_view.allowed`."""
        from uexinfo.overlay.contracts_view import allowed
        text = (text or "").strip()
        if not allowed(text):
            _applog.warning("fenêtre Contrats : commande refusée %r", text[:200])
            return
        _applog.info("commande (fenêtre Contrats) : %s", text)
        mains = list(self._clients)
        if mains:
            await mains[0].send(json.dumps({"type": "run_cmd", "text": text, "src": "fenêtre Contrats"}))
        else:                                   # pas de fenêtre principale : exécutée ici
            await self._handle_cmd(ws, text)

    def _contracts_state(self) -> str:
        """Message `contracts` (JSON) : offres, meilleur lot, chemin."""
        import time as _t
        from uexinfo.overlay import contracts_view as _cv
        watch = getattr(self, "_contract_watch", None)
        scan = bool(watch is not None and watch.active)
        return json.dumps(_cv.state(self.ctx, _t.time(), scan), ensure_ascii=False)

    async def _push_contracts(self, only=None) -> None:
        """Envoie l'état à la fenêtre Contrats (`only`, sinon toutes celles ouvertes)."""
        targets = [only] if only is not None else list(self._contracts_clients)
        if not targets or not self.ctx:
            return
        try:
            msg = await asyncio.get_running_loop().run_in_executor(None, self._contracts_state)
        except Exception as e:
            _applog.warning("fenêtre Contrats : état non calculé : %s", e)
            return
        for w in targets:
            try:
                await w.send(msg)
            except Exception:
                self._contracts_clients.discard(w)

    def push_contracts_threadsafe(self) -> None:
        """Depuis un autre thread (lecture des offres) : fenêtre Contrats à jour."""
        if self._loop and self._contracts_clients:
            asyncio.run_coroutine_threadsafe(self._push_contracts(), self._loop)

    def _exec_sync(self, line: str) -> tuple[str, bool]:
        """Exécute la commande de façon bloquante, retourne (output_ansi_fallback, needs_status).

        Le rendu principal passe maintenant par CapturingConsole._renderables → HTML natif.
        L'ANSI est conservé en fallback (commandes non migrées, annulation, etc.).
        """
        _fmt_mod.console.reset_capture()

        needs_status = False
        try:
            result = run_command(line, self.ctx)
            needs_status = bool(result & _STATUS_CMDS) if result else False
        except Exception as exc:
            from rich.markup import escape as _esc
            _fmt_mod.console.print(f"[red]✗ Erreur : {_esc(str(exc))}[/red]")

        output = _fmt_mod.console.flush_ansi()
        return output.replace("\r\n", "\n").replace("\r", "\n").rstrip(), needs_status

    # ── Opacité ───────────────────────────────────────────────────────────────

    async def _handle_opacity(self, value: float) -> None:
        """Enregistre l'opacité choisie dans la page (bornée entre 0,10 et 0,99)."""
        try:
            v = round(max(0.10, min(0.99, float(value))), 2)
            self.ctx.cfg.setdefault("overlay", {})["opacity"] = v
            _settings.save(self.ctx.cfg)
        except Exception:
            pass

    async def _handle_ui_mode(self, value: str) -> None:
        """Enregistre le mode choisi dans la page : console, mixte ou souris."""
        from uexinfo.overlay.menus import MODES
        if value in MODES:
            self.ctx.cfg.setdefault("overlay", {})["mode"] = value
            _settings.save(self.ctx.cfg)

    # ── Statut ────────────────────────────────────────────────────────────────

    async def _send_status(self, ws) -> None:
        """Envoie la barre d'état : position, destination, distance, vaisseau, cargo, zone, shard, voyage actif et état des scans."""
        if not self.ctx:
            return
        p = self.ctx.player

        cargo = 0
        if p.active_ship:
            for s in p.ships:
                if s.name == p.active_ship:
                    cargo = s.scu or 0
                    break

        dist = None
        if p.location and p.destination and p.location != p.destination:
            try:
                # Lieux du graphe retrouvés par l'identifiant des terminaux (D11)
                from uexinfo.cli.commands.nav import _player_node
                graph = self.ctx.cache.transport_graph
                path = graph.find_shortest_path(
                    _player_node(self.ctx, graph), _player_node(self.ctx, graph, "destination")
                )
                if path is not None and path.total_distance is not None:
                    dist = round(path.total_distance, 1)
            except Exception:
                pass

        # Détection scans actifs
        import os as _os, time as _t
        # scan_log : le fichier log a-t-il changé depuis la dernière lecture ?
        scan_log = False
        try:
            log_path = self.ctx.cfg.get("scan", {}).get("sc_log_path", "")
            if log_path and _os.path.exists(log_path):
                mtime = _os.path.getmtime(log_path)
                last  = max(getattr(self.ctx, "log_last_mtime", 0) or 0,
                            float(self.ctx.cfg.get("scan", {}).get("log_seen_mtime", 0) or 0))
                scan_log = (mtime > last)
        except Exception:
            pass

        # scan_sc : y a-t-il de nouveaux screenshots depuis le dernier scan ?
        scan_sc = False
        try:
            from uexinfo.cli.commands.scan import _screenshots_dir, _IMAGE_SUFFIXES
            sc_dir  = _screenshots_dir(self.ctx)
            last_ts = getattr(self.ctx, "screenshots_last_seen_ts", 0.0) or 0.0
            if sc_dir.is_dir():
                if last_ts == 0.0:
                    # Première fois : initialiser sans signaler
                    self.ctx.screenshots_last_seen_ts = _t.time()
                else:
                    scan_sc = any(
                        p.stat().st_mtime > last_ts
                        for p in sc_dir.iterdir()
                        if p.suffix.lower() in _IMAGE_SUFFIXES
                    )
        except Exception:
            pass

        ships = [s.name for s in p.ships] if getattr(p, "ships", None) else []

        vm = getattr(self.ctx, "voyage_manager", None)
        active_voyage = vm.get_active() if vm else None
        voyage_name   = active_voyage.name if active_voyage else ""
        voyage_count  = len(active_voyage.mission_ids) if active_voyage else 0
        route_next = ""
        if active_voyage is not None:
            try:
                from uexinfo.cli.circuit import next_step
                route_next = next_step(self.ctx)
            except Exception:
                route_next = ""

        await ws.send(json.dumps({
            "type":          "status",
            "pos":           p.location    or "",
            "dest":          p.destination or "",
            "zone":          self._zone_label(p),
            "zone_status":   getattr(p, "zone_status", "") or "",
            "shard":         getattr(p, "shard", "") or "",
            "ship":          p.active_ship or "",
            "cargo":         cargo,
            "dist":          dist,
            "voyage_name":  voyage_name,
            "voyage_count": voyage_count,
            "route_next":   route_next,
            # ScanLog a la priorité : ScanSC ne clignote pas quand ScanLog est en attente
            "scan_sc":  scan_sc and not scan_log,
            "scan_log": scan_log,
            "ships":    ships,
            **self._balance_status(p),
            "offers_scan": bool(self._contract_watch is not None and self._contract_watch.active),
        }))

    def _balance_status(self, p) -> dict:
        """Solde (lu, ou estimé avec le Game.log) et gain de la session pour la barre d'état."""
        from uexinfo.gamelog.wallet import estimate
        value, approx = estimate(getattr(p, "balance", 0), getattr(p, "balance_ts", 0.0), self._wallet)
        gain = self._wallet.session_gain() if self._wallet else 0
        return {"balance": value, "balance_approx": approx, "balance_ts": getattr(p, "balance_ts", 0.0),
                "session_gain": round(gain)}

    def _zone_label(self, p) -> str:
        """Lieu lu dans le Game.log, affiché en gris après la position ; « » s'il n'apporte rien.

        Masqué s'il date d'une session précédente (avant la connexion au shard actuel) ou s'il
        désigne le lieu même de la position (« Seraphim Station » pour « Admin - Seraphim »).
        """
        zone = getattr(p, "zone", "") or ""
        if not zone or (p.shard_ts and (p.zone_ts or 0) < p.shard_ts):
            return ""
        if p.location_id:
            try:
                from uexinfo.names import place_trade_terminal
                t = place_trade_terminal(self.ctx.cache.terminals, zone)
                if t is not None and t.id == p.location_id:
                    return ""
            except Exception:
                pass
        return zone

    # ── Scan éditable ────────────────────────────────────────────────────────

    async def _send_scan_edit(self, ws, result) -> None:
        """Envoie les données d'un ScanResult pour édition dans l'overlay."""
        payload = self._scan_edit_payload(result)
        if payload is not None:
            await ws.send(json.dumps(payload))

    def _scan_edit_payload(self, result) -> dict | None:
        """Construit le message scan_log_inline pour un ScanResult (ou None si non applicable).

        Factorisé pour être diffusé à tous les clients (mode quick, hors du
        cycle requête/réponse d'une commande) sans dupliquer la construction
        par client.
        """
        from uexinfo.models.scan_result import ScanResult
        if not isinstance(result, ScanResult):
            return None

        # Encoder le crop de la région commodités en base64 (scans OCR uniquement)
        # Crop = (58%, 12%, 100%, 100%) — identique aux constantes de engine.py
        image_b64 = ""
        if result.image_path:
            try:
                import base64, io as _bio
                from pathlib import Path
                from PIL import Image as _PILImage
                img_path = Path(result.image_path)
                if img_path.is_file() and img_path.stat().st_size < 5 * 1024 * 1024:
                    _img = _PILImage.open(img_path)
                    _w, _h = _img.size
                    _crop = _img.crop((int(_w * 0.58), int(_h * 0.12), _w, _h))
                    _buf = _bio.BytesIO()
                    _crop.save(_buf, format="JPEG", quality=80)
                    image_b64 = "data:image/jpeg;base64," + base64.b64encode(_buf.getvalue()).decode()
            except Exception:
                pass

        # Récupérer les prix UEX de référence pour détection d'anomalies
        uex_ref = {}  # commodity_name.lower() → {"price_buy": N, "price_sell": N}
        try:
            cache = getattr(self.ctx, "cache", None)
            if cache:
                for comm in (cache.commodities or []):
                    uex_ref[comm.name.lower()] = {
                        "price_buy": comm.price_buy or 0,
                        "price_sell": comm.price_sell or 0,
                    }
        except Exception:
            pass

        is_sell = result.mode == "sell"
        ref_field = "price_sell" if is_sell else "price_buy"

        # Normalise les variantes d'apostrophe (courbe ’, accent grave `…) —
        # l'OCR peut rendre l'apostrophe de "E'tam" différemment de la vraie
        # (U+0027) chez UEX. Sans ça, une comparaison exacte échoue, et si en
        # plus commodity_id/price n'ont pas été détectés (fréquent sur un bien
        # illégal rare), la ligne disparaît silencieusement du tableau.
        from uexinfo.cli.commands.scan import _norm_apos

        # Filtrer les commodités OCR noise : nom inconnu UEX + prix nul
        known_names = {_norm_apos(n) for n in uex_ref.keys()}
        def _keep(c):
            """Vrai si la ligne scannée mérite d'être éditée : nom reconnu par UEX, prix lu, ou nom proche d'une commodité connue."""
            name_lc = _norm_apos(c.name.lower().strip())
            if not name_lc:
                return False
            in_uex = name_lc in known_names or c.commodity_id > 0
            # Garder si : nom reconnu UEX, OU prix non nul (joueur a un prix même si nom OCR imparfait)
            if in_uex or c.price > 0:
                return True
            # Dernier recours : correspondance floue (l'OCR a pu se tromper
            # sur autre chose qu'une apostrophe, ex: une lettre).
            try:
                from uexinfo.cli.commands.scan import _resolve_uex
                return _resolve_uex(c.name, cache.commodities if cache else [], c.commodity_id) is not None
            except Exception:
                return False

        commodities_filtered = [c for c in result.commodities if _keep(c)]

        data = {
            "terminal":    result.terminal,
            "mode":        result.mode,
            "source":      result.source,
            "validated":   result.validated,
            "image_b64":   image_b64,
            "commodities": [
                {
                    "name":         c.name,
                    "commodity_id": c.commodity_id,
                    "price":        c.price,
                    "quantity":     c.quantity,
                    "stock_status": c.stock_status,
                    "uex_price":    uex_ref.get(c.name.lower(), {}).get(ref_field, 0),
                    "confidence":   c.confidence,
                    "uex_pending":  c.uex_pending,
                    "name_confidence":     c.name_confidence,
                    "quantity_confidence": c.quantity_confidence,
                    "stock_confidence":    c.stock_confidence,
                    "price_confidence":    c.price_confidence,
                    "price_corrected":     c.price_corrected,
                    "quantity_corrected":  c.quantity_corrected,
                    "stock_corrected":     c.stock_corrected,
                    "terminal_mismatch":   c.terminal_mismatch,
                }
                for c in commodities_filtered
            ],
        }
        # Scans log validés → formulaire inline dans l'output (pas de panel plein-écran)
        return {"type": "scan_log_inline", "data": data}

    async def _handle_sell_calc(self, ws, data: dict) -> None:
        """Calcule, pour une liste libre (commodité, SCU) saisie dans le
        formulaire /trade vendre, le meilleur terminal de vente pour chaque
        commodité ainsi que le total si tout est vendu à la destination
        actuelle du joueur (souvent le meilleur compromis sans détour)."""
        from uexinfo.cli.commands.info import _find_commodity, _commodity_prices, _player_system
        from uexinfo.cli.commands.trade import _is_active_sell
        from uexinfo.cli.choose import terminal_by_id
        from uexinfo.cli.commands.nav import _player_node, _terminal_node

        ctx = self.ctx
        dest_name = (ctx.player.destination or "").strip()

        # Distances locales (graphe Dijkstra en mémoire — pas d'appel réseau,
        # sûr à faire dans ce handler async) pour départager les égalités de
        # prix par la proximité plutôt qu'un ordre arbitraire.
        player_sys = _player_system(ctx)
        graph = ctx.cache.transport_graph
        origin_node = _player_node(ctx, graph)
        dist_map = graph.find_all_distances(origin_node) if origin_node else {}

        def _proximity_key(r: dict) -> tuple:
            """Clé de tri des terminaux de vente : d'abord ceux du graphe par distance, puis ceux du même système, puis les autres."""
            t = terminal_by_id(ctx, r.get("id_terminal") or 0)
            node = _terminal_node(t, graph) if t is not None else None
            if node and node in dist_map:
                return (0, dist_map[node])
            same_sys = (r.get("star_system_name") or "").lower() == player_sys
            return (1, 0.0) if same_sys else (2, 0.0)

        rows_out: list[dict] = []
        total_best = 0.0
        total_dest = 0.0
        dest_covers_all = bool(dest_name)

        for item in data.get("items", []):
            name = (item.get("name") or "").strip()
            try:
                qty = int(item.get("qty") or 0)
            except (TypeError, ValueError):
                qty = 0
            if not name or qty <= 0:
                continue

            # Pas de liste possible ici (calcul hors commande) : seul un nom sûr est accepté
            c = _find_commodity(name, ctx, quiet=True, ask=False)
            if not c:
                rows_out.append({"name": name, "qty": qty, "error": "commodité introuvable"})
                dest_covers_all = False
                continue

            sell_rows = [r for r in _commodity_prices(c.id, ctx) if _is_active_sell(r)]
            if not sell_rows:
                rows_out.append({"name": c.name, "qty": qty, "error": "aucun acheteur"})
                dest_covers_all = False
                continue
            sell_rows.sort(key=lambda r: -(r.get("price_sell") or 0))

            # Égalité de prix entre plusieurs terminaux : celui affiché en
            # priorité est le plus proche du joueur (graphe local), pas le
            # premier rencontré — les autres restent listés pour le survol.
            best_price = sell_rows[0].get("price_sell") or 0
            tied = [r for r in sell_rows if (r.get("price_sell") or 0) == best_price]
            best = min(tied, key=_proximity_key) if len(tied) > 1 else tied[0]
            tied_terminals = (
                [r.get("terminal_name") for r in sorted(tied, key=_proximity_key)]
                if len(tied) > 1 else None
            )
            best_total = best_price * qty
            total_best += best_total

            dest_row = next(
                (r for r in sell_rows if (r.get("terminal_name") or "").lower() == dest_name.lower()),
                None,
            ) if dest_name else None
            dest_price = dest_row.get("price_sell") if dest_row else 0
            dest_total = (dest_price or 0) * qty
            total_dest += dest_total
            if not dest_row:
                dest_covers_all = False

            rows_out.append({
                "name": c.name, "qty": qty,
                "best_price": best_price, "best_total": best_total,
                "best_terminal": best.get("terminal_name"),
                "best_system": best.get("star_system_name"),
                "tied_terminals": tied_terminals,
                "dest_price": dest_price, "dest_total": dest_total,
            })

        await ws.send(json.dumps({
            "type": "sell_calc_result",
            "rows": rows_out,
            "total_best": total_best,
            "total_dest": total_dest if dest_name else None,
            "dest_terminal": dest_name,
            "dest_covers_all": dest_covers_all,
        }))

    async def _handle_scan_confirm(self, ws, data: dict) -> None:
        """Met à jour le ScanResult correspondant avec les valeurs éditées et persiste."""
        try:
            from uexinfo.models.scan_result import ScannedCommodity
            # Pour les scans inline (log), trouver le bon résultat par terminal+mode
            raw_terminal = (data.get("terminal") or "").strip()
            # Stripper le suffixe système "(Stanton)" ajouté pour désambiguïser
            import re as _re
            terminal_bare = _re.sub(r'\s*\([^)]+\)$', '', raw_terminal).strip()
            # orig_terminal = valeur au moment du rendu du formulaire (jamais éditée
            # par l'utilisateur) — sert de clé de recherche fiable dans scan_history,
            # contrairement au nom édité qui ne correspondra plus à rien si le
            # terminal détecté (OCR/log) était erroné et a été corrigé manuellement.
            orig_terminal = (data.get("orig_terminal") or raw_terminal).strip()
            terminal_key  = orig_terminal.lower()
            mode_key     = data.get("mode") or ""
            result       = None
            if terminal_key and mode_key:
                history = getattr(self.ctx, "scan_history", [])
                for r in reversed(history):
                    if r.terminal.lower() == terminal_key and r.mode == mode_key:
                        result = r
                        break
            if result is None:
                result = getattr(self.ctx, "last_scan", None)
            if result is None:
                return
            result.terminal = terminal_bare or result.terminal
            result.mode     = data.get("mode", result.mode)

            incoming = data.get("commodities", [])
            single_idx = data.get("single_idx")   # None = tout, int = une seule ligne

            if single_idx is not None:
                # MàJ d'une seule ligne par nom (l'index côté JS peut avoir changé)
                cd = incoming[single_idx] if single_idx < len(incoming) else None
                if cd:
                    name_q = (cd.get("name") or "").lower()
                    # Chercher par nom dans le résultat existant
                    target = next((c for c in result.commodities if c.name.lower() == name_q), None)
                    if target:
                        target.name         = cd.get("name", target.name)
                        target.price        = int(cd.get("price") or 0)
                        qty = cd.get("quantity")
                        target.quantity     = int(qty) if qty not in (None, "") else None
                        target.stock_status = int(cd.get("stock_status") or 0)
                    else:
                        # Nouvelle commodité ajoutée par l'utilisateur
                        qty = cd.get("quantity")
                        result.commodities.append(ScannedCommodity(
                            name=cd.get("name") or "",
                            commodity_id=0,
                            price=int(cd.get("price") or 0),
                            quantity=int(qty) if qty not in (None, "") else None,
                            stock_status=int(cd.get("stock_status") or 0),
                        ))
            else:
                # Valider tout : reconstruire la liste complète depuis les données reçues
                # Conserver les commodity_id des entrées existantes (match par nom)
                old_by_name = {c.name.lower(): c for c in result.commodities}
                new_comms = []
                for cd in incoming:
                    name = cd.get("name") or ""
                    if not name:
                        continue
                    old = old_by_name.get(name.lower())
                    sc = ScannedCommodity(
                        name=name,
                        commodity_id=old.commodity_id if old else 0,
                        price=int(cd.get("price") or 0),
                        quantity=int(cd["quantity"]) if cd.get("quantity") not in (None, "") else None,
                        stock_status=int(cd.get("stock_status") or 0),
                    )
                    new_comms.append(sc)
                result.commodities = new_comms

            # Résoudre les commodity_ids manquants via le cache UEX
            comm_name_to_id: dict[str, int] = {
                c.name.lower(): c.id
                for c in (getattr(self.ctx.cache, "commodities", None) or [])
                if c.id
            }
            for sc in result.commodities:
                if not sc.commodity_id:
                    found = comm_name_to_id.get(sc.name.lower().strip())
                    if found:
                        sc.commodity_id = found

            # Persister
            from uexinfo.cache.scan_prices import ScanPriceStore
            store = ScanPriceStore()
            # Migrer les anciennes clés name:xxx vers id-based si l'id est maintenant connu
            data = store._load()
            term_key = result.terminal.lower().strip()
            if term_key in data:
                term = data[term_key]
                to_migrate = [(k, v) for k, v in list(term.items()) if k.startswith("name:")]
                changed = False
                for old_key, entry in to_migrate:
                    cname = old_key[5:]  # strip "name:"
                    new_id = comm_name_to_id.get(cname)
                    if new_id:
                        new_key = str(new_id)
                        # Fusionner : garder la plus récente
                        existing = term.get(new_key)
                        if not existing or entry.get("timestamp", 0) >= existing.get("timestamp", 0):
                            entry["commodity_id"] = new_id
                            term[new_key] = entry
                        del term[old_key]
                        changed = True
                if changed:
                    data[term_key] = term
                    store._write(data)
            from uexinfo.cli.commands.scan import _terminal_store_key
            term_key_canonical = _terminal_store_key(result.terminal, self.ctx)
            store.save_result(result, terminal_key=term_key_canonical)
        except Exception as e:
            print(f"[overlay] scan_confirm error: {e}", flush=True)
            return

        # Confirmer la sauvegarde sans re-parser le log (évite doublon + saut de formulaire)
        try:
            await ws.send(json.dumps({"type": "done"}))
            await self._send_status(ws)
        except Exception:
            pass

    # ── Trade pick (choisir un trade → mission) ───────────────────────────────

    async def _handle_trade_chosen(self, idx) -> None:
        """Crée une mission simple à partir de la ligne de trade choisie."""
        entries_data = getattr(self.ctx, "last_trade_entries", None)
        if not entries_data:
            return
        try:
            entry = next((e for e in entries_data["entries"] if e["idx"] == idx), None)
            if not entry:
                return
            from uexinfo.models.mission import Mission, MissionObjective
            obj = MissionObjective(
                commodity=entry["name"],
                source=entries_data["origin"],
                destination=entries_data["dest"],
                quantity_scu=float(entry["qty"]) if entry.get("qty") else None,
            )
            name = f'{entry["name"]} {entries_data["origin"]}→{entries_data["dest"]}'
            mission = Mission(
                id=0,
                name=name[:45],
                reward_uec=int(entry["profit"]),
                objectives=[obj],
                source_raw="trade",
            )
            mm = getattr(self.ctx, "mission_manager", None)
            if mm:
                mm.add(mission)
                print(f"[overlay] Mission créée : {mission.name}", flush=True)
        except Exception as e:
            print(f"[overlay] trade_chosen error: {e}", flush=True)

    async def _handle_scan_existing_save(self, ws, data: dict) -> None:
        """Sauvegarde les modifications d'un formulaire scan_edit_existing."""
        try:
            from uexinfo.cache.scan_prices import ScanPriceStore
            store = ScanPriceStore()
            term_key = data.get("terminal") or ""
            rows = data.get("commodities") or []
            if not term_key:
                return

            # Construire le nouveau contenu du terminal
            raw = store._load()
            term_data: dict = {}
            for row in rows:
                cid_key  = row.get("cid_key") or ""
                name     = row.get("name") or ""
                mode     = row.get("mode") or "buy"
                price    = int(row.get("price") or 0)
                stock    = int(row.get("stock_status") or 0)
                qty      = row.get("quantity")
                # Récupérer l'entrée existante (même cid_key) ou en créer une
                stored_tk = row.get("stored_tk") or term_key
                existing  = (raw.get(stored_tk) or {}).get(cid_key, {}) if stored_tk in raw else {}
                entry     = dict(existing)
                entry["commodity_name"] = name
                # Résoudre commodity_id depuis le cache
                comm_name_to_id = {
                    c.name.lower(): c.id
                    for c in (getattr(self.ctx.cache, "commodities", None) or [])
                    if c.id
                }
                cid = existing.get("commodity_id") or comm_name_to_id.get(name.lower(), 0)
                entry["commodity_id"] = cid
                import time as _t
                entry["timestamp"] = _t.time()
                entry["validated"] = True
                if mode == "buy":
                    entry["price_buy"]   = price
                    entry["status_buy"]  = stock
                    if qty is not None:
                        entry["scu_buy"] = int(qty)
                    # Retirer l'ancien côté sell si ce n'est pas dans les données
                else:
                    entry["price_sell"]    = price
                    entry["status_sell"]   = stock
                    if qty is not None:
                        entry["scu_sell_stock"] = int(qty)
                        existing_max = entry.get("scu_sell_max") or 0
                        if int(qty) > existing_max:
                            entry["scu_sell_max"] = int(qty)

                final_key = str(cid) if cid else (cid_key or f"name:{name.lower()}")
                term_data[final_key] = entry

            # Remplacer TOUTES les entrées du terminal (toutes les clés candidates)
            for tk in list(raw.keys()):
                if tk == term_key or tk.replace(" ", "_") == term_key or term_key.replace("_", " ") == tk:
                    del raw[tk]
            raw[term_key] = term_data
            store._write(raw)

            # Invalider le cache prix pour ce terminal
            for k in list(getattr(self.ctx, "_price_cache", {}).keys()):
                if "tn_" in k or k.startswith("t"):
                    pass  # laisser — les données terminal viennent de l'API

            await ws.send(json.dumps({"type": "done"}))
            await self._send_status(ws)
        except Exception as e:
            print(f"[overlay] scan_existing_save error: {e}", flush=True)

    async def _handle_terminal_buy_chosen(self, ws, data: dict) -> None:
        """Crée une mission à partir d'une ligne Acheter sur place (terminal view)."""
        try:
            entries_data = getattr(self.ctx, "last_terminal_buy_entries", None)
            if not entries_data:
                return
            idx = data.get("idx", -1)
            qty = data.get("qty")
            entry = next((e for e in entries_data["entries"] if e["idx"] == idx), None)
            if not entry:
                return

            scu = int(qty) if qty else entry["qty"]
            profit = int((entry["price_sell"] - entry["price_buy"]) * scu)

            from uexinfo.models.mission import Mission, MissionObjective
            obj = MissionObjective(
                commodity=entry["name"],
                source=entries_data["origin"],
                destination=entry["dest"],
                quantity_scu=float(scu),
            )
            name = f'{entry["name"]} {entries_data["origin"]}→{entry["dest"]}'
            mission = Mission(
                id=0,
                name=name[:45],
                reward_uec=profit,
                objectives=[obj],
                source_raw="trade",
            )
            mm = getattr(self.ctx, "mission_manager", None)
            if mm:
                mm.add(mission)
                print(f"[overlay] Mission créée : {mission.name} ({scu} SCU, profit {profit})", flush=True)
                await self._send_status(ws)
        except Exception as e:
            print(f"[overlay] terminal_buy_chosen error: {e}", flush=True)

    # ── Mission edit confirm ───────────────────────────────────────────────────

    async def _handle_mission_edit_confirm(self, ws, data: dict) -> None:
        """Applique les modifications de missions envoyées par le formulaire overlay."""
        from uexinfo.models.mission import MissionObjective
        mm = self.ctx.mission_manager
        updated: list[int] = []
        to_check: list[int] = []

        for mdata in data.get("missions", []):
            mid = mdata.get("id")
            m = mm.get(str(mid))
            if not m:
                continue

            name = (mdata.get("name") or "").strip()
            if name:
                m.name = name

            try:
                r = int(str(mdata.get("reward") or "").replace(",", "").replace(" ", "") or "0")
                if r > 0:
                    m.reward_uec = r
            except (ValueError, TypeError):
                pass

            total_scu: float | None = None
            try:
                scu_raw = str(mdata.get("scu") or "").replace(",", ".").strip()
                if scu_raw:
                    total_scu = float(scu_raw)
            except (ValueError, TypeError):
                pass

            srcs = [s.strip() for s in mdata.get("sources", []) if s.strip()]
            dsts = [d.strip() for d in mdata.get("destinations", []) if d.strip()]

            if srcs or dsts:
                existing_commodity = next(
                    (o.commodity for o in m.objectives if o.commodity), None
                )
                # Lieux déjà reliés : gardés tels quels si leur nom n'a pas changé (D11)
                known = m.place_refs()
                n = max(len(srcs), len(dsts), 1)
                objs: list[MissionObjective] = []
                for k in range(n):
                    src = srcs[k] if k < len(srcs) else None
                    dst = dsts[k] if k < len(dsts) else None
                    qty = total_scu if k == 0 else None
                    objs.append(MissionObjective(
                        commodity=existing_commodity, source=src,
                        destination=dst, quantity_scu=qty,
                        source_ref=known.get(src), destination_ref=known.get(dst),
                    ))
                m.objectives = objs
            elif total_scu is not None and m.objectives:
                m.objectives[0].quantity_scu = total_scu

            from uexinfo.cli.places import ensure_mission_places
            if ensure_mission_places(m, self.ctx, ask=False):
                to_check.append(mid)
            mm.update(m)
            updated.append(mid)

        if updated:
            ids_str = ", ".join(f"#{i}" for i in updated)
            await ws.send(json.dumps({
                "type": "output",
                "ansi": f"\x1b[32m✓ {len(updated)} mission(s) modifiée(s) : {ids_str}\x1b[0m\n",
            }))
        if to_check:
            ids_str = ", ".join(f"#{i}" for i in to_check)
            await ws.send(json.dumps({
                "type": "output",
                "ansi": f"\x1b[33m⚠ Lieu à préciser pour {ids_str} — /mission lieux\x1b[0m\n",
            }))
        await ws.send(json.dumps({"type": "done"}))
        await self._send_status(ws)

    # ── Mission scan — sélection overlay ─────────────────────────────────────

    async def _handle_mission_scan_confirm(self, ws, data: dict) -> None:
        """Ajoute les missions sélectionnées au catalogue (et au voyage si demandé)."""
        files        = data.get("files", [])
        add_to_voyage = data.get("add_to_voyage", False)

        if not files or not self._screenshot_db:
            await ws.send(json.dumps({"type": "done"}))
            return

        loop = asyncio.get_event_loop()
        output, _ = await loop.run_in_executor(
            None, self._exec_mission_scan_add, files, add_to_voyage
        )

        if output:
            await ws.send(json.dumps({"type": "output", "ansi": output}))
        await ws.send(json.dumps({"type": "done"}))
        await self._send_status(ws)

    def _exec_mission_scan_add(self, files: list[str], add_to_voyage: bool) -> tuple[str, bool]:
        """Exécute l'ajout des missions sélectionnées (thread bloquant)."""
        with self._lock:
            _fmt_mod.console.reset_capture()
            try:
                from uexinfo.cache.mission_scan import entry_to_mission_result, source_raw_from_entry
                from uexinfo.models.mission import Mission

                entries = [
                    self._screenshot_db.get(f)
                    for f in files
                    if self._screenshot_db.has(f)
                ]
                entries = [e for e in entries if e and e.is_mission]

                if not entries:
                    _fmt_mod.console.print(f"[{_WARN_COLOR}]⚠ Aucune mission valide sélectionnée[/{_WARN_COLOR}]")
                else:
                    from uexinfo.cli.places import ensure_mission_places
                    mm = self.ctx.mission_manager
                    vm = self.ctx.voyage_manager
                    active = vm.get_active() if add_to_voyage else None
                    added  = 0
                    to_check = 0
                    for e in entries:
                        mr = entry_to_mission_result(e)
                        if mr is None:
                            continue
                        kwargs = mr.to_mission_kwargs()
                        kwargs["source_raw"] = source_raw_from_entry(e)
                        kwargs["scanned_at"] = e.file_mtime
                        m = Mission(id=0, **kwargs)
                        # Lieux sûrs seulement : pas de liste de choix possible ici (D11)
                        if ensure_mission_places(m, self.ctx, ask=False):
                            to_check += 1
                        mm.add(m)
                        added += 1
                        _fmt_mod.console.print(
                            f"  [green]✓[/green] [bold]#{m.id}[/bold] {m.name}"
                            f"  [{_DIM_COLOR}]{m.reward_uec:,} aUEC[/{_DIM_COLOR}]"
                        )
                        if active:
                            active.mission_ids.append(m.id)
                    if active and added:
                        vm.update(active)
                        _fmt_mod.console.print(
                            f"[green]✓ {added} mission(s) ajoutée(s) au catalogue "
                            f"et au voyage « {active.name} »[/green]"
                        )
                    elif added:
                        _fmt_mod.console.print(f"[green]✓ {added} mission(s) ajoutée(s) au catalogue[/green]")
                    if to_check:
                        _fmt_mod.console.print(
                            f"[{_WARN_COLOR}]⚠ {to_check} mission(s) avec un lieu à préciser "
                            f"— /mission lieux[/{_WARN_COLOR}]"
                        )

            except Exception as exc:
                _fmt_mod.console.print(f"[red]✗ Erreur : {exc}[/red]")

            output = _fmt_mod.console.flush_ansi()
        return output.replace("\r\n", "\n").replace("\r", "\n").rstrip(), True

    # ── Vocabulaire (annotation des termes connus) ────────────────────────────

    async def _send_vocab(self, ws) -> None:
        """Envoie la liste des termes connus pour annotation dans l'output."""
        cache = self.ctx.cache
        MIN = 3  # longueur minimale d'un terme

        def _loc(full_name: str) -> str:
            """Retire le préfixe service ('Admin - ', 'Shop - ', …)."""
            return full_name.rsplit(" - ", 1)[-1].strip()

        # Noms depuis la liste statique UEX + cache de prix API + scans joueur
        # (couvre les items saisonniers: "Year of the Rat Envelope", "Audio Visual Equipment"…)
        _price_cache = getattr(self.ctx, "_price_cache", None)
        _extra_comms: set[str] = set()
        if _price_cache is not None:
            for _entry in getattr(_price_cache, "_mem", {}).values():
                _data = _entry.get("data", [])
                if not isinstance(_data, list):
                    continue   # rd_* distances, cs_* containers, etc. — pas des listes de prix
                for _row in _data:
                    if not isinstance(_row, dict):
                        continue
                    _cn = _row.get("commodity_name")
                    if _cn and len(_cn) >= MIN:
                        _extra_comms.add(_cn)
        try:
            from uexinfo.cache.scan_prices import ScanPriceStore as _SPS
            for _term_data in _SPS()._load().values():
                for _entry in _term_data.values():
                    _cn = _entry.get("commodity_name")
                    if _cn and len(_cn) >= MIN:
                        _extra_comms.add(_cn)
        except Exception:
            pass
        commodities = sorted({
            c.name for c in (cache.commodities or [])
            if c.name and len(c.name) >= MIN
        } | _extra_comms)
        locations = sorted({
            name_variant
            for lst, attr in (
                (cache.star_systems, "name"),
                (cache.planets,      "name"),
                (cache.terminals,    "name"),
            )
            for obj in (lst or [])
            for raw in [getattr(obj, attr, None)]
            if raw and len(raw) >= MIN
            for name_variant in (
                # Pour les terminaux : émettre aussi le nom court (sans préfixe service)
                ([raw, _loc(raw)] if lst is cache.terminals else [raw])
            )
            if name_variant and len(name_variant) >= MIN
        })
        ships = sorted({
            s.name for s in (getattr(self.ctx.player, "ships", None) or [])
            if s.name and len(s.name) >= MIN
        })
        vm = getattr(self.ctx, "voyage_manager", None)
        voyages = sorted(vm.voyage_names()) if vm else []

        # Référence de chaque nom qui désigne un seul objet (D11) : le clic l'envoie
        # telle quelle. Planètes, systèmes et noms partagés n'en ont pas (le texte
        # exact part alors, et le serveur propose la liste s'il y a plusieurs objets).
        from uexinfo.names import get_index, ref as _ref
        idx = get_index(self.ctx)
        refs: dict[str, str] = {}
        for names, kinds in ((commodities, {"commodity"}),
                             (locations, {"terminal", "station", "city", "outpost"})):
            for n in names:
                found = idx.exact(n, kinds)
                if len(found) == 1:
                    refs[n] = _ref(found[0].kind, found[0].id)

        cmdhistory = self.ctx.cfg.get("overlay", {}).get("cmdhistory", 5)
        await ws.send(json.dumps({
            "type":        "vocab",
            "commodities": commodities,
            "locations":   locations,
            "ships":       ships,
            "voyages":     voyages,
            "refs":        refs,
            "cmdhistory":  cmdhistory,
            "terminals":   sorted({
                f"{_loc(t.name)} ({t.star_system_name})"
                for t in (cache.terminals or [])
                if t.star_system_name
            }),
        }))

    # ── Complétion ────────────────────────────────────────────────────────────

    async def _handle_complete(self, ws, text: str, cursor: int) -> None:
        """Calcule la complétion hors de la boucle asynchrone et renvoie les propositions à la page."""
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, self._complete_sync, text, cursor)
        await ws.send(json.dumps({"type": "completions",
                                   "common_prefix": result.get("common_prefix", ""),
                                   "items": result.get("items", [])}))

    def _complete_sync(self, text: str, cursor: int) -> dict:
        """Complétion contextuelle riche.

        Retourne {"common_prefix": str, "items": [{"value", "hint", "insert"}, ...]}.
        - value  : texte affiché dans la liste (lisible)
        - hint   : description courte (type, fabricant, etc.)
        - insert : texte à insérer à la place du mot courant
        """
        try:
            return self._complete_impl(text, cursor)
        except Exception as e:
            print(f"[overlay] complete error: {e}", flush=True)
            return {"common_prefix": "", "items": []}

    # ── Helpers complétion ────────────────────────────────────────────────────

    @staticmethod
    def _common_prefix(strings: list[str]) -> str:
        """Calcule le préfixe commun d'une liste de chaînes (insensible à la casse)."""
        if not strings:
            return ""
        ref = strings[0].lower()
        length = len(ref)
        for s in strings[1:]:
            s_lo = s.lower()
            length = min(length, len(s_lo))
            for i in range(length):
                if ref[i] != s_lo[i]:
                    length = i
                    break
        return strings[0][:length]

    @staticmethod
    def _mk(value: str, hint: str = "", insert: str = "") -> dict:
        """Une proposition de complétion : texte affiché, indice, et texte inséré (par défaut le même)."""
        return {"value": value, "hint": hint, "insert": insert or value}

    def _complete_impl(self, text: str, cursor: int) -> dict:
        """Propositions de complétion pour la ligne `text`, curseur en `cursor`.

        Selon la position : nom de commande, sous-commande, argument typé (lieu, commodité,
        vaisseau…), notation pointée ou `@lieu`.
        """
        from uexinfo.cli.completer_data import SUBS, NEXT_TYPE, CMD_HINTS
        from uexinfo.cli.commands import get_names

        cur    = cursor if cursor >= 0 else len(text)
        before = text[:cur]

        # ── Extraire le mot courant et le préfixe de ligne ────────────────
        if before.endswith(" "):
            current_word = ""
            line_prefix  = before
        else:
            parts        = before.rsplit(" ", 1)
            current_word = parts[-1] if parts else ""
            line_prefix  = (parts[0] + " ") if len(parts) > 1 else ""

        q = current_word.lower().lstrip("/")

        # ── Déterminer la commande racine et la profondeur ─────────────────
        tokens = before.strip().split()
        cmd    = tokens[0].lstrip("/").lower() if tokens else ""
        depth  = len(tokens) - (0 if before.endswith(" ") else 1)
        # sous-commande déjà tapée (depth≥1)
        sub1   = tokens[1].lower() if len(tokens) > 1 else ""

        # ── Candidats selon le contexte ───────────────────────────────────
        candidates: list[dict] = []

        # — Cas @ : complétion des lieux (@local, @dest, @NomTerminal) ————————
        if current_word.startswith("@"):
            from uexinfo.cache.data_manager import _loc_short as _ls
            loc_q = current_word[1:].lower().replace("_", " ")
            at_items: list[dict] = []
            for shortcut, hint in [("@local", "position courante"),
                                   ("@dest",  "destination joueur")]:
                if not loc_q or shortcut[1:].startswith(loc_q):
                    at_items.append(self._mk(shortcut, hint, shortcut))
            if self.ctx and self.ctx.cache:
                seen_shorts: set[str] = set()
                for t in (self.ctx.cache.terminals or []):
                    name = t.name or ""
                    if not name:
                        continue
                    short = _ls(name)          # "Admin - CRU-L5" → "CRU-L5"
                    if short in seen_shorts:
                        continue
                    seen_shorts.add(short)
                    sl = short.lower()
                    if loc_q and not (sl.startswith(loc_q) or loc_q in sl):
                        continue
                    system = getattr(t, "star_system_name", "") or ""
                    at_items.append(self._mk(
                        f"@{short}", f"terminal · {system}",
                        f"@{short.replace(' ', '_')}",
                    ))
            at_items = at_items[:40]
            cp = self._common_prefix([c["insert"] for c in at_items]) if at_items else ""
            return {"common_prefix": cp, "items": at_items}

        # — Cas 0 : notation pointée dans le mot courant (RSI.hermes, ship.anvil) ——
        if current_word and "." in current_word and not current_word.startswith("/"):
            dot_items = self._complete_dotted(current_word)
            if dot_items is not None:
                cp = self._common_prefix([c["insert"] for c in dot_items]) if dot_items else ""
                return {"common_prefix": cp, "items": dot_items}

        # — Cas 1 : ligne vide ou saisie d'une commande (commence par /) ——
        if not tokens or (len(tokens) == 1 and not before.endswith(" ")):
            # Commandes enregistrées
            for name in sorted(get_names()):
                hint = CMD_HINTS.get(name, "")
                candidates.append(self._mk(f"/{name}", hint, f"/{name}"))
            # Lieux, commodités, vaisseaux (saisie libre sans /)
            if current_word and not current_word.startswith("/"):
                candidates += self._dyn_any(current_word)

        # — Cas 2 : après une commande connue ——————————————————————————————
        elif depth == 1 and before.endswith(" "):
            ctx_key = cmd
            for sub, hint in SUBS.get(ctx_key, []):
                candidates.append(self._mk(sub, hint, sub))
            ntype = NEXT_TYPE.get(ctx_key)
            if ntype:
                candidates += self._dyn_typed(ntype, q)

        # — Cas 3 : tapé le début de la sous-commande ——————————————————————
        elif depth == 1 and not before.endswith(" "):
            ctx_key = cmd
            for sub, hint in SUBS.get(ctx_key, []):
                candidates.append(self._mk(sub, hint, sub))
            ntype = NEXT_TYPE.get(ctx_key)
            if ntype:
                candidates += self._dyn_typed(ntype, q)

        # — Cas 4 : profondeur 2+ ——————————————————————————————————————————
        # Clé de contexte = tous les tokens déjà complets (pas seulement les 2
        # premiers) — sinon les entrées à 3+ niveaux de SUBS (ex: "config scan
        # mode", "config version use") ne sont jamais atteintes.
        else:
            # tokens[0] garde le "/" d'origine (ex: "/config") — cmd est déjà
            # nettoyé, on l'utilise pour le premier segment de la clé.
            ctx_key2 = " ".join([cmd] + tokens[1:depth])
            subs2    = SUBS.get(ctx_key2, [])
            ntype2   = NEXT_TYPE.get(ctx_key2) or NEXT_TYPE.get(cmd)
            for sub, hint in subs2:
                candidates.append(self._mk(sub, hint, sub))
            if ntype2:
                candidates += self._dyn_typed(ntype2, q)

        # ── Filtrage et tri : préfixe d'abord, sous-chaîne ensuite ────────
        if q:
            prefix_m  = [c for c in candidates
                         if c["insert"].lower().startswith(q)]
            contain_m = [c for c in candidates
                         if q in c["insert"].lower()
                         and not c["insert"].lower().startswith(q)]
            filtered = prefix_m + contain_m
        else:
            filtered = candidates

        # Dédupliquer sur insert
        seen: set[str] = set()
        deduped: list[dict] = []
        for c in filtered:
            key = c["insert"].lower()
            if key not in seen:
                seen.add(key)
                deduped.append(c)

        items = deduped[:40]

        # ── Préfixe commun des inserts ────────────────────────────────────
        cp = self._common_prefix([c["insert"] for c in items]) if items else ""

        return {"common_prefix": cp, "items": items}

    def _dyn_any(self, q: str) -> list[dict]:
        """Retourne terminaux + commodités + vaisseaux du joueur pour la saisie libre."""
        results: list[dict] = []
        results += self._dyn_typed("any", q)
        return results

    def _complete_dotted(self, word: str) -> list[dict] | None:
        """Complétion contextuelle pour la notation pointée.

        Préfixes reconnus :
          ship.<mfr|nom>      → vaisseaux filtrés par fabricant / nom
          <ABBREV>.<nom>      → vaisseaux du fabricant (RSI.hermes, DRAK.cutlass…)
          commodity.<nom>     → commodités

        Retourne None si le préfixe n'est pas reconnu (délègue au moteur normal).
        """
        from uexinfo.cli.completer_data import MFR_ABBREV

        parts   = word.split(".", 1)
        pfx_raw = parts[0]                             # casse d'origine pour l'insert
        pfx     = pfx_raw.lower().replace("_", " ").strip()
        sfx     = parts[1].lower().replace("_", " ").strip() if len(parts) > 1 else ""

        # ── Vaisseaux ──────────────────────────────────────────────────────────
        is_ship   = pfx in ("ship", "vaisseau", "s")
        mfr_pfix  = MFR_ABBREV.get(pfx)   # ex: "rsi" → "robert"

        if is_ship or mfr_pfix is not None:
            if not self.ctx or not self.ctx.cache:
                return []
            results: list[dict] = []
            for v in (self.ctx.cache.vehicles or []):
                vname = getattr(v, "name_full", "") or getattr(v, "name", "") or ""
                if not vname:
                    continue
                mfr = (getattr(v, "manufacturer", "") or "").lower()
                # Filtrer par fabricant si abréviation connue
                if mfr_pfix and not mfr.startswith(mfr_pfix):
                    continue
                # Filtrer par nom si suffixe présent
                if sfx:
                    vl = vname.lower()
                    if not (vl.startswith(sfx)
                            or sfx in vl
                            or any(w.startswith(sfx.split()[0]) for w in vl.split() if sfx.split())):
                        continue
                # Insert = nom seul (sans le préfixe dot) pour ne pas polluer /ship add etc.
                insert = vname.replace(" ", "_")
                hint   = f"vaisseau · {mfr.title()}" if mfr else "vaisseau"
                results.append(self._mk(vname, hint, insert))
            return sorted(results, key=lambda c: c["value"].lower())[:40]

        # ── Commodités ─────────────────────────────────────────────────────────
        if pfx in ("commodity", "com", "commodité"):
            if not self.ctx or not self.ctx.cache:
                return []
            results = []
            for c in (self.ctx.cache.commodities or []):
                cname = c.name or ""
                kind  = getattr(c, "kind", "") or "commodité"
                if sfx and not (cname.lower().startswith(sfx) or sfx in cname.lower()):
                    continue
                insert = f"{pfx_raw}.{cname.replace(' ', '_')}"
                results.append(self._mk(cname, kind, insert))
            return results[:40]

        return None  # préfixe non reconnu → déléguer au moteur normal

    def _dyn_typed(self, ntype: str, q: str) -> list[dict]:
        """Retourne des suggestions dynamiques selon le type attendu."""
        if not self.ctx:
            return []
        results: list[dict] = []

        do_loc    = ntype in ("location", "terminal", "any")
        do_com    = ntype in ("commodity", "any")
        do_veh    = ntype in ("vehicle", "any")
        do_ship   = ntype == "any"  # vaisseaux joueur en priorité dans "any"
        do_sys    = ntype == "system"
        do_sel_loc = ntype == "sel_loc"

        # — Systèmes stellaires (pour /explore) ————————————————————————————
        if do_sys and self.ctx.cache:
            for s in (self.ctx.cache.star_systems or []):
                name = getattr(s, "name", "") or ""
                if not name:
                    continue
                insert = name.lower().replace(" ", "_")
                results.append(self._mk(name, "système stellaire", insert))

        # — Vaisseaux du joueur (priorité dans "any") ——————————————————————
        player_ship_names: set[str] = set()
        if do_ship:
            player = getattr(self.ctx, "player", None)
            if player:
                for s in (getattr(player, "ships", None) or []):
                    name = getattr(s, "name", "") or ""
                    if not name:
                        continue
                    player_ship_names.add(name.lower())
                    insert = name.replace(" ", "_")
                    results.append(self._mk(name, "vaisseau joueur", insert))

        # — Terminaux / lieux ——————————————————————————————————————————————
        # UNE ligne par lieu (station, ville…) : le nom du lieu, et en indice le
        # terminal de commerce qui sera utilisé (règle c, uexinfo/names). Avant,
        # chaque nom court de terminal était proposé (« Seraphim » ET « Seraphim
        # Station » pour la même station) sans dire lequel permet le commerce.
        if do_loc and self.ctx.cache:
            from uexinfo.names import norm, terminal_group, terminal_priority
            q_lower = norm(q) if q else ""
            best_by_place: dict[str, object] = {}
            for t in (self.ctx.cache.terminals or []):
                if not t.name:
                    continue
                key = terminal_group(t)
                prev = best_by_place.get(key)
                if prev is None or terminal_priority(t) < terminal_priority(prev):
                    best_by_place[key] = t
            limit = 40 if q_lower else 80
            items = []
            for t in best_by_place.values():
                place = (getattr(t, "space_station_name", "") or getattr(t, "city_name", "")
                         or t.name.rsplit(" - ", 1)[-1].strip())
                pl = norm(place)
                if q_lower and not (pl.startswith(q_lower) or q_lower in pl
                                    or q_lower in norm(t.name)):
                    continue
                system = getattr(t, "star_system_name", "") or ""
                trade = t.name if (getattr(t, "type", "") or "") == "commodity" else "pas de commerce"
                items.append(self._mk(place, f"{trade} · {system}", place.replace(" ", "_")))
            items.sort(key=lambda c: (not norm(c["value"]).startswith(q_lower), c["value"].lower()))
            results.extend(items[:limit])

        # — Commodités ——————————————————————————————————————————————————————
        if do_com and self.ctx.cache:
            q_lower = q.lower() if q else ""
            for c in (self.ctx.cache.commodities or []):
                name   = c.name or ""
                insert = name.replace(" ", "_")
                if q_lower and not (insert.lower().startswith(q_lower)
                                    or q_lower in insert.lower()):
                    continue
                kind = getattr(c, "kind", "") or "commodité"
                results.append(self._mk(name or insert, kind, insert))

        # — Noms de lieux (station/outpost/city) pour /select station|outpost|city ——
        if do_sel_loc and self.ctx.cache:
            q_lower = q.lower() if q else ""
            seen_sel: set[str] = set()
            for t in (self.ctx.cache.terminals or []):
                for field in ("space_station_name", "outpost_name", "city_name"):
                    lname = getattr(t, field, "") or ""
                    if not lname or lname in seen_sel:
                        continue
                    if q_lower and not (lname.lower().startswith(q_lower)
                                        or q_lower in lname.lower()):
                        continue
                    seen_sel.add(lname)
                    insert = lname.replace(" ", "_")
                    sys_name = getattr(t, "star_system_name", "") or ""
                    results.append(self._mk(lname, f"lieu · {sys_name}", insert))
                    if len(seen_sel) >= 60:
                        break
            if len(seen_sel) >= 60:
                pass  # limite atteinte, pas d'autre traitement nécessaire

        # — Catalogue complet vaisseaux (vehicle ou any) ———————————————————
        if do_veh and self.ctx.cache:
            q_lower   = q.lower() if q else ""
            veh_count = 0
            veh_limit = 50 if do_ship else 300
            for v in (self.ctx.cache.vehicles or []):
                name = getattr(v, "name_full", "") or getattr(v, "name", "") or ""
                if not name:
                    continue
                if name.lower() in player_ship_names:
                    continue
                insert = name.replace(" ", "_")
                if q_lower and not (insert.lower().startswith(q_lower)
                                    or q_lower in insert.lower()):
                    continue
                mfr = getattr(v, "manufacturer", "") or ""
                results.append(self._mk(name, f"vaisseau · {mfr}", insert))
                veh_count += 1
                if veh_count >= veh_limit:
                    break

        return results

    # ── Screenshot DB / OCR ───────────────────────────────────────────────────

    def _check_and_queue_screenshots(self) -> int:
        """Détecte les nouveaux screenshots et les soumet à l'OcrWorker.

        Retourne le nombre de nouveaux fichiers mis en queue.
        """
        if not self._ocr_worker or not self.ctx:
            return 0
        auto_ocr = self.ctx.cfg.get("scan", {}).get("auto_ocr", True)
        if not auto_ocr:
            return 0

        try:
            from uexinfo.cli.commands.scan import _screenshots_dir, _IMAGE_SUFFIXES
            sc_dir = _screenshots_dir(self.ctx)
            if not sc_dir.is_dir():
                return 0
            paths = [
                p for p in sc_dir.iterdir()
                if p.suffix.lower() in _IMAGE_SUFFIXES
            ]
            return self._ocr_worker.submit_many(paths)
        except Exception:
            return 0

    def _on_screenshot_processed(self, entry) -> None:
        """Callback OCR (depuis le thread worker) → broadcast WebSocket thread-safe."""
        if not self._loop or not self._clients:
            return
        # Compter les missions disponibles dans la fenêtre configurée
        try:
            import time as _t
            hours  = (self.ctx.cfg.get("scan", {}).get("hour", 2) if self.ctx else 2)
            since  = _t.time() - hours * 3600
            n_miss = len(self._screenshot_db.missions(since=since))
            n_term = len(self._screenshot_db.terminals(since=since))
        except Exception:
            n_miss, n_term = 0, 0

        pending = self._ocr_worker.qsize() if self._ocr_worker else 0
        msg = json.dumps({
            "type":     "screenshot_processed",
            "file":     entry.file,
            "sctype":   entry.type,
            "category": entry.category,
            "n_missions":  n_miss,
            "n_terminals": n_term,
            "errors":   entry.errors,
            "pending":  pending,
        })
        asyncio.run_coroutine_threadsafe(
            self._broadcast_raw(msg), self._loop
        )

    # ── /game live : suivi en direct de Game.log ─────────────────────────────

    def _stop_game_live(self) -> None:
        """Arrête le suivi en direct du Game.log s'il tourne."""
        task = getattr(self, "_game_live_task", None)
        if task and not task.done():
            task.cancel()
        self._game_live_task = None

    async def _game_live_loop(self, ws, path: str, needle: str) -> None:
        """Pousse les nouvelles lignes de Game.log (interprétées si possible) toutes les 0,5 s."""
        from uexinfo.gamelog.events import recognize
        from uexinfo.gamelog.follow import LogFollower, tail_lines
        from uexinfo.gamelog.lines import is_spam, parse_line

        needle_l = needle.lower()

        def _fmt(raw: str) -> dict:
            """Ligne du Game.log mise en forme pour la page : heure, type et résumé de l'événement reconnu."""
            ev = recognize(raw)
            ll = parse_line(raw)
            return {"ts": ll.ts.strftime("%H:%M:%S") if ll.ts else "",
                    "kind": ev.kind if ev else "", "summary": ev.summary if ev else "",
                    "verified": bool(ev and ev.verified), "raw": raw[:400]}

        def _keep(raw: str) -> bool:
            """Vrai si la ligne doit être montrée : non vide, pas du bruit, et contenant le filtre demandé."""
            return bool(raw.strip()) and not is_spam(raw) and (not needle_l or needle_l in raw.lower())

        loop = asyncio.get_event_loop()
        follower = LogFollower(path, from_end=True)
        try:
            await ws.send(json.dumps({"type": "game_live_start", "path": path, "filter": needle}))
            first = await loop.run_in_executor(None, tail_lines, path, 2000)
            batch = [_fmt(l) for l in first if _keep(l)][-15:]
            if batch:
                await ws.send(json.dumps({"type": "game_live", "lines": batch}))
            while True:
                lines = await loop.run_in_executor(None, follower.poll)
                batch = [_fmt(l) for l in lines if _keep(l)]
                if batch:
                    await ws.send(json.dumps({"type": "game_live", "lines": batch[-200:]}))
                await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            pass
        except Exception as e:  # fichier illisible, websocket fermé…
            print(f"[overlay] game live: {e}", flush=True)
        finally:
            try:
                await ws.send(json.dumps({"type": "game_live_end"}))
            except Exception:
                pass

    async def _broadcast_raw(self, msg: str) -> None:
        """Envoie un message brut JSON à tous les clients connectés."""
        for ws in list(self._clients):
            try:
                await ws.send(msg)
            except Exception:
                pass

    # ── Démarrage ─────────────────────────────────────────────────────────────

    async def _periodic_status(self) -> None:
        """Pousse le statut toutes les 10s — détecte les nouveaux screenshots sans interaction."""
        while True:
            await asyncio.sleep(10)
            if not self._clients or not self.ctx:
                continue
            # Soumettre les nouveaux screenshots à l'OCR worker
            n_queued = self._check_and_queue_screenshots()
            if n_queued > 0:
                await self._broadcast_raw(json.dumps({"type": "ocr_queued", "n": n_queued}))

            # Mode quick : vérifier le log SC-Datarunner et mettre à jour la position
            if self.ctx.cfg.get("scan", {}).get("log", {}).get("autopos", "off") == "quick":
                try:
                    from uexinfo.cli.commands.scan import check_log_auto
                    prev_history_len = len(getattr(self.ctx, "scan_history", []) or [])
                    check_log_auto(self.ctx)  # déclenche _apply_autopos si terminal détecté

                    # Présenter chaque scan "log" dès sa détection, validé ou non
                    # (comportement d'origine) — les règles de gestion
                    # (_apply_smart_rules, appelées dans check_log_auto) signalent
                    # déjà les valeurs douteuses par couleur (confiance OCR par
                    # champ, corrections auto en violet, commodité absente du
                    # terminal en rouge), donc afficher tout de suite reste utile
                    # pour repérer une erreur AVANT l'envoi dans Datarunner, plutôt
                    # que de bloquer l'affichage jusqu'à validation.
                    new_scans = getattr(self.ctx, "scan_history", [])[prev_history_len:]
                    for result in new_scans:
                        payload = self._scan_edit_payload(result)
                        if payload is not None:
                            await self._broadcast_raw(json.dumps(payload))

                    pending = getattr(self.ctx, "_overlay_msgs", [])
                    if pending:
                        for msg in pending:
                            await self._broadcast_raw(json.dumps(msg))
                        self.ctx._overlay_msgs = []
                except Exception:
                    pass

            # Game.log (lecture seule, jamais d'écriture/hook) : lieu + statut de zone —
            # signal complémentaire à la position, seul moyen d'avoir de la visibilité
            # hors trading (en vol, en exploration). Pas de message dédié : la valeur
            # est relayée via le "status" périodique ci-dessous, au plus 10s de latence.
            #
            # "location" (Projected Start Location, calcul de route QT) fait autorité
            # pour le nom de lieu affiché — nom d'affichage exact du jeu, mis à jour
            # uniquement lors d'un calcul de route (valeur conservée entre deux calculs).
            #
            # "zone" (notification de juridiction/armistice) reste un CONTEXTE distinct,
            # jamais fusionné avec le nom de lieu — "Crusader Industries" y désigne la
            # compagnie/juridiction, pas la planète Crusader (même mot, sens différent).
            if self.ctx.cfg.get("gamelog", {}).get("enabled", "off") == "on":
                try:
                    log_path = _resolve_game_log_path(self.ctx.cfg)
                    if log_path:
                        from uexinfo.gamelog.reader import GameLogTail
                        from uexinfo.gamelog.parser import parse_lines
                        tail = GameLogTail(log_path)
                        # Au premier passage, le suivi de présence relit la session déjà lue
                        # (connexion, lieu actuel) sans rien annoncer.
                        seen = tail.read_seen() if self._presence is None else None
                        new_lines = tail.read_new()
                        events = parse_lines(new_lines) if new_lines else []

                        # Rattrapage shard uniquement : le shard PU n'est écrit qu'une
                        # fois par connexion ("<Join PU>") — si l'offset incrémental l'a
                        # déjà dépassé (log déjà tailé avant que cette fonctionnalité
                        # existe, ou avant un redémarrage de l'overlay), parse_new() ne le
                        # revoit plus tant que le jeu ne se reconnecte pas. Ne réinjecter
                        # que les événements "shard" du replay complet (une fois, tant que
                        # le shard est inconnu) — pas le reste (zone/qt_target/docking…),
                        # pour ne pas rejouer de vieux événements (arrivées, départs).
                        if not self.ctx.player.shard:
                            backfill = [e for e in tail.parse_all() if e.kind == "shard"]
                            if backfill:
                                events = events + backfill

                        loc_events = [e for e in events if e.kind == "location"]
                        if loc_events:
                            last = loc_events[-1]
                            self.ctx.player.zone = last.text
                            self.ctx.player.zone_ts = last.timestamp.timestamp()
                        zone_events = [e for e in events if e.kind == "zone"]
                        if zone_events:
                            last = zone_events[-1]
                            self.ctx.player.zone_status = last.text
                            self.ctx.player.zone_status_ts = last.timestamp.timestamp()

                        # Shard PU ("<Join PU> ... shard[...]") : un changement en cours
                        # de session (pas seulement au lancement) signale une reconnexion —
                        # utile pour repérer un shard HS/instable. Notification simple,
                        # pas un bandeau [MàJ]/[Ign] (rien à confirmer, c'est un fait).
                        shard_events = [e for e in events if e.kind == "shard"]
                        if shard_events:
                            last = shard_events[-1]
                            old_shard = self.ctx.player.shard
                            if last.text and last.text != old_shard:
                                self.ctx.player.shard = last.text
                                self.ctx.player.shard_ts = last.timestamp.timestamp()
                                if old_shard:
                                    await self._broadcast_raw(json.dumps({
                                        "type": "shard_changed",
                                        "new":  last.text,
                                        "old":  old_shard,
                                    }))

                        # Arrivée, hangar, posé, départ (gamelog/presence.py) : annoncés,
                        # et la position suit l'arrivée sans confirmation (D11 : par identifiant).
                        await self._presence_update(new_lines, seen)
                except Exception:
                    pass

            for ws in list(self._clients):
                try:
                    await self._send_status(ws)
                except Exception:
                    pass

    async def _presence_update(self, new_lines: list[str], seen: list[str] | None = None) -> None:
        """Annonce arrivées, hangars, posés, départs, morts et réveils lus dans les nouvelles lignes.

        `seen` : lignes déjà lues avant le lancement, rejouées sans annonce à la création du suivi
        (pseudo, connexion, lieu actuel : une mort à pied se reconnaît à l'apparition qui suit).
        À une arrivée ou un réveil, la position devient le terminal de commerce principal du lieu
        (`[gamelog] position = "auto"`, défaut), est proposée (`"propose"`) ou ne bouge pas (`"off"`).
        """
        from datetime import datetime, timezone
        from uexinfo.gamelog.events import recognize_all
        from uexinfo.gamelog.presence import PresenceTracker
        from uexinfo.gamelog.reader import load_zone_codes, save_zone_codes

        from uexinfo.gamelog.wallet import WalletTracker
        if self._presence is None:
            self._presence = PresenceTracker(known_codes=load_zone_codes())
            self._wallet = WalletTracker()
            if seen:
                old = recognize_all(seen)
                self._presence.feed(old)
                self._wallet.feed(old)
        known = len(self._presence.known_codes)
        now = datetime.now(timezone.utc).replace(tzinfo=None)     # heures du Game.log : UTC
        events = recognize_all(new_lines)
        self._wallet.feed(events)
        # contrats pris / terminés / échoués : chemin des livraisons (cli/circuit.py)
        for ev in events:
            if ev.kind not in ("notification", "mission_end"):
                continue
            try:
                from uexinfo.cli.circuit import contract_ended, contract_notice
                game_id = ev.data.get("mission_id", "")
                msg = (contract_ended(self.ctx, game_id, ev.data.get("completion", ""))
                       if ev.kind == "mission_end"
                       else contract_notice(self.ctx, ev.data.get("text", ""), game_id))
            except Exception as e:
                _applog.warning("contrat du Game.log non traité : %s", e)
                msg = None
            if msg:
                _applog.info("contrat : %s", msg)
                await self._broadcast_raw(json.dumps({"type": "presence", "kind": "info", "text": msg}))
        contract_seen = any(ev.kind in ("notification", "mission_end") for ev in events)
        notices = self._presence.feed(events) + self._presence.flush(now)
        if notices or contract_seen:
            asyncio.get_running_loop().call_later(0.5, lambda: asyncio.ensure_future(self._push_contracts()))
        if len(self._presence.known_codes) != known:
            save_zone_codes(self._presence.known_codes)

        mode = self.ctx.cfg.get("gamelog", {}).get("position", "auto")
        p = self.ctx.player
        for n in notices:
            _applog.info("jeu (%s) : %s", n.kind, n.text.strip())
            await self._broadcast_raw(json.dumps({"type": "presence", "kind": n.kind, "text": n.text}))
            # Lieu affiché à côté de la position : celui où l'on est, rien en vol ou après une mort
            # (le départ de route QT, plus ancien, ne doit pas rester affiché).
            if n.kind in ("arrival", "respawn", "regen", "departure", "death", "disconnect") and n.ts:
                p.zone = n.place if n.kind in ("arrival", "respawn", "regen") else ""
                p.zone_ts = n.ts.replace(tzinfo=timezone.utc).timestamp()
                self.ctx.cfg["player"] = p.to_config()
                from uexinfo.config import settings
                settings.save(self.ctx.cfg)
            if n.kind in ("arrival", "landed") and n.place:
                try:
                    from uexinfo.cli.circuit import arrived
                    done = arrived(self.ctx, n.place, n.system)
                except Exception as e:
                    _applog.warning("arrêt du chemin non suivi : %s", e)
                    done = None
                if done:
                    _applog.info("chemin : %s", done)
                    await self._broadcast_raw(json.dumps({"type": "presence", "kind": "info", "text": done}))
            if n.kind not in ("arrival", "respawn", "regen") or not n.place or mode == "off":
                continue
            from uexinfo.cli.choose import position_terminal
            from uexinfo.names import place_trade_terminal
            t = place_trade_terminal(self.ctx.cache.terminals, n.place, n.system)
            if t is None:
                await self._broadcast_raw(json.dumps({
                    "type": "presence", "kind": "info",
                    "text": f"   (aucun terminal de commerce connu à {n.place} : position inchangée)"}))
                continue
            current = position_terminal(self.ctx)
            if current is not None and current.id == t.id:
                continue
            if mode == "propose":
                await self._broadcast_raw(json.dumps({
                    "type": "location_confirm", "new": t.name,
                    "old": self.ctx.player.location or "", "source": "gamelog"}))
                continue
            from uexinfo.config import settings
            self.ctx.player.set_location(t.name, t.id)
            self.ctx.cfg["player"] = self.ctx.player.to_config()
            settings.save(self.ctx.cfg)
            await self._broadcast_raw(json.dumps({
                "type": "presence", "kind": "position", "text": f"   Position : {t.name}"}))

    async def serve(self, host: str = "localhost", port: int = 8090) -> None:
        """Sert les WebSockets sur `host:port` et pousse le statut périodiquement, sans fin."""
        from http import HTTPStatus
        from uexinfo.overlay.auth import token_ok

        def _check_token(connection, request):
            """Refuse la connexion (403) sans le jeton de cette instance : une page web ouverte ailleurs ne peut pas piloter l'overlay."""
            if not token_ok(request.path, self.token):
                return connection.respond(HTTPStatus.FORBIDDEN, "jeton absent ou invalide\n")
            return None

        async with websockets.serve(self.handler, host, port, process_request=_check_token):
            asyncio.create_task(self._periodic_status())
            threading.Thread(target=self._start_contract_watch, daemon=True, name="contract-watch-init").start()
            self._start_telemetry()
            await asyncio.Future()  # tourne indéfiniment

    def _start_telemetry(self) -> None:
        """Suit la télémétrie du jeu en lecture seule (`ctx.telemetry`) si `[gamelog] telemetry` est on."""
        if not self.ctx:
            return
        try:
            from uexinfo.telemetry.client import enabled, ensure_client
            if enabled(self.ctx.cfg):
                ensure_client(self.ctx)
        except Exception as exc:  # jamais bloquant pour l'overlay
            print(f"[overlay] télémétrie : {exc}", flush=True)

    def _start_contract_watch(self) -> None:
        """Prépare le mode scan des offres et l'expose aux commandes (`ctx.offers_scan`).

        Démarré au lancement seulement si `[contracts] auto_capture = "on"` ; sinon par le bouton
        ou `/mission offres on`. Windows seulement (fenêtre active, capture d'écran).
        """
        if not self.ctx:
            return
        self.ctx.offers_scan = self._offers_scan
        if str(self.ctx.cfg.get("contracts", {}).get("auto_capture", "off")).lower() == "on":
            print(f"[overlay] {self._offers_scan(True)}", flush=True)

    def _offers_scan(self, on: bool | None = None) -> str:
        """Met le mode scan des offres en marche (`True`), l'arrête (`False`) ou donne son état ; phrase d'état."""
        import sys
        if sys.platform != "win32":
            return "Mode scan des offres : Windows seulement (capture de la fenêtre du jeu)."
        try:
            if self._contract_watch is None and on:
                from uexinfo.cache import contract_catalog as cc
                from uexinfo.ocr.contract_watch import ContractWatcher, beep
                from uexinfo.applog import log_dir
                from uexinfo.cli.places import player_system
                from uexinfo.ocr.engine import TesseractEngine
                ccfg = self.ctx.cfg.get("contracts", {})
                on_read = beep if str(ccfg.get("beep", "on")).lower() != "off" else None
                self._contract_watch = ContractWatcher(
                    TesseractEngine(), cc.load_catalog(self.ctx.cfg), self._on_offers, self._on_offers_idle,
                    on_read, hotkey=str(ccfg.get("hotkey", "") or ""),
                    read_on_click=str(ccfg.get("read_on_click", "on")).lower() != "off",
                    keep_images=int(ccfg.get("keep_images", 30) or 0),
                    images_dir=log_dir() / "offres",
                    system_fn=lambda: player_system(self.ctx))
                # moisson gardée sur disque : une relance d'uexinfo la retrouve ; tableau partagé
                # avec les contrats pris (cli/circuit.py), qui peut l'avoir déjà relu
                from uexinfo.cli.circuit import board as _shared_board
                n_before = getattr(self.ctx, "offers_board", None) is None
                board = _shared_board(self.ctx)
                self._contract_watch.board = board
                if n_before and board.offers:
                    _applog.info("offres reprises du disque : %d", len(board.offers))
            w = self._contract_watch
            if w is not None and on is not None:
                w.start() if on else w.stop()
        except Exception as e:
            return f"Mode scan des offres indisponible : {e}"
        if self._contract_watch is not None and self._contract_watch.active:
            from uexinfo.applog import path as _log_path
            where = f" Journal : {_log_path()}" if _log_path() else ""
            w = self._contract_watch
            how = (f"clique sur une offre ou appuie sur {w.hotkey.upper()} quand elle est affichée"
                   if w.hotkey and w.read_on_click else
                   f"appuie sur {w.hotkey.upper()} quand une offre est affichée" if w.hotkey else
                   "clique sur les offres")
            return (f"Mode scan des offres en marche : ouvre Contrats (onglet OFFERS) et {how}. "
                    "Arrêt : /mission offres off." + where)
        return "Mode scan des offres arrêté."

    def _on_offers_idle(self) -> None:
        """Mode scan arrêté seul (20 min sans écran Contrats) : prévenir le joueur."""
        if self._loop:
            msg = json.dumps({"type": "presence", "kind": "info",
                              "text": "Mode scan des offres arrêté (20 min sans écran Contrats)."})
            asyncio.run_coroutine_threadsafe(self._broadcast_raw(msg), self._loop)
            self.push_contracts_threadsafe()

    def _on_offers(self, board) -> None:
        """Tableau des offres mis à jour (thread de lecture) → encart de l'overlay."""
        if not self._loop:
            return
        import time as _t
        board.save()
        from uexinfo.cli.places import player_places
        msg = json.dumps({"type": "offers", "html": board.html(_t.time(), *player_places(self.ctx))})
        asyncio.run_coroutine_threadsafe(self._broadcast_raw(msg), self._loop)
        self.push_contracts_threadsafe()

    def start_background(self, host: str = "localhost", port: int = 8090) -> None:
        """Lance le serveur WebSocket dans un thread daemon."""
        ready = threading.Event()

        def _run() -> None:
            """Thread du serveur : crée sa boucle asyncio, signale qu'elle est prête, puis sert."""
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            self._loop = loop
            ready.set()
            loop.run_until_complete(self.serve(host, port))

        t = threading.Thread(target=_run, daemon=True, name="overlay-ws")
        t.start()
        ready.wait(timeout=5)

    # ── Sélecteur interactif (appelé depuis le thread executor) ──────────────

    def _overlay_select_sync(
        self,
        ws,
        items: list,        # list[SelectItem]
        title: str,
        mode: str,
        confirm_label: str = "",
    ) -> list | None:
        """Envoie la liste au JS et attend la réponse (bloquant dans le thread exec)."""
        if self._loop is None:
            return None

        # Construire le message
        select_msg = json.dumps({
            "type":  "select",
            "mode":  mode,
            "title": title,
            "confirm_label": confirm_label,
            "items": [
                {"idx": i, "label": it.label, "meta": it.meta,
                 "selected": bool(getattr(it, "selected", False))}
                for i, it in enumerate(items)
            ],
        })

        # Envoyer depuis le thread asyncio
        self._select_event.clear()
        self._select_indices = None
        future = asyncio.run_coroutine_threadsafe(
            ws.send(select_msg), self._loop
        )
        try:
            future.result(timeout=5)
        except Exception:
            return None

        # Attendre la réponse JS (2 min max)
        if not self._select_event.wait(timeout=120):
            return None   # timeout

        indices = self._select_indices  # None si annulé
        if indices is None:
            return None
        return [items[i] for i in indices if 0 <= i < len(items)]
