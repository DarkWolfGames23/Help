"""The main loop: sleep, wake on a double clap, greet, then converse."""

from __future__ import annotations

import re
import sys
from datetime import datetime

from . import weather
from .apps import AppLauncher, open_url
from .brain import Brain
from .speak import Speaker

OPEN_PATTERN = re.compile(
    r"^(?:(?:hey |ok |okay )?jarvis,? )?(?:can you |could you |would you |please )?"
    r"(?:open|launch|start|run|fire up|load)(?: up)? (?P<app>.+?)(?: for me)?(?: please)?[.!]?$",
    re.IGNORECASE,
)
SLEEP_PATTERN = re.compile(
    r"^(?:that'?s all|that will be all|that'?ll be all|goodbye|bye|go to sleep|sleep|never ?mind|nothing|no thanks?|thank you,? that'?s all)[.!]?$",
    re.IGNORECASE,
)


def time_of_day(now: datetime | None = None) -> str:
    h = (now or datetime.now()).hour
    if h < 5:
        return "Good evening"  # late night
    if h < 12:
        return "Good morning"
    if h < 18:
        return "Good afternoon"
    return "Good evening"


class Jarvis:
    def __init__(self, cfg: dict, text_mode: bool = False, use_clap: bool = True):
        self.cfg = cfg
        self.text_mode = text_mode
        self.use_clap = use_clap and not text_mode
        self.address = cfg["user"]["address_as"]
        self.speaker = Speaker(cfg["voice"])
        self.brain = Brain(cfg["brain"], self.address)
        self.apps = AppLauncher(cfg.get("apps"))
        self.listener = None
        if not text_mode:
            from .listen import Listener

            self.listener = Listener(cfg["listen"])

    # -- top level --------------------------------------------------------
    def run(self) -> None:
        if not self.brain.available():
            print("Warning: the `claude` command wasn't found. Install Claude Code and run `claude` once to log in.",
                  file=sys.stderr)
        while True:
            self.sleep_until_woken()
            self.greet()
            self.converse()

    def sleep_until_woken(self) -> None:
        if self.use_clap:
            from .clap import wait_for_double_clap

            print("\nJarvis is asleep. Clap twice to wake him.", flush=True)
            wait_for_double_clap(self.cfg["clap"])
        else:
            input("\nJarvis is asleep. Press Enter to wake him. ")

    def greet(self) -> None:
        note = ""
        try:
            note = weather.describe(weather.fetch(self.cfg["weather"]))
        except Exception as e:
            print(f"  (couldn't get the weather: {e})", file=sys.stderr)
        self.brain.reset(note)
        greeting = f"{time_of_day()}, {self.address}."
        if note:
            greeting += f" {note}"
        self.speaker.say(f"{greeting} How may I help?")

    def converse(self) -> None:
        silent_turns = 0
        while True:
            heard = self.hear()
            if not heard:
                silent_turns += 1
                if silent_turns >= 2:
                    self.speaker.say(f"I'll be here if you need me, {self.address}.")
                    return
                continue
            silent_turns = 0
            if not self.handle(heard):
                return

    def hear(self) -> str | None:
        if self.text_mode:
            try:
                return input("You: ").strip() or None
            except EOFError:
                sys.exit(0)
        return self.listener.listen()

    # -- one request ------------------------------------------------------
    def handle(self, text: str) -> bool:
        """Responds to one request. Returns False when the conversation is over."""
        cleaned = text.strip()
        if SLEEP_PATTERN.match(cleaned):
            self.speaker.say(f"Very good, {self.address}.")
            return False

        # Fast path: "open Spotify" is handled locally without waiting for Claude.
        m = OPEN_PATTERN.match(cleaned)
        if m and " and " not in m.group("app"):
            opened = self.apps.open(m.group("app"))
            if opened:
                self.speaker.say(f"Opening {pretty(opened)}, {self.address}.")
                return True

        reply = self.brain.ask(cleaned)
        missing = []
        for app in reply["open_apps"]:
            if not self.apps.open(app):
                missing.append(app)
        for url in reply["open_urls"]:
            try:
                open_url(url)
            except Exception as e:
                print(f"  (couldn't open {url}: {e})", file=sys.stderr)
        say = reply["say"]
        if missing:
            say += f" I'm afraid I couldn't find {' or '.join(missing)} on this computer."
        self.speaker.say(say)
        return not reply["end_conversation"]


def pretty(name: str) -> str:
    small = {"and", "of", "the", "for"}
    return " ".join(w if w in small else (w.upper() if len(w) <= 2 else w.capitalize()) for w in name.split())
