"""Jarvis's window: a glowing orb that shows what he's doing, the conversation,
and a box to type into. Built with tkinter, which comes with Python.

Jarvis himself runs on a background thread; everything he reports arrives
through a queue and is drawn by the window on its own thread.
"""

from __future__ import annotations

import math
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path

from .config import HOME_DIR

# -- look ---------------------------------------------------------------------
BG = "#070b10"
PANEL = "#0e151d"
LINE = "#1b2733"
TEXT = "#d6e2ea"
MUTED = "#6c7f8e"
CYAN = "#4fd1ff"
AMBER = "#ffb347"
SLEEP_BLUE = "#2f6f8e"
RED = "#ff6b6b"

if sys.platform == "win32":
    FONT = "Segoe UI"
elif sys.platform == "darwin":
    FONT = "Helvetica Neue"
else:
    FONT = "DejaVu Sans"

STATES = {
    # state: (orb colour, status text, spin speed)
    "sleeping": (SLEEP_BLUE, "Asleep — clap twice or press Wake", 0.4),
    "listening": (CYAN, "Listening…", 1.0),
    "thinking": (AMBER, "Thinking…", 5.0),
    "speaking": ("#8be6ff", "Speaking", 1.6),
    "idle": (CYAN, "Type a message below", 0.6),
}


