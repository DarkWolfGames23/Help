"""Run Jarvis:  python -m jarvis  [--console] [--text] [--no-clap] [--test-clap] [--say TEXT]"""

from __future__ import annotations

import argparse
import sys

from . import config


def main() -> None:
    ap = argparse.ArgumentParser(prog="jarvis", description="A voice assistant that wakes when you clap twice.")
    ap.add_argument("--config", help="path to a config.toml (default: ~/.jarvis/config.toml or ./config.toml)")
    ap.add_argument("--console", action="store_true", help="run in the terminal instead of a window")
    ap.add_argument("--no-clap", action="store_true", help="wake with the Enter key instead of clapping")
    ap.add_argument("--text", action="store_true", help="type instead of talking (Jarvis still speaks)")
    ap.add_argument("--test-clap", action="store_true", help="show microphone levels to tune clap detection")
    ap.add_argument("--say", metavar="TEXT", help="speak TEXT in Jarvis's voice and exit")
    args = ap.parse_args()
    cfg = config.load(args.config)

    try:
        if args.say:
            from .speak import Speaker

            Speaker(cfg["voice"]).say(args.say)
        elif args.test_clap:
            test_clap(cfg)
        elif args.console or args.text or not gui_available():
            from .assistant import Jarvis

            Jarvis(cfg, text_mode=args.text, use_clap=not args.no_clap).run()
        else:
            from .gui import main as gui_main

            gui_main(cfg, use_clap=not args.no_clap)
    except KeyboardInterrupt:
        print("\nGoodbye.")
    except OSError as e:
        if "PortAudio" in str(e):
            sys.exit("PortAudio isn't installed. On Linux run: sudo apt install libportaudio2")
        raise


def gui_available() -> bool:
    try:
        import tkinter  # noqa: F401
        return True
    except ImportError:
        print("(tkinter isn't installed, so running in the terminal. On Linux: sudo apt install python3-tk)")
        return False


def test_clap(cfg: dict) -> None:
    from .clap import wait_for_double_clap

    print("Clap twice. The bar shows the mic level; '|' marks the clap threshold. Ctrl+C to stop.\n")

    def show(level: float, threshold: float) -> None:
        width = 50
        scale = max(threshold * 2, 0.01)
        bar = int(min(level / scale, 1) * width)
        mark = width // 2
        line = "".join("#" if i < bar else ("|" if i == mark else " ") for i in range(width))
        print(f"\r[{line}] level {level:.3f}  threshold {threshold:.3f}", end="", flush=True)

    while True:
        wait_for_double_clap(cfg["clap"], on_level=show)
        print("\n  >>> Double clap detected!\n")


if __name__ == "__main__":
    main()
