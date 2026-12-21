"""Package overlay — console HTML/WebSocket par-dessus Star Citizen.

Point d'entrée : run_overlay(hotkey, port)
Architecture :
  - server.py  : serveur WebSocket asyncio (exécute les commandes CLI)
  - static/index.html : interface HTML + CSS + JS (ANSI → HTML, barre de statut,
                        complétion, historique, clics sur les mots, menu contextuel)
"""
from __future__ import annotations

import ctypes
import os
from pathlib import Path
import signal
import sys
import threading
import time

import uexinfo.config.settings as _settings


def _copy_clipboard_unix(text: str) -> bool:
    """Copie text dans le presse-papiers hors Windows : wl-copy (Wayland), sinon xclip ou xsel."""
    import shutil
    import subprocess
    for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
        if not shutil.which(cmd[0]):
            continue
        try:
            # Ces outils restent en arrière-plan pour servir le presse-papiers : pas de
            # capture de leur sortie, sinon run() attendrait leur fin.
            subprocess.run(cmd, input=text.encode("utf-8"), stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=8, check=True)
            return True
        except Exception as exc:
            print(f"[overlay] clipboard error ({cmd[0]}): {exc}", flush=True)
    print("[overlay] Presse-papiers indisponible : installer xclip ou wl-clipboard", flush=True)
    return False


def _force_focus(title: str = "UEXInfo") -> None:
    """Force le focus OS sur la fenêtre PyWebView (Windows uniquement).

    SetForegroundWindow est bloqué par Windows quand l'appelant n'est pas
    l'app au premier plan. L'astuce classique : simuler un appui Alt pour
    débloquer le verrou, puis SetForegroundWindow.
    """
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, title)
        if not hwnd:
            return
        # Débloquer le vol de focus via Alt simulé
        VK_MENU = 0x12
        KEYEVENTF_KEYUP = 0x0002
        user32.keybd_event(VK_MENU, 0, 0, 0)            # Alt ↓
        user32.SetForegroundWindow(hwnd)
        user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)  # Alt ↑
    except Exception:
        pass


def start_hotkey(hotkey_str: str, callback, hk_id: int):
    """Raccourci clavier global (fonctionne aussi quand Star Citizen est au premier plan) ; renvoie
    l'écouteur (méthode `stop()`), ou None si le raccourci est vide ou n'a pu être posé.

    Windows : RegisterHotKey (le jeu ne reçoit pas la touche) ; ailleurs : pynput GlobalHotKeys.
    """
    if not hotkey_str:
        return None
    try:
        if sys.platform == "win32":
            key, mods = _Win32HotkeyListener.parse(hotkey_str)
            listener = _Win32HotkeyListener(key, callback, mods, hk_id)
        else:
            from pynput import keyboard
            listener = keyboard.GlobalHotKeys({_parse_hotkey(hotkey_str): callback})
        listener.start()
        return listener
    except Exception as e:
        print(f"[overlay] raccourci {hotkey_str!r} indisponible : {e}", flush=True)
        return None


def _parse_hotkey(hotkey_str: str) -> str:
    """Convertir 'alt+shift+u' → '<alt>+<shift>+u' (format pynput)."""
    parts = []
    for part in hotkey_str.lower().split("+"):
        part = part.strip()
        if part in ("alt", "alt_l", "alt_r"):
            parts.append("<alt>")
        elif part in ("shift", "shift_l", "shift_r"):
            parts.append("<shift>")
        elif part in ("ctrl", "ctrl_l", "ctrl_r", "control"):
            parts.append("<ctrl>")
        elif part in ("win", "super", "cmd"):
            parts.append("<cmd>")
        elif len(part) == 1:
            parts.append(part)
        else:
            parts.append(f"<{part}>")
    return "+".join(parts)