def blend(c1: str, c2: str, t: float) -> str:
    """Mix two #rrggbb colours; t=0 gives c1, t=1 gives c2."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


class Orb:
    """The animated circle in the middle of the window."""

    def __init__(self, canvas: tk.Canvas, size: int):
        self.c = canvas
        self.size = size
        self.state = "sleeping"
        self.color = SLEEP_BLUE
        self.level = 0.0  # smoothed mic level
        self.angle = 0.0
        self.t0 = time.monotonic()

    def set_level(self, rms: float) -> None:
        target = min(1.0, math.sqrt(max(rms, 0.0)) * 3.0)
        self.level = max(target, self.level * 0.85)

    def draw(self) -> None:
        c, s = self.c, self.size
        t = time.monotonic() - self.t0
        target, _, speed = STATES.get(self.state, STATES["idle"])
        self.color = blend(self.color, target, 0.12)
        self.angle = (self.angle + speed * 2.2) % 360
        self.level *= 0.92

        if self.state == "sleeping":
            pulse = 0.05 * (1 + math.sin(t * 1.3)) + self.level * 0.15
        elif self.state == "listening":
            pulse = 0.03 + self.level * 0.45
        elif self.state == "speaking":
            pulse = 0.12 + 0.08 * math.sin(t * 9) * math.sin(t * 3.7)
        elif self.state == "thinking":
            pulse = 0.06 + 0.04 * math.sin(t * 6)
        else:
            pulse = 0.04 * (1 + math.sin(t * 2))

        c.delete("all")
        cx = cy = s / 2
        base = s * 0.24
        col = self.color

        # Soft glow: rings fading into the background.
        for i in range(10, 0, -1):
            r = base * (1.05 + pulse) + i * s * 0.022
            c.create_oval(cx - r, cy - r, cx + r, cy + r, outline="",
                          fill=blend(BG, col, 0.05 + 0.025 * (10 - i) * (0.6 + pulse)))

        # Outer rotating arcs.
        r = s * 0.44
        for k in range(3):
            start = self.angle + k * 120
            c.create_arc(cx - r, cy - r, cx + r, cy + r, start=start, extent=70,
                         style="arc", outline=blend(BG, col, 0.75), width=2)
        r2 = s * 0.40
        for k in range(6):
            start = -self.angle * 0.6 + k * 60
            c.create_arc(cx - r2, cy - r2, cx + r2, cy + r2, start=start, extent=22,
                         style="arc", outline=blend(BG, col, 0.35), width=5)

        # Tick marks.
        r_in, r_out = s * 0.335, s * 0.355
        for k in range(48):
            a = math.radians(k * 7.5 + self.angle * 0.2)
            bright = 0.55 if k % 4 == 0 else 0.2
            c.create_line(cx + r_in * math.cos(a), cy + r_in * math.sin(a),
                          cx + r_out * math.cos(a), cy + r_out * math.sin(a),
                          fill=blend(BG, col, bright), width=2 if k % 4 == 0 else 1)

        # Core.
        rc = base * (1 + pulse)
        c.create_oval(cx - rc, cy - rc, cx + rc, cy + rc, fill=blend(BG, col, 0.28),
                      outline=col, width=2)
        rc2 = rc * 0.62
        c.create_oval(cx - rc2, cy - rc2, cx + rc2, cy + rc2, fill=blend(BG, col, 0.55), outline="")
        rc3 = rc * 0.3
        c.create_oval(cx - rc3, cy - rc3, cx + rc3, cy + rc3, fill=blend(col, "#ffffff", 0.55), outline="")


class StderrToWindow:
    """Shows Jarvis's own notes like '(couldn't get the weather…)' in the window,
    and keeps everything else in a log file for troubleshooting."""

    def __init__(self, post):
        self.post = post
        self.buf = ""
        HOME_DIR.mkdir(parents=True, exist_ok=True)
        self.log = open(Path(HOME_DIR) / "jarvis.log", "a", encoding="utf-8", buffering=1)

    def write(self, text: str) -> int:
        self.log.write(text)
        self.buf += text
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            if line.startswith("  (") and line.endswith(")") and "listening" not in line:
                self.post("system", line.strip()[1:-1])
        return len(text)

    def flush(self) -> None:
        self.log.flush()


class JarvisWindow:
    def __init__(self, cfg: dict, use_clap: bool = True):
        self.cfg = cfg
        self.events: queue.Queue = queue.Queue()
        self.root = root = tk.Tk()
        root.title("Jarvis")
        root.configure(bg=BG)
        root.geometry("440x760")
        root.minsize(380, 600)
        root.protocol("WM_DELETE_WINDOW", self.quit)

        # Header
        head = tk.Frame(root, bg=BG)
        head.pack(fill="x", padx=20, pady=(18, 0))
        tk.Label(head, text="J . A . R . V . I . S .", font=(FONT, 15, "bold"), fg=CYAN, bg=BG).pack(side="left")
        self.clock = tk.Label(head, text="", font=(FONT, 11), fg=MUTED, bg=BG)
        self.clock.pack(side="right")

        # Orb
        size = 300
        self.canvas = tk.Canvas(root, width=size, height=size, bg=BG, highlightthickness=0)
        self.canvas.pack(pady=(4, 0))
        self.orb = Orb(self.canvas, size)
        self.status = tk.Label(root, text=STATES["sleeping"][1], font=(FONT, 12), fg=MUTED, bg=BG)
        self.status.pack(pady=(0, 10))

        # Controls (packed before the transcript so they keep their space)
        bottom = tk.Frame(root, bg=BG)
        bottom.pack(side="bottom", fill="x", padx=16, pady=(8, 16))
        entry_wrap = tk.Frame(bottom, bg=LINE, padx=1, pady=1)
        entry_wrap.pack(side="left", fill="x", expand=True)
        self.entry = tk.Entry(entry_wrap, font=(FONT, 12), bg=PANEL, fg=TEXT, insertbackground=CYAN,
                              relief="flat", highlightthickness=0)
        self.entry.pack(fill="x", ipady=9, ipadx=8)
        self.entry.bind("<Return>", lambda e: self.send())
        self._placeholder(True)
        self.entry.bind("<FocusIn>", lambda e: self._placeholder(False))
        self.entry.bind("<FocusOut>", lambda e: self._placeholder(not self.entry.get()))
        self.send_btn = self._button(bottom, "Send", self.send, primary=True)
        self.send_btn.pack(side="left", padx=(8, 0))
        self.wake_btn = self._button(bottom, "Wake", self.toggle_wake)
        self.wake_btn.pack(side="left", padx=(8, 0))

        # Transcript
        wrap = tk.Frame(root, bg=LINE, padx=1, pady=1)
        wrap.pack(fill="both", expand=True, padx=16)
        self.log = tk.Text(wrap, bg=PANEL, fg=TEXT, font=(FONT, 11), wrap="word", relief="flat",
                           padx=14, pady=12, spacing1=2, spacing3=8, highlightthickness=0,
                           cursor="arrow", state="disabled")
        scroll = tk.Scrollbar(wrap, command=self.log.yview, bg=PANEL, troughcolor=PANEL,
                              activebackground=LINE, relief="flat", borderwidth=0, width=10)
        self.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        self.log.tag_configure("who_jarvis", foreground=CYAN, font=(FONT, 9, "bold"))
        self.log.tag_configure("who_you", foreground=AMBER, font=(FONT, 9, "bold"))
        self.log.tag_configure("jarvis", foreground=TEXT)
        self.log.tag_configure("you", foreground="#f3e3c8")
        self.log.tag_configure("system", foreground=MUTED, font=(FONT, 10, "italic"))

        self.state = "sleeping"
        self.awake = False

        # Start Jarvis on a background thread.
        sys.stderr = StderrToWindow(self.post)
        from .assistant import Jarvis

        self.jarvis = Jarvis(cfg, use_clap=use_clap, ui=self.post)
        threading.Thread(target=self._run_jarvis, daemon=True).start()

        self.add("system", "Clap twice, press Wake, or just type, to get my attention.")
        self.tick()

    # -- widgets ------------------------------------------------------------
    def _button(self, parent, text, command, primary=False):
        bg = CYAN if primary else PANEL
        fg = BG if primary else TEXT
        b = tk.Label(parent, text=text, font=(FONT, 11, "bold"), bg=bg, fg=fg, padx=14, pady=9,
                     cursor="hand2", highlightthickness=1, highlightbackground=CYAN if primary else LINE)
        b.bind("<Button-1>", lambda e: command())
        hover = blend(bg, "#ffffff", 0.15)
        b.bind("<Enter>", lambda e: b.configure(bg=hover))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        return b

    def _placeholder(self, show: bool) -> None:
        hint = "Type to Jarvis…"
        if show and not self.entry.get():
            self.entry.insert(0, hint)
            self.entry.configure(fg=MUTED)
        elif not show and self.entry.get() == hint and self.entry.cget("fg") == MUTED:
            self.entry.delete(0, "end")
            self.entry.configure(fg=TEXT)

    def add(self, kind: str, text: str) -> None:
        self.log.configure(state="normal")
        if kind == "jarvis":
            self.log.insert("end", "JARVIS\n", "who_jarvis")
            self.log.insert("end", text + "\n", "jarvis")
        elif kind == "you":
            self.log.insert("end", "YOU\n", "who_you")
            self.log.insert("end", text + "\n", "you")
        else:
            self.log.insert("end", text + "\n", "system")
        self.log.configure(state="disabled")
        self.log.see("end")

    # -- actions ------------------------------------------------------------
    def send(self) -> None:
        text = self.entry.get().strip()
        if not text or self.entry.cget("fg") == MUTED:
            return
        self.entry.delete(0, "end")
        self.jarvis.submit_text(text)

    def toggle_wake(self) -> None:
        if self.awake:
            self.jarvis.request_sleep()
        else:
            self.jarvis.request_wake()

    def quit(self) -> None:
        self.root.destroy()
        sys.exit(0)

    # -- events from Jarvis ---------------------------------------------------
    def post(self, kind: str, data=None) -> None:
        """Called from Jarvis's thread."""
        self.events.put((kind, data))

    def _run_jarvis(self) -> None:
        try:
            self.jarvis.run()
        except Exception as e:  # keep the window alive and tell the user
            self.post("system", f"Something went wrong: {e}. Restart Jarvis to try again.")
            self.post("state", "idle")

    def tick(self) -> None:
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == "state":
                    self.state = self.orb.state = data
                    self.status.configure(text=STATES.get(data, STATES["idle"])[1])
                    self.awake = data != "sleeping"
                    self.wake_btn.configure(text="Sleep" if self.awake else "Wake")
                elif kind == "level":
                    self.orb.set_level(data)
                elif kind in ("you", "jarvis", "system"):
                    self.add(kind, data)
        except queue.Empty:
            pass
        self.orb.draw()
        self.clock.configure(text=time.strftime("%H:%M"))
        self.root.after(33, self.tick)

    def run(self) -> None:
        self.root.mainloop()


def main(cfg: dict, use_clap: bool = True) -> None:
    JarvisWindow(cfg, use_clap=use_clap).run()
