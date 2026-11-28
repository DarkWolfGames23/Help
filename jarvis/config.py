"""Settings for Jarvis, read from a TOML file with sensible defaults."""

from __future__ import annotations

import copy
import os
import sys
import tomllib
from pathlib import Path

HOME_DIR = Path(os.environ.get("JARVIS_HOME", Path.home() / ".jarvis"))

DEFAULTS: dict = {
    "user": {
        # How Jarvis addresses you: "sir", "ma'am", your name, etc.
        "address_as": "sir",
    },
    "clap": {
        # A sound must be this many times louder than the room to count as a clap.
        "sensitivity": 6.0,
        # ...and at least this loud in absolute terms (0.0 - 1.0 RMS).
        "min_level": 0.04,
        # A clap is short. Anything louder for longer than this is ignored.
        "max_clap_ms": 160,
        # The second clap must come this long after the first (seconds).
        "min_gap": 0.12,
        "max_gap": 0.9,
    },
    "voice": {
        # Any edge-tts voice. Others: en-GB-ThomasNeural, en-GB-SoniaNeural.
        "edge_voice": "en-GB-RyanNeural",
        "rate": "-6%",
        "pitch": "-2Hz",
    },
    "listen": {
        # "google" (free, online, no key) or "whisper" (offline, pip install faster-whisper)
        "engine": "google",
        "language": "en-GB",
        "whisper_model": "base.en",
        # Seconds to wait for you to start talking before going back to sleep.
        "wait_seconds": 8,
        # Seconds of silence that mean you have finished talking.
        "pause_seconds": 1.0,
        "max_seconds": 20,
    },
    "weather": {
        # Leave blank to detect your location from your IP address.
        "city": "",
        "latitude": None,
        "longitude": None,
        "units": "auto",  # "auto" (by country), "celsius" or "fahrenheit"
    },
    "brain": {
        # Model alias or ID for Claude Code; blank uses your Claude Code default.
        "model": "",
        "web_search": True,
        "timeout_seconds": 90,
    },
    # Extra apps or shortcuts: spoken name = command, path, or URL.
    # e.g. "music" = "Spotify", "notes" = "/Applications/Obsidian.app"
    "apps": {},
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def config_candidates() -> list[Path]:
    project = Path(__file__).resolve().parent.parent / "config.toml"
    return [HOME_DIR / "config.toml", project]


def load(path: str | Path | None = None) -> dict:
    paths = [Path(path)] if path else config_candidates()
    for p in paths:
        if p.is_file():
            with open(p, "rb") as f:
                try:
                    return _merge(DEFAULTS, tomllib.load(f))
                except tomllib.TOMLDecodeError as e:
                    sys.exit(f"Could not read {p}: {e}")
    if path:
        sys.exit(f"Config file not found: {path}")
    return copy.deepcopy(DEFAULTS)