def _load_html(port: int, token: str = "") -> str:
    """Lire index.html, y insérer le mode souris (menu.css, menu.js), les réglages en
    formulaire (settings.css, settings.js), le port et le jeton WebSocket."""
    from pathlib import Path
    static = Path(__file__).parent / "static"
    html = (static / "index.html").read_text(encoding="utf-8")
    for marker, name in (("/*__MENU_CSS__*/", "menu.css"), ("/*__MENU_JS__*/", "menu.js"),
                         ("/*__SETTINGS_CSS__*/", "settings.css"),
                         ("/*__SETTINGS_JS__*/", "settings.js")):
        html = html.replace(marker, (static / name).read_text(encoding="utf-8"))
    return html.replace("__WS_PORT__", str(port)).replace("__WS_TOKEN__", token)


CONTRACTS_TITLE = "UEXInfo — Contrats"


def _load_contracts_html(port: int, token: str = "", tab: str = "") -> str:
    """Page de la fenêtre Contrats (`static/contracts.html`) avec port, jeton et onglet de départ."""
    from pathlib import Path
    html = (Path(__file__).parent / "static" / "contracts.html").read_text(encoding="utf-8")
    tab = tab if tab in ("offres", "lot", "chemin") else "offres"
    return html.replace("__WS_PORT__", str(port)).replace("__WS_TOKEN__", token).replace("__TAB__", tab)


class _WindowApi:
    """API JS exposée à PyWebView pour déplacer la fenêtre frameless."""

    def __init__(self) -> None:
        """La fenêtre est rattachée après sa création, par `set_window()`."""
        self._win = None
        # Hors Windows, rien ne permet d'interroger la fenêtre : on retient son état.
        self._visible = True

    def set_window(self, win) -> None:
        """Rattache la fenêtre PyWebView que l'API pilote."""
        self._win = win

    def move(self, x: int, y: int) -> None:
        """Déplace la fenêtre (appelé par la page pendant un glisser)."""
        if self._win:
            try:
                self._win.move(int(x), int(y))
            except Exception:
                pass

    def resize(self, w: int, h: int) -> dict:
        """Redimensionne la fenêtre, 200 × 200 px au minimum ; renvoie la taille appliquée."""
        w, h = max(200, int(w)), max(200, int(h))
        if self._win:
            try:
                self._win.resize(w, h)
            except Exception:
                pass
        return {"w": w, "h": h}

    def get_size(self) -> dict:
        """Retourne les dimensions actuelles telles que PyWebView les connaît."""
        if self._win:
            try:
                return {"w": int(self._win.width), "h": int(self._win.height)}
            except Exception:
                pass
        return {"w": 500, "h": 880}

    def begin_drag(self) -> bool:
        """Hors Windows : confie le déplacement de la fenêtre au gestionnaire de fenêtres
        (GTK `begin_move_drag`), appelé par la page au clic sur la barre de titre.

        C'est le seul moyen qui marche aussi sous Wayland, où une application ne peut pas
        placer elle-même sa fenêtre ; sous X11, il évite de dépendre de `window.screenX`,
        que WebKitGTK ne fournit pas toujours. Renvoie False si ce n'est pas possible :
        la page déplace alors la fenêtre elle-même.
        """
        gw = getattr(self._win, "native", None) if self._win else None
        if sys.platform == "win32" or not hasattr(gw, "begin_move_drag"):
            return False
        try:
            from gi.repository import Gdk, GLib
        except ImportError:
            return False

        def _drag() -> bool:
            """Lance le déplacement géré par le gestionnaire de fenêtres (thread GTK)."""
            try:
                _screen, x, y = Gdk.Display.get_default().get_default_seat().get_pointer().get_position()
                gw.begin_move_drag(1, x, y, Gdk.CURRENT_TIME)
            except Exception as exc:
                print(f"[overlay] Déplacement impossible : {exc}", flush=True)
            return False   # une seule fois (GLib.idle_add)

        GLib.idle_add(_drag)
        return True

    def hide_window(self) -> None:
        """Masque la fenêtre (raccourci clavier, ou clic simple sur ✕ en mode close=dblclick)."""
        if self._win:
            try:
                self._win.hide()
            except Exception:
                pass
        self._visible = False

    def show_window(self) -> None:
        """Réaffiche la fenêtre masquée."""
        if self._win:
            try:
                self._win.show()
            except Exception:
                pass
        self._visible = True

    def is_visible(self) -> bool:
        """Vrai si la fenêtre est affichée : demandé à Windows, sinon d'après le dernier masquage."""
        if sys.platform != "win32":
            return self._visible
        try:
            hwnd = ctypes.windll.user32.FindWindowW(None, "UEXInfo")
            if hwnd:
                return bool(ctypes.windll.user32.IsWindowVisible(hwnd))
        except Exception:
            pass
        return True  # fallback prudent : on suppose visible

    def copy_clipboard(self, text: str) -> bool:
        """Copie text dans le presse-papiers via PowerShell Set-Clipboard.

        Approche robuste — pas de ctypes, pas de problèmes 64-bit, gère tout Unicode.
        Appelé directement depuis JS via window.pywebview.api (pas de WebSocket).
        La donnée persiste dans le presse-papiers après la fin de PowerShell.
        Hors Windows : voir `_copy_clipboard_unix`.
        """
        if sys.platform != "win32":
            return _copy_clipboard_unix(text)
        try:
            import subprocess
            # Texte transmis via stdin → pas de limite de longueur ni d'injection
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
            return True
        except Exception as exc:
            print(f"[overlay] clipboard error: {exc}", flush=True)
            return False

    def restore_transparency(self) -> None:
        """Appelé depuis JS sur mouseup (fin de resize) — restaure la transparence DWM
        et sauvegarde la géométrie."""
        def _do() -> None:
            """Masque puis réaffiche la fenêtre (Windows recalcule alors la transparence), puis enregistre la géométrie."""
            try:
                user32 = ctypes.windll.user32
                hwnd = user32.FindWindowW(None, "UEXInfo")
                if hwnd:
                    user32.ShowWindow(hwnd, 0)   # SW_HIDE
                    time.sleep(0.08)
                    user32.ShowWindow(hwnd, 5)   # SW_SHOW
            except Exception:
                pass
            if self.on_save_geometry:
                self.on_save_geometry()
        threading.Thread(target=_do, daemon=True).start()

    # Callback défini depuis run_overlay() après init du contexte
    on_save_geometry = None


