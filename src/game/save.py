"""Keep the game on this computer, so closing the window does not end a term.

One file holds the game being played. It is only read back by the same shape of
program: if an update changed what a state contains, the old game is left alone
and a new one starts. The reader accepts the game's own classes and plain
numbers and lists, and nothing else.
"""

from __future__ import annotations

from dataclasses import fields, is_dataclass
import hashlib
import io
import os
from pathlib import Path
import pickle
import sys
import tempfile
from typing import Any, Dict, Optional

from src.dmaster.settings import data_dir

FORMAT = 1
ENGINE_PACKAGES = ("src.hard_layer", "src.soft_layer", "src.game", "src.dmaster")
SAFE = {
    "builtins": {"set", "frozenset", "complex", "bytearray", "slice", "range"},
    "collections": {"OrderedDict", "deque", "defaultdict"},
    "copyreg": {"_reconstructor"},
    "_codecs": {"encode"},
    "numpy": {"dtype", "ndarray", "float64", "int64", "bool_"},
}


def save_file() -> Optional[Path]:
    """Where the game is kept, or None when saving is switched off."""
    if os.getenv("MANDATE_AUTOSAVE", "on").lower() in {"off", "0", "no"}:
        return None
    return data_dir() / "game.save"


def shape() -> str:
    """A fingerprint of every class the save may contain."""
    rows = []
    for module in list(sys.modules):
        if not module.startswith(ENGINE_PACKAGES):
            continue
        for name, item in vars(sys.modules[module]).items():
            if isinstance(item, type) and is_dataclass(item) and item.__module__ == module:
                rows.append(f"{module}.{name}:" + ",".join(f.name for f in fields(item)))
    return hashlib.sha256("\n".join(sorted(rows)).encode()).hexdigest()


class _Reader(pickle.Unpickler):
    def find_class(self, module: str, name: str) -> Any:
        if module.startswith("numpy.random") or (module.startswith(("numpy.core", "numpy._core")) and name in {"_reconstruct", "_frombuffer", "scalar"}):
            return super().find_class(module, name)
        if name in SAFE.get(module, ()):
            return super().find_class(module, name)
        if module.startswith(ENGINE_PACKAGES) and "." not in name:
            found = super().find_class(module, name)
            if isinstance(found, type) and found.__module__ == module:
                return found
        raise pickle.UnpicklingError(f"{module}.{name} does not belong in a saved game")


def write(path: Path, game: Dict[str, Any]) -> None:
    body = pickle.dumps({"format": FORMAT, "shape": shape(), "game": game}, protocol=5)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix="game-", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(body)
        os.replace(name, path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def read(path: Path) -> Optional[Dict[str, Any]]:
    """The saved game, or None if there is none this version can continue."""
    try:
        saved = _Reader(io.BytesIO(path.read_bytes())).load()
        if saved["format"] == FORMAT and saved["shape"] == shape():
            return saved["game"]
    except Exception:  # A damaged or foreign file must never stop the game from opening.
        pass
    return None
