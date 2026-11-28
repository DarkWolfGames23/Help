"""Jarvis's brain: Claude, through your Claude Code login.

Each request runs `claude -p` (Claude Code's non-interactive mode), so it uses
whatever account you're signed in to with `claude` — no API key needed.
Replies come back as structured JSON so Jarvis knows what to say and which
apps or websites to open. Follow-up questions resume the same session, so
Claude remembers the conversation until Jarvis goes back to sleep.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime

from .config import HOME_DIR

SCHEMA = {
    "type": "object",
    "properties": {
        "say": {
            "type": "string",
            "description": "What Jarvis says out loud. Plain spoken English, no markdown.",
        },
        "open_apps": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Names of desktop applications to open, e.g. 'Spotify'. Empty if none.",
        },
        "open_urls": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Web addresses to open in the browser. Empty if none.",
        },
        "end_conversation": {
            "type": "boolean",
            "description": "True when the user is done (e.g. 'thanks, that's all', 'goodbye').",
        },
    },
    "required": ["say", "open_apps", "open_urls", "end_conversation"],
}

PERSONA = """You are J.A.R.V.I.S., a personal voice assistant running on the user's computer.
You speak with the calm, dry, impeccably polite manner of an English butler, addressing the user as "{address}".

Your replies are spoken aloud by a text-to-speech voice, so:
- Keep answers short: one to three sentences unless asked for more detail.
- No markdown, bullet points, emoji, code blocks or URLs in "say". Spell out symbols naturally.
- Round numbers sensibly for speech.

You can open applications and websites. When asked to open, launch or start something,
put the application's usual name in "open_apps" (e.g. "Google Chrome", "Spotify", "Visual Studio Code")
or a website in "open_urls", and briefly confirm in "say" (e.g. "Opening Spotify, {address}.").
Only open things the user asked for.
{search}
Set "end_conversation" to true when the user signals they are finished; give a brief farewell in "say".

Current local time: {now}.
{weather}"""


class Brain:
    def __init__(self, cfg: dict, address_as: str = "sir"):
        self.cfg = cfg
        self.address_as = address_as
        self.session_id: str | None = None
        self.weather_note = ""
        self.claude = shutil.which("claude")
        self.workdir = HOME_DIR / "brain"
        self.workdir.mkdir(parents=True, exist_ok=True)

    def available(self) -> bool:
        return self.claude is not None

    def reset(self, weather_note: str = "") -> None:
        self.session_id = None
        self.weather_note = weather_note

    def system_prompt(self) -> str:
        search = (
            "You can search the web for current information (news, scores, prices, facts that may have changed). "
            "Use it when the answer depends on recent events."
            if self.cfg.get("web_search")
            else "You cannot browse the web; say so if asked about very recent events."
        )
        return PERSONA.format(
            address=self.address_as,
            search=search,
            now=datetime.now().strftime("%A %d %B %Y, %H:%M"),
            weather=f"Weather right now: {self.weather_note}" if self.weather_note else "",
        )

    def build_command(self, text: str) -> list[str]:
        tools = "WebSearch,WebFetch" if self.cfg.get("web_search") else ""
        # The system prompt goes in a file and the question on stdin, so no
        # multi-line text has to survive shell quoting (matters on Windows).
        prompt_file = self.workdir / "system_prompt.txt"
        prompt_file.write_text(self.system_prompt(), encoding="utf-8")
        cmd = [
            self.claude or "claude", "-p",
            "--output-format", "json",
            "--json-schema", json.dumps(SCHEMA),
            "--system-prompt-file", str(prompt_file),
            "--tools", tools,
        ]
        if tools:
            cmd += ["--allowedTools", tools]
        if self.cfg.get("model"):
            cmd += ["--model", self.cfg["model"]]
        if self.session_id:
            cmd += ["--resume", self.session_id]
        return cmd

    def ask(self, text: str) -> dict:
        if not self.claude:
            return _reply("I can't reach my brain, I'm afraid. Claude Code doesn't appear to be installed.")
        try:
            proc = subprocess.run(
                self.build_command(text),
                input=text,
                capture_output=True,
                text=True,
                encoding="utf-8",
                cwd=self.workdir,
                timeout=self.cfg.get("timeout_seconds", 90),
            )
        except subprocess.TimeoutExpired:
            return _reply("My apologies, that took rather too long. Could you ask again?")
        return self.parse(proc.stdout, proc.stderr)

    def parse(self, stdout: str, stderr: str = "") -> dict:
        try:
            data = json.loads(stdout)
        except json.JSONDecodeError:
            print(f"  (Claude Code error: {(stderr or stdout).strip()[:300]})", file=sys.stderr)
            msg = (stderr + stdout).lower()
            if "login" in msg or "auth" in msg or "credential" in msg:
                return _reply("I'm not signed in to Claude Code. Please run claude in a terminal and log in.")
            return _reply("I'm afraid something went wrong on my end.")
        if data.get("session_id"):
            self.session_id = data["session_id"]
        if data.get("is_error"):
            print(f"  (Claude Code error: {data.get('result')})", file=sys.stderr)
            return _reply("I'm afraid I ran into a problem answering that.")
        out = data.get("structured_output")
        if not isinstance(out, dict):
            try:
                out = json.loads(data.get("result") or "")
            except (json.JSONDecodeError, TypeError):
                out = {"say": str(data.get("result") or "")}
        return {
            "say": str(out.get("say") or ""),
            "open_apps": [str(a) for a in out.get("open_apps") or []],
            "open_urls": [str(u) for u in out.get("open_urls") or []],
            "end_conversation": bool(out.get("end_conversation")),
        }


def _reply(say: str) -> dict:
    return {"say": say, "open_apps": [], "open_urls": [], "end_conversation": False}