class _Win32HotkeyListener:
    """Hotkey sans modificateur via RegisterHotKey Win32.

    Contrairement à keyboard.Listener (WH_KEYBOARD_LL), RegisterHotKey
    fonctionne même quand le processus au premier plan est plus privilégié
    (ex : Star Citizen lancé en admin).
    """

    # Codes de touches virtuelles Windows (subset utile)
    _VK: dict[str, int] = {
        "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73,
        "f5": 0x74, "f6": 0x75, "f7": 0x76, "f8": 0x77,
        "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
        "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23,
        "page_up": 0x21, "page_down": 0x22,
        "scroll_lock": 0x91, "pause": 0x13, "caps_lock": 0x14,
        "num_lock": 0x90,
    }
    _HK_ID    = 0x1EEF   # identifiant arbitraire
    _WM_HOTKEY = 0x0312
    _WM_QUIT   = 0x0012

    _MODS = {"alt": 0x1, "ctrl": 0x2, "control": 0x2, "shift": 0x4, "win": 0x8}

    def __init__(self, key_name: str, callback, mods: int = 0, hk_id: int | None = None) -> None:
        """`key_name` : touche du raccourci (ex. « f9 », « m ») ; `callback` : fonction appelée à chaque
        appui ; `mods` : modificateurs Win32 (MOD_ALT 1, MOD_CONTROL 2, MOD_SHIFT 4) ; `hk_id` : identifiant
        propre à ce raccourci (plusieurs raccourcis à la fois)."""
        self._key_name = key_name.lower().strip("<>")
        self._callback = callback
        self._mods = mods
        if hk_id is not None:
            self._HK_ID = hk_id
        self._thread: threading.Thread | None = None
        self._tid: int = 0

    @classmethod
    def parse(cls, hotkey: str) -> tuple[str, int]:
        """« alt+shift+m » → (« m », MOD_ALT | MOD_SHIFT)."""
        parts = [p.strip().lower() for p in hotkey.split("+") if p.strip()]
        mods = 0
        for p in parts[:-1]:
            mods |= cls._MODS.get(p.replace("_l", "").replace("_r", ""), 0)
        return (parts[-1] if parts else ""), mods

    def _vk(self) -> int | None:
        """Code de touche virtuelle : table, ou lettre et chiffre (VK = code ASCII majuscule)."""
        vk = self._VK.get(self._key_name)
        if vk is None and len(self._key_name) == 1 and self._key_name.isalnum():
            vk = ord(self._key_name.upper())
        return vk

    def start(self) -> None:
        """Enregistre le raccourci global auprès de Windows dans un thread dédié ; touche inconnue → raccourci désactivé."""
        vk = self._vk()
        if vk is None:
            print(f"[overlay] ⚠ Touche sans VK connu : {self._key_name!r} — hotkey désactivée")
            return

        user32   = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        callback = self._callback
        hk_id    = self._HK_ID
        mods     = self._mods
        wm_hk    = self._WM_HOTKEY
        tid_box  = [0]

        def _loop():
            """Boucle de messages Windows du thread : appelle le callback à chaque appui, jusqu'au message WM_QUIT."""
            import ctypes.wintypes as _wt
            tid_box[0] = kernel32.GetCurrentThreadId()
            if not user32.RegisterHotKey(None, hk_id, mods, vk):
                err = ctypes.get_last_error()
                print(f"[overlay] ⚠ RegisterHotKey({self._key_name}) échoué (err={err})")
                return
            print(f"[overlay] RegisterHotKey({self._key_name!r}, vk=0x{vk:02X}) OK", flush=True)
            msg = _wt.MSG()
            while True:
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:
                    break
                if msg.message == wm_hk and msg.wParam == hk_id:
                    callback()
            user32.UnregisterHotKey(None, hk_id)

        self._thread = threading.Thread(target=_loop, daemon=True, name="overlay-hotkey")
        self._thread.start()
        # Attendre que le thread ait enregistré son TID (max 1s)
        t0 = time.monotonic()
        while tid_box[0] == 0 and time.monotonic() - t0 < 1.0:
            time.sleep(0.02)
        self._tid = tid_box[0]

    def stop(self) -> None:
        """Envoie WM_QUIT au thread du raccourci pour le terminer."""
        if self._tid:
            try:
                ctypes.windll.user32.PostThreadMessageW(self._tid, self._WM_QUIT, 0, 0)
            except Exception:
                pass


