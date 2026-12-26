"""Entry point for the Mandate desktop app.

Runs the existing FastAPI game on a private local port and shows it in a native
window. Run from source with ``python -m src.desktop.main``.
"""

from __future__ import annotations
import ctypes
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import socket
import sys
import threading
import time
from typing import Any, Dict

import velopack

APP_NAME = "Mandate"
log = logging.getLogger("mandate")


def configure_logging() -> None:
    # Outside the install folder, which updates replace.
    folder = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "MandateData"
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        folder / "mandate.log", maxBytes=500_000, backupCount=1, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def claim_single_instance() -> Any:
    """Return a mutex handle, or None after focusing a copy that is already open."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32 = ctypes.WinDLL("user32")
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    user32.FindWindowW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, "Local\\MandateDesktop")
    if ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
        return handle
    if window := user32.FindWindowW(None, APP_NAME):
        user32.ShowWindow(ctypes.c_void_p(window), 9)  # SW_RESTORE
        user32.SetForegroundWindow(ctypes.c_void_p(window))
    return None


def start_server() -> str:
    import uvicorn
    from src.web.app import app

    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    # A windowed app has no console, so uvicorn must not configure its own logging.
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False))
    threading.Thread(
        target=server.run, kwargs={"sockets": [listener]}, name="server", daemon=True
    ).start()
    deadline = time.monotonic() + 30
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("The game server did not start.")
        time.sleep(0.02)
    return f"http://127.0.0.1:{listener.getsockname()[1]}/"


class DesktopApi:
    """Methods the page can call through ``window.pywebview.api``."""

    def __init__(self, updater: Any) -> None:
        self._updater = updater
        self._window: Any = None
        self._restart = False

    def status(self) -> Dict[str, Any]:
        return self._updater.status()

    def restart_to_update(self) -> None:
        self._restart = True  # The page has already asked for confirmation.
        self._window.destroy()

    def _on_closing(self) -> None:
        from src.web.app import SESSION

        # Campaigns live in memory, so closing one that is under way loses it.
        self._window.confirm_close = not self._restart and len(SESSION.snapshots) > 1


def main() -> None:
    # The installer starts the app with --velo... arguments; velopack handles those and exits.
    if any(arg.startswith("--velo") for arg in sys.argv[1:]):
        velopack.App().run()
        return
    # Before velopack starts: it applies a pending update straight away, which
    # would force-close a game already open in another window.
    mutex = claim_single_instance()
    if mutex is None:
        return
    velopack.App().run()
    configure_logging()
    try:
        import webview
        from src.desktop.updates import Updater

        updater = Updater()
        api = DesktopApi(updater)
        webview.settings["ALLOW_DOWNLOADS"] = True  # Data explorer CSV export.
        window = webview.create_window(
            APP_NAME,
            start_server(),
            js_api=api,
            width=1440,
            height=900,
            min_size=(900, 600),
            text_select=True,
            zoomable=True,
        )
        api._window = window
        window.events.closing += api._on_closing
        updater.start()
        webview.start(
            localization={
                "global.quitConfirmation": "Close Mandate? Your current campaign will be lost."
            }
        )
        updater.install_after_exit(restart=api._restart)
    except Exception as exc:
        log.exception("Mandate could not start")
        ctypes.windll.user32.MessageBoxW(None, f"Mandate could not start.\n\n{exc}", APP_NAME, 0x10)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
