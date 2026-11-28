"""The main loop: sleep, wake on a double clap, greet, then converse.

Jarvis can run on his own in a terminal, or behind the window in gui.py. The
window talks to him through submit_text / request_wake / request_sleep, and he
reports what he's doing through the `ui` callback: ui(kind, data) where kind is
"state" (sleeping/listening/thinking/speaking), "you", "jarvis", "system",
or "level" (microphone loudness, 0-1).
"""

from __future__ import annotations

import queue
import re
import sys
import threading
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
    def __init__(self, cfg: dict, text_mode: bool = False, use_clap: bool = True, ui=None):
        self.cfg = cfg
        self.text_mode = text_mode
        self.use_clap = use_clap and not text_mode
        self.ui = ui
        self.address = cfg["user"]["address_as"]
        self.speaker = Speaker(cfg["voice"])
        self.brain = Brain(cfg["brain"], self.address)
        self.apps = AppLauncher(cfg.get("apps"))
        self.listener = None
        if not text_mode:
            from .listen import Listener

            self.listener = Listener(cfg["listen"])
        # Signals from the window.
        self.typed: queue.Queue[str] = queue.Queue()
        self.wake_event = threading.Event()
        self.interrupt = threading.Event()
        self.sleep_requested = False
        self.mic_ok = True

    # -- talking to the window --------------------------------------------
    def emit(self, kind: str, data=None) -> None:
        if self.ui:
            self.ui(kind, data)

    def note(self, text: str) -> None:
        if self.ui:
            self.emit("system", text)
        else:
            print(f"  ({text})", file=sys.stderr)

    def submit_text(self, text: str) -> None:
        self.typed.put(text)
        self.wake_event.set()
        self.interrupt.set()

    def request_wake(self) -> None:
        self.wake_event.set()

    def request_sleep(self) -> None:
        self.sleep_requested = True
        self.interrupt.set()

    def say(self, text: str) -> None:
        self.emit("state", "speaking")
        self.emit("jarvis", text)
        self.speaker.say(text)

    # -- top level --------------------------------------------------------
    def run(self) -> None:
        if not self.brain.available():
            self.note("Claude Code wasn't found. Install it and run `claude` once to log in, "
                      "then restart Jarvis. I can still open apps for you.")
        while True:
            self.sleep_until_woken()
            self.greet()
            self.converse()

    def sleep_until_woken(self) -> None:
        self.emit("state", "sleeping")
        self.sleep_requested = False
        if self.use_clap:
            from .clap import wait_for_double_clap

            print("\nJarvis is asleep. Clap twice to wake him.", flush=True)
            try:
                wait_for_double_clap(self.cfg["clap"], on_level=lambda lvl, _t: self.emit("level", lvl),
                                     stop=self.wake_event)
            except Exception as e:
                print(f"clap listening failed: {e!r}", file=sys.stderr)
                self.note("I can't hear the microphone, so clapping won't work. Press Wake or type instead.")
                self.use_clap = False
                self.wake_event.wait()
        elif self.ui:
            self.wake_event.wait()
        else:
            input("\nJarvis is asleep. Press Enter to wake him. ")
        self.wake_event.clear()

    def greet(self) -> None:
        self.emit("state", "thinking")
        note = ""
        try:
            note = weather.describe(weather.fetch(self.cfg["weather"]))
        except Exception as e:
            print(f"weather failed: {e!r}", file=sys.stderr)
            self.note("I couldn't get the weather just now.")
        self.brain.reset(note)
        greeting = f"{time_of_day()}, {self.address}."
        if note:
            greeting += f" {note}"
        self.say(f"{greeting} How may I help?")

    def converse(self) -> None:
        silent_turns = 0
        while True:
            heard = self.hear()
            if self.sleep_requested:
                self.say(f"Very good, {self.address}.")
                return
            if not heard:
                silent_turns += 1
                if silent_turns >= 2:
                    self.say(f"I'll be here if you need me, {self.address}.")
                    return
                continue
            silent_turns = 0
            self.emit("you", heard)
            if not self.handle(heard):
                return

    def hear(self) -> str | None:
        if self.text_mode:
            try:
                return input("You: ").strip() or None
            except EOFError:
                sys.exit(0)
        try:
            return self.typed.get_nowait()
        except queue.Empty:
            pass
        if self.sleep_requested:
            return None
        self.interrupt.clear()
        heard = None
        if self.mic_ok:
            self.emit("state", "listening")
            try:
                heard = self.listener.listen(cancel=self.interrupt, on_level=lambda lvl: self.emit("level", lvl))
            except Exception as e:
                print(f"microphone failed: {e!r}", file=sys.stderr)
                self.note("I can't hear the microphone, so please type to me instead.")
                self.mic_ok = False
        if not self.mic_ok:
            if not self.ui:
                raise SystemExit("No microphone. Run with --text to type instead.")
            self.emit("state", "idle")
            self.interrupt.wait()
        try:
            return self.typed.get_nowait()
        except queue.Empty:
            return heard

    # -- one request ------------------------------------------------------
    def handle(self, text: str) -> bool:
        """Responds to one request. Returns False when the conversation is over."""
        cleaned = text.strip()
        if SLEEP_PATTERN.match(cleaned):
            self.say(f"Very good, {self.address}.")
            return False

        # Fast path: "open Spotify" is handled locally without waiting for Claude.
        m = OPEN_PATTERN.match(cleaned)
        if m and " and " not in m.group("app"):
            opened = self.apps.open(m.group("app"))
            if opened:
                self.say(f"Opening {pretty(opened)}, {self.address}.")
                return True

        self.emit("state", "thinking")
        reply = self.brain.ask(cleaned)
        missing = []
        for app in reply["open_apps"]:
            if not self.apps.open(app):
                missing.append(app)
        for url in reply["open_urls"]:
            try:
                open_url(url)
            except Exception as e:
                self.note(f"couldn't open {url}: {e}")
        say = reply["say"]
        if missing:
            say += f" I'm afraid I couldn't find {' or '.join(missing)} on this computer."
        self.say(say)
        return not reply["end_conversation"]


def pretty(name: str) -> str:
    small = {"and", "of", "the", "for"}
    return " ".join(w if w in small else (w.upper() if len(w) <= 2 else w.capitalize()) for w in name.split())
