"""Where the player's AI connection is kept.

The key lives in the player's own data folder, readable only by them. It is
never sent to the browser: the settings screen only learns that a key exists.
Environment variables still work, and a saved choice takes precedence.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import tempfile
from typing import Dict, Optional
from urllib.parse import urlsplit

from src.i18n import tr


@dataclass(frozen=True)
class Provider:
    provider_id: str
    label: str
    default_model: str
    default_base_url: str
    needs_key: bool
    key_url: str
    env_names: tuple[str, ...] = ()
    custom_url: bool = False  # The player types the address.


PROVIDERS: Dict[str, Provider] = {
    p.provider_id: p
    for p in (
        Provider("gemini", "Google Gemini", "gemini-3.5-flash-lite",
                 "https://generativelanguage.googleapis.com/v1beta", True,
                 "https://aistudio.google.com/apikey", ("GEMINI_API_KEY", "GOOGLE_API_KEY")),
        Provider("openai", "OpenAI", "gpt-6-luna",
                 "https://api.openai.com/v1", True,
                 "https://platform.openai.com/api-keys", ("OPENAI_API_KEY",)),
        Provider("anthropic", "Anthropic Claude", "claude-haiku-5-5",
                 "https://api.anthropic.com/v1", True,
                 "https://platform.claude.com/settings/keys", ("ANTHROPIC_API_KEY",)),
        Provider("compatible", "OpenAI-compatible service", "", "", False, "", custom_url=True),
        Provider("local", "Local model (Ollama or compatible)", "",
                 "http://localhost:11434/v1", False, "https://ollama.com/download", custom_url=True),
    )
}


@dataclass
class AISettings:
    provider: str = "off"
    model: str = ""
    base_url: str = ""
    api_key: str = ""
    source: str = "none"  # none, saved or environment

    @property
    def configured(self) -> bool:
        spec = PROVIDERS.get(self.provider)
        return bool(spec and self.model and self.base_url and (self.api_key or not spec.needs_key))


def data_dir() -> Path:
    override = os.getenv("MANDATE_DATA_DIR")
    if override:
        return Path(override)
    local = os.getenv("LOCALAPPDATA")
    return Path(local) / "MandateData" if local else Path.home() / ".mandate"


def _settings_file() -> Path:
    return data_dir() / "ai.json"


def load_settings() -> AISettings:
    try:
        raw = json.loads(_settings_file().read_text(encoding="utf-8"))
        saved = AISettings(**{k: str(raw.get(k, "")) for k in ("provider", "model", "base_url", "api_key")})
        if saved.provider == "off" or saved.provider in PROVIDERS:
            saved.source = "saved"
            return saved
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    for spec in PROVIDERS.values():
        for name in spec.env_names:
            if os.getenv(name):
                return AISettings(spec.provider_id, os.getenv("DMASTER_MODEL") or spec.default_model,
                                  spec.default_base_url, os.environ[name], "environment")
    return AISettings()


def validate_base_url(value: str) -> str:
    """Accept https anywhere, and plain http only for a model on this machine or network."""
    parts = urlsplit(value.strip().rstrip("/"))
    host = parts.hostname or ""
    private = host in {"localhost", "127.0.0.1", "::1", "host.docker.internal"} or host.startswith(("192.168.", "10."))
    if not host or parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError(tr("Enter a full address, for example http://localhost:11434/v1."))
    if parts.scheme != "https" and not (parts.scheme == "http" and private):
        raise ValueError(tr("Use https, or http only for a model on your own computer or network."))
    return parts.geturl()


def merge_settings(current: AISettings, provider: str, model: str = "", base_url: str = "",
                   api_key: Optional[str] = None) -> AISettings:
    """Build new settings. A stored key never follows the player to another address."""
    if provider == "off":
        return AISettings(source="saved")
    spec = PROVIDERS.get(provider)
    if spec is None:
        raise ValueError(tr("Choose one of the listed AI providers."))
    url = spec.default_base_url
    if spec.custom_url and (base_url.strip() or not url):
        # Provider pages often show the full endpoint; the client adds this part itself.
        url = validate_base_url(base_url.strip().rstrip("/").removesuffix("/chat/completions"))
    key = (api_key or "").strip()
    if not key and current.provider == provider and current.base_url == url:
        key = current.api_key
    if spec.needs_key and not key:
        raise ValueError(tr("Enter your {label} key.", label=spec.label))
    chosen = model.strip() or spec.default_model
    if not chosen and provider == "compatible":
        raise ValueError(tr("Enter the model name, exactly as your provider writes it."))
    if not chosen:
        raise ValueError(tr("Enter the name of the model you have installed, for example llama3.2."))
    if len(chosen) > 120 or any(ch.isspace() or ch in "?#\\" for ch in chosen):
        raise ValueError(tr("That model name is not valid."))
    if any(ord(ch) < 33 or ord(ch) > 126 for ch in key):
        raise ValueError(tr("That key contains characters a key cannot have. Copy it again."))
    return AISettings(provider, chosen, url, key, "saved")


def save_settings(settings: AISettings) -> None:
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    body = asdict(settings)
    body.pop("source")
    # mkstemp creates the file with owner-only access before anything is written.
    handle, name = tempfile.mkstemp(dir=folder, prefix="ai-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(body, stream)
        os.replace(name, _settings_file())
    except OSError:
        Path(name).unlink(missing_ok=True)
        raise
