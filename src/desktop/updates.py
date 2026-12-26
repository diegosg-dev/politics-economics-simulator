"""Background updates from this project's GitHub releases.

Velopack keeps a single installed copy and replaces it in place. A new version
is downloaded while the game runs and installed after the window closes.
"""

from __future__ import annotations
import logging
import os
from pathlib import Path
import shutil
import subprocess
import threading
from typing import Any, Dict, Optional

import velopack

REPO_URL = "https://github.com/diegosg-dev/politics-economics-simulator"
CHECK_INTERVAL_SECONDS = 60 * 60

log = logging.getLogger("mandate.updates")


def github_token() -> Optional[str]:
    """Token for the private repository, read from this PC's GitHub CLI login.

    Nothing is stored in the app. Without a token, updates work only if the
    repository is public.
    """
    if token := os.getenv("MANDATE_GITHUB_TOKEN"):
        return token
    default = Path(os.getenv("ProgramFiles", r"C:\Program Files")) / "GitHub CLI" / "gh.exe"
    gh = shutil.which("gh") or (str(default) if default.exists() else None)
    if gh is None:
        return None
    try:
        result = subprocess.run(
            [gh, "auth", "token", "--hostname", "github.com"],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        log.exception("Could not read the GitHub CLI login")
        return None
    return result.stdout.strip() or None


class Updater:
    """Checks for, downloads and schedules updates."""

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._ready: Any = None
        self._manager: Any = None
        self.version: Optional[str] = None
        self.ready_version: Optional[str] = None
        self.error: Optional[str] = None
        try:
            self._manager = self._create_manager()
            self.version = self._manager.get_current_version()
        except Exception:  # Raised when running from source instead of an installation.
            log.info("Not an installed copy; updates are off")

    @staticmethod
    def _create_manager() -> Any:
        # MANDATE_UPDATE_SOURCE points at a folder of packages for local testing.
        if local := os.getenv("MANDATE_UPDATE_SOURCE"):
            return velopack.UpdateManager(local)
        return velopack.UpdateManager(velopack.GithubSource(REPO_URL, github_token()))

    def start(self) -> None:
        if self.version is not None:
            threading.Thread(target=self._loop, name="updates", daemon=True).start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self.check()
            self._stop.wait(CHECK_INTERVAL_SECONDS)

    def check(self) -> None:
        try:
            # Recreated each time so a new GitHub login is picked up.
            manager = self._create_manager()
            update = manager.check_for_updates()
            if update is not None:
                version = update.TargetFullRelease.Version
                if version != self.ready_version:
                    log.info("Downloading %s", version)
                    manager.download_updates(update)
                    self._manager, self._ready, self.ready_version = manager, update, version
                    log.info("%s is ready to install", version)
            self.error = None
        except Exception as exc:
            log.exception("Update check failed")
            self.error = str(exc) or type(exc).__name__

    def install_after_exit(self, restart: bool) -> None:
        """Hand a downloaded update to the installer, which waits for this process to end."""
        self._stop.set()
        if self._ready is None:
            return
        log.info("Installing %s after exit", self.ready_version)
        self._manager.wait_exit_then_apply_updates(self._ready, silent=True, restart=restart)

    def status(self) -> Dict[str, Optional[str]]:
        return {"version": self.version, "ready": self.ready_version, "error": self.error}