def _port_in_use(host: str, port: int) -> bool:
    """True si un serveur écoute déjà sur host:port."""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def _replace_previous_instance(port: int, wait_s: float = 6.0) -> bool:
    """Demande à une instance uexinfo déjà lancée (souvent masquée, Alt+A) de se fermer.

    Sans ça, relancer après un git pull laisse tourner l'ANCIENNE version : la
    nouvelle s'arrête faute de port, et Alt+A réaffiche l'ancienne fenêtre.
    Renvoie True si le port s'est libéré.
    """
    import json as _json
    from uexinfo.overlay.auth import read_token
    try:
        from websockets.sync.client import connect
        with connect(f"ws://127.0.0.1:{port}/?t={read_token()}", open_timeout=2, close_timeout=1) as ws:
            print(f"[overlay] Une instance tourne déjà sur le port {port} — demande de fermeture…", flush=True)
            ws.send(_json.dumps({"type": "cmd", "text": "/quit"}))
            try:
                while True:
                    ws.recv(timeout=2)
            except Exception:
                pass
    except Exception as e:
        print(f"[overlay] Instance existante injoignable : {e}", flush=True)
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        if not _port_in_use("127.0.0.1", port):
            return True
        time.sleep(0.2)
    return False


def run_overlay(hotkey: str | None = None, port: int | None = None) -> None:
    """Point d'entrée de l'overlay (appelé par __main__.py)."""

    # Linux sous Wayland : passer par XWayland, comme le fait scripts/uexinfolnx.sh, même
    # lancé directement (python -m uexinfo). En Wayland natif, la fenêtre ne connaît pas
    # sa position, « toujours au-dessus » est ignoré et le raccourci global ne voit rien.
    # À poser avant le chargement de GTK (import de webview ci-dessous).
    if sys.platform.startswith("linux") and os.environ.get("XDG_SESSION_TYPE") == "wayland":
        os.environ.setdefault("GDK_BACKEND", "x11")

    # ── Vérifier les dépendances optionnelles ────────────────────────────────
    try:
        import webview
        from pynput import keyboard
    except ImportError as e:
        missing = str(e).split("'")[1] if "'" in str(e) else str(e)
        print(f"[overlay] Dépendance manquante : {missing}")
        print("  pip install pywebview pynput")
        print("  ou : pip install -e .")
        sys.exit(1)

    try:
        import websockets  # noqa: F401
    except ImportError:
        print("[overlay] Dépendance manquante : websockets")
        print("  pip install websockets")
        print("  ou : pip install -e \".[overlay]\"")
        sys.exit(1)

    # ── Config ────────────────────────────────────────────────────────────────
    try:
        from uexinfo.config.settings import load as _load
        cfg    = _load()
        ov_cfg = cfg.get("overlay", {})
    except Exception:
        ov_cfg = {}

    hotkey     = hotkey or ov_cfg.get("hotkey", "alt+shift+u")
    port       = port   or ov_cfg.get("port", 8090)
    width      = ov_cfg.get("width",    500)
    height     = ov_cfg.get("height",   880)
    frameless  = ov_cfg.get("frameless", True)    # True = titlebar HTML + drag JS
    close_mode = ov_cfg.get("close", "normal")    # "normal" | "dblclick"

    print(f"[overlay] Démarrage — ws://localhost:{port}  hotkey: {hotkey}")

    # ── 0. Port déjà pris = une autre instance tourne (souvent l'ancienne version) ──
    # Sans ce contrôle, le serveur échoue en silence et la nouvelle fenêtre se
    # connecte au serveur de l'ANCIENNE instance : on croit tester le nouveau code.
    from uexinfo import version_string
    print(f"[overlay] Version : {version_string()}  ({Path(__file__).resolve().parent.parent})", flush=True)
    if _port_in_use("127.0.0.1", port) and _replace_previous_instance(port):
        print("[overlay] Ancienne instance fermée — cette version prend le relais.", flush=True)
    if _port_in_use("127.0.0.1", port):
        print(f"[overlay] ✗ Le port {port} est déjà utilisé — uexinfo semble déjà lancé.")
        print("  Fermez l'autre fenêtre uexinfo (ou le processus python.exe correspondant)")
        print("  puis relancez. Pour trouver le processus (PowerShell) :")
        print(f"    Get-NetTCPConnection -LocalPort {port} | Select-Object OwningProcess")
        print(f"  Autre port possible : [overlay] port = {port + 1} dans config.toml")
        sys.exit(1)

    # ── 1. Démarrer le serveur WebSocket ─────────────────────────────────────
    # L'import de server.py redirige console AVANT les commandes → doit être
    # le tout premier import uexinfo après les modules stdlib/tiers.
    from uexinfo.overlay.server import OverlayServer
    from uexinfo.overlay.auth import new_token
    server = OverlayServer()
    server.token = new_token()    # après la fermeture de l'ancienne instance, qui lisait l'ancien jeton
    server.init_context()
    server.start_background(host="localhost", port=port)

    # Attendre que le serveur soit prêt
    time.sleep(0.4)
    print("[overlay] Serveur WebSocket prêt.")

    # ── 2. Créer la fenêtre PyWebView ────────────────────────────────────────
    html = _load_html(port, server.token)
    print(f"[overlay] frameless={frameless}  transparent={frameless}  {width}×{height}", flush=True)
    x = ov_cfg.get("x", None)   # None = position OS par défaut
    y = ov_cfg.get("y", 40)

    api = _WindowApi()
    window = webview.create_window(
        title="UEXInfo",
        html=html,
        frameless=frameless,
        transparent=frameless,      # transparence seulement si frameless
        easy_drag=False,            # drag géré manuellement via JS sur #titlebar uniquement
        background_color="#0A0C12", # fond sombre immédiat, évite le flash blanc
        on_top=True,
        width=width,
        height=height,
        x=x,
        y=y,
        js_api=api,
    )
    api.set_window(window)

    # ── 3. Hotkey global toggle show/hide ────────────────────────────────────
    _lock = threading.Lock()

    def toggle():
        """Raccourci clavier : masque la fenêtre si elle est visible, sinon l'affiche et met le curseur dans la ligne de commande."""
        with _lock:
            if api.is_visible():
                api.hide_window()
            else:
                api.show_window()
                _force_focus()
                threading.Timer(
                    0.12,
                    lambda: window.evaluate_js(
                        "document.getElementById('cmd-input').focus()"
                    ),
                ).start()

    pynput_hk = _parse_hotkey(hotkey)
    print(f"[overlay] Hotkey : {hotkey}  ({pynput_hk})")

    # Détecter si la hotkey nécessite un modificateur
    # GlobalHotKeys (RegisterHotKey) fonctionne dans tous les contextes y compris
    # quand une app admin (Star Citizen) est au premier plan.
    # keyboard.Listener (WH_KEYBOARD_LL) NE fonctionne PAS dans ce cas.
    # → Pour les touches seules (F3, F9…) on utilise RegisterHotKey directement.
    # Hors Windows, pynput gère aussi les touches seules.
    _hk_parts = [p for p in pynput_hk.split("+") if p]
    _has_modifier = any(p in ("<alt>", "<ctrl>", "<shift>", "<cmd>") for p in _hk_parts)

    if sys.platform == "win32" and not _has_modifier and len(_hk_parts) == 1:
        # Touche seule ex: <f3>, <f9> → RegisterHotKey Win32 (fonctionne même
        # quand le processus au premier plan est plus privilégié)
        _key_name = _hk_parts[0].strip("<>").lower()
        listener = _Win32HotkeyListener(_key_name, toggle)
    else:
        listener = keyboard.GlobalHotKeys({pynput_hk: toggle})

    if listener:
        listener.start()

    # ── 4. Nettoyage à la fermeture ───────────────────────────────────────────

    def _save_geometry() -> None:
        """Sauvegarde position (Win32) + dimensions (PyWebView) de la fenêtre.

        On utilise GetWindowRect UNIQUEMENT pour la position (x, y) car elle
        est fiable. Pour width/height on prend window.width/window.height —
        même référentiel que create_window — pour éviter la dérive cumulative
        causée par le border invisible DWM (WS_THICKFRAME) ou le DPI scaling.
        Hors Windows, tout vient de PyWebView.
        """
        try:
            if not server.ctx:
                return
            if sys.platform == "win32":
                import ctypes.wintypes as _wt
                _user32 = ctypes.windll.user32
                _hwnd = _user32.FindWindowW(None, "UEXInfo")
                if not _hwnd:
                    return
                _rect = _wt.RECT()
                _user32.GetWindowRect(_hwnd, ctypes.byref(_rect))
                # Dimensions : référentiel PyWebView (mis à jour par resize())
                # afin d'éviter que GetWindowRect n'introduise un offset DWM/DPI
                x, y = _rect.left, _rect.top
                w = window.width  if (window.width  and window.width  > 50) else (_rect.right  - _rect.left)
                h = window.height if (window.height and window.height > 50) else (_rect.bottom - _rect.top)
            else:
                x, y, w, h = window.x, window.y, window.width, window.height
            ov = server.ctx.cfg.setdefault("overlay", {})
            ov["x"]      = x
            ov["y"]      = y
            ov["width"]  = w
            ov["height"] = h
            _settings.save(server.ctx.cfg)
            print(
                f"[overlay] Géométrie sauvegardée : "
                f"{ov['x']},{ov['y']}  {ov['width']}×{ov['height']}",
                flush=True,
            )
        except Exception as e:
            print(f"[overlay] Erreur sauvegarde géométrie : {e}", flush=True)

    # Enregistrer la sauvegarde géométrie sur l'api (appelée aussi après resize)
    api.on_save_geometry = _save_geometry

    # ── Fenêtre Contrats (/mission fenetre) : offres, meilleur lot, chemin ─────
    _cw: dict = {"win": None}

    def _contracts_geometry(win) -> None:
        """Position et taille de la fenêtre Contrats → [overlay] contracts_x, _y, _width, _height."""
        try:
            x, y = win.x, win.y
            if sys.platform == "win32":
                import ctypes.wintypes as _wt
                hwnd = ctypes.windll.user32.FindWindowW(None, CONTRACTS_TITLE)
                if hwnd:
                    r = _wt.RECT()
                    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
                    x, y = r.left, r.top
            ov = server.ctx.cfg.setdefault("overlay", {})
            if x is not None and y is not None:
                ov["contracts_x"], ov["contracts_y"] = int(x), int(y)
            if win.width and win.width > 50 and win.height and win.height > 50:
                ov["contracts_width"], ov["contracts_height"] = int(win.width), int(win.height)
        except Exception as e:
            print(f"[overlay] Géométrie de la fenêtre Contrats non lue : {e}", flush=True)

    def contracts_window(tab: str = "", close: bool = False) -> str:
        """Ouvre la fenêtre Contrats (ou la ramène devant, sur l'onglet `tab`), ou la ferme."""
        import json as _json
        ov = server.ctx.cfg.setdefault("overlay", {})
        win = _cw["win"]
        if close:
            if win is None:
                return "Fenêtre Contrats déjà fermée."
            win.destroy()
            return "Fenêtre Contrats fermée."
        if win is not None:
            for act in ("show", "restore"):
                try:
                    getattr(win, act)()
                except Exception:
                    pass
            if tab:
                win.evaluate_js(f"showTab({_json.dumps(tab)})")
            return "Fenêtre Contrats affichée."
        win = webview.create_window(
            title=CONTRACTS_TITLE,
            html=_load_contracts_html(port, server.token, tab),
            on_top=True,
            width=int(ov.get("contracts_width", 780)),
            height=int(ov.get("contracts_height", 560)),
            x=ov.get("contracts_x"),
            y=ov.get("contracts_y"),
            min_size=(420, 260),
            background_color="#0A0C12",
        )

        def _closing():
            """Fermée par le joueur : place gardée, pas rouverte au prochain lancement."""
            _contracts_geometry(win)
            ov["contracts_open"] = False
            _settings.save(server.ctx.cfg)

        def _closed():
            """Fenêtre détruite : la prochaine ouverture en crée une nouvelle."""
            _cw["win"] = None

        win.events.closing += _closing
        win.events.closed += _closed
        _cw["win"] = win
        ov["contracts_open"] = True
        _settings.save(server.ctx.cfg)
        return "Fenêtre Contrats ouverte : déplace-la où tu veux, elle garde sa place."

    server.ctx.contracts_window = contracts_window
    if ov_cfg.get("contracts_open"):
        contracts_window()                       # ouverte à la dernière fermeture d'uexinfo

    def _shutdown():
        """Arrêt complet : enregistre géométrie et graphe, coupe le raccourci, puis termine le processus.

        Un minuteur force la sortie après 3 s si une sauvegarde bloque.
        """
        print("[overlay] _shutdown() — sauvegarde + os._exit(0)", flush=True)
        # Filet de sécurité : quoi qu'il arrive pendant la sauvegarde (fenêtre
        # déjà détruite, écriture bloquée…), le processus se termine en 3 s.
        _watchdog = threading.Timer(3.0, lambda: os._exit(0))
        _watchdog.daemon = True
        _watchdog.start()
        if _cw["win"] is not None:
            _contracts_geometry(_cw["win"])   # enregistrée avec la principale (même config)
        _save_geometry()   # ← EN PREMIER, pendant que la fenêtre existe encore
        if listener is not None:
            listener.stop()

        if server.ctx and server.ctx.cache.transport_graph.has_unsaved_changes:
            try:
                server.ctx.cache.save_transport_graph()
                print("[overlay] Graphe sauvegardé.", flush=True)
            except Exception as e:
                print(f"[overlay] Erreur sauvegarde : {e}", flush=True)
        os._exit(0)

    # Enregistrer le callback sur le serveur (utilisé par /quit [-tbc])
    # Appelé depuis le thread asyncio → déléguer à un thread non-daemon
    def _on_quit(tbc: bool = False) -> None:
        """Commande de sortie : clôt la session des voyages (`tbc` : à continuer) puis lance l'arrêt."""
        if server.ctx:
            server.ctx.voyage_manager.on_session_end(tbc=tbc)
        threading.Thread(target=_shutdown, daemon=False).start()

    server.on_quit = _on_quit

    _close_last_t = [0.0]   # timestamp du dernier clic sur ✕ (mode dblclick)

    def on_closing():
        """Clic sur la croix de la fenêtre.

        En mode « dblclick », un premier clic masque seulement la fenêtre ; un second
        dans la demi-seconde quitte. Sinon, quitte directement.
        """
        if close_mode == "dblclick":
            now = time.monotonic()
            if now - _close_last_t[0] < 0.5:
                print("[overlay] on_closing() dblclick confirmé → _shutdown", flush=True)
                threading.Thread(target=_shutdown, daemon=False).start()
            else:
                # Premier clic : masquer ; le raccourci clavier réaffichera la fenêtre.
                print("[overlay] on_closing() dblclick 1er clic → hide", flush=True)
                _close_last_t[0] = now
                api.hide_window()
            return False   # annule TOUJOURS la fermeture native en mode dblclick
        else:
            print("[overlay] on_closing() → _shutdown", flush=True)
            threading.Thread(target=_shutdown, daemon=False).start()

    window.events.closing += on_closing

    # Ctrl+C dans le terminal
    def _sigint(sig, frame):
        """Ctrl+C dans la console : arrêt propre."""
        print("[overlay] SIGINT reçu → _shutdown", flush=True)
        _shutdown()

    signal.signal(signal.SIGINT, _sigint)

    # ── 5. Lancer PyWebView (bloquant) ────────────────────────────────────────
    def _transparency_fix():
        """Restaure la transparence DWM 3 secondes après le lancement."""
        time.sleep(3.0)
        print("[overlay] transparency_fix : restore_transparency", flush=True)
        api.restore_transparency()

    threading.Thread(target=_transparency_fix, daemon=True).start()

    print(f"[overlay] Fenêtre ouverte — {hotkey} pour afficher/masquer.", flush=True)
    webview.start()
    print("[overlay] webview.start() retourné → _shutdown", flush=True)
    _shutdown()
