"""Find and open installed applications on macOS, Windows and Linux."""

from __future__ import annotations

import difflib
import os
import re
import shlex
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

# Things people say vs. what the app is actually called.
SPOKEN_ALIASES = {
    "chrome": ["google chrome", "chromium"],
    "browser": ["safari", "google chrome", "firefox", "microsoft edge"],
    "vs code": ["visual studio code", "code"],
    "vscode": ["visual studio code", "code"],
    "code": ["visual studio code"],
    "edge": ["microsoft edge"],
    "word": ["microsoft word"],
    "excel": ["microsoft excel"],
    "powerpoint": ["microsoft powerpoint"],
    "outlook": ["microsoft outlook"],
    "teams": ["microsoft teams"],
    "terminal": ["terminal", "windows terminal", "gnome terminal", "konsole", "command prompt"],
    "files": ["finder", "file explorer", "files", "nautilus", "dolphin"],
    "file explorer": ["file explorer", "finder", "files"],
    "calculator": ["calculator", "gnome calculator", "kcalc"],
    "settings": ["system settings", "system preferences", "settings"],
    "notepad": ["notepad", "textedit", "text editor", "gedit"],
}

WINDOWS_BUILTINS = {
    "notepad": "notepad",
    "calculator": "calc",
    "paint": "mspaint",
    "file explorer": "explorer",
    "explorer": "explorer",
    "command prompt": "cmd",
    "task manager": "taskmgr",
    "settings": "ms-settings:",
}


def normalise(name: str) -> str:
    name = name.lower().replace("&", " and ")
    name = re.sub(r"\.(app|lnk|desktop|exe)$", "", name)
    name = re.sub(r"[^a-z0-9+ ]", " ", name)
    name = re.sub(r"^(the|my) ", "", name.strip())
    name = re.sub(r" (app|application|program)$", "", name)
    return re.sub(r"\s+", " ", name).strip()


class AppLauncher:
    def __init__(self, custom: dict | None = None):
        self.custom = {normalise(k): v for k, v in (custom or {}).items()}
        self._apps: dict[str, tuple[str, str]] | None = None  # name -> (kind, target)

    # -- discovery --------------------------------------------------------
    @property
    def apps(self) -> dict[str, tuple[str, str]]:
        if self._apps is None:
            self._apps = self._discover()
        return self._apps

    def _discover(self) -> dict[str, tuple[str, str]]:
        found: dict[str, tuple[str, str]] = {}
        if sys.platform == "darwin":
            roots = ["/Applications", "/System/Applications", "/System/Applications/Utilities",
                     "/Applications/Utilities", str(Path.home() / "Applications")]
            for root in roots:
                for p in Path(root).glob("*.app") if Path(root).is_dir() else []:
                    found.setdefault(normalise(p.stem), ("mac", str(p)))
                for p in Path(root).glob("*/*.app") if Path(root).is_dir() else []:
                    found.setdefault(normalise(p.stem), ("mac", str(p)))
        elif sys.platform == "win32":
            roots = [
                Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Microsoft/Windows/Start Menu/Programs",
                Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
            ]
            for root in roots:
                if root.is_dir():
                    for p in root.rglob("*.lnk"):
                        n = normalise(p.stem)
                        if "uninstall" not in n:
                            found.setdefault(n, ("win", str(p)))
            for n, cmd in WINDOWS_BUILTINS.items():
                found.setdefault(n, ("wincmd", cmd))
        else:
            roots = [
                Path.home() / ".local/share/applications",
                Path("/usr/share/applications"),
                Path("/usr/local/share/applications"),
                Path("/var/lib/flatpak/exports/share/applications"),
                Path.home() / ".local/share/flatpak/exports/share/applications",
                Path("/var/lib/snapd/desktop/applications"),
            ]
            for root in roots:
                if root.is_dir():
                    for p in root.glob("*.desktop"):
                        name, hidden = _desktop_name(p)
                        if name and not hidden:
                            found.setdefault(normalise(name), ("linux", str(p)))
                            found.setdefault(normalise(p.stem.split(".")[-1]), ("linux", str(p)))
        return found

    # -- matching ---------------------------------------------------------
    def find(self, spoken: str) -> tuple[str, str, str] | None:
        """Returns (display name, kind, target) or None."""
        q = normalise(spoken)
        if not q:
            return None
        if q in self.custom:
            return spoken, "custom", self.custom[q]
        apps = self.apps
        if q in apps:
            return q, *apps[q]
        for alias in SPOKEN_ALIASES.get(q, []):
            if alias in apps:
                return alias, *apps[alias]
        # "spotify" -> "spotify music", "chrome" -> "google chrome"
        words = set(q.split())
        partial = [n for n in apps if words <= set(n.split())]
        if partial:
            best = min(partial, key=len)
            return best, *apps[best]
        close = difflib.get_close_matches(q, list(apps), n=1, cutoff=0.75)
        if close:
            return close[0], *apps[close[0]]
        if shutil.which(q.replace(" ", "-")) and sys.platform not in ("darwin", "win32"):
            return q, "exe", shutil.which(q.replace(" ", "-"))
        return None

    # -- launching --------------------------------------------------------
    def open(self, spoken: str) -> str | None:
        """Opens the app. Returns its name, or None if it couldn't be found."""
        match = self.find(spoken)
        if not match:
            return None
        name, kind, target = match
        try:
            _launch(kind, target)
        except Exception as e:
            print(f"  (couldn't open {name}: {e})", file=sys.stderr)
            return None
        return name


def open_url(url: str) -> None:
    if not re.match(r"^https?://", url):
        url = "https://" + url
    webbrowser.open(url)


def _launch(kind: str, target: str) -> None:
    detach = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    if kind == "custom":
        if re.match(r"^https?://", target):
            return open_url(target)
        if sys.platform == "darwin" and not os.path.exists(target) and "/" not in target:
            subprocess.Popen(["open", "-a", target], **detach)
        elif os.path.exists(target):
            _open_path(target)
        else:
            subprocess.Popen(target, shell=True, **detach)
    elif kind == "mac":
        subprocess.Popen(["open", target], **detach)
    elif kind == "win":
        os.startfile(target)  # type: ignore[attr-defined]
    elif kind == "wincmd":
        subprocess.Popen(f'start "" {target}', shell=True, **detach)
    elif kind == "linux":
        desktop_id = Path(target).name
        if shutil.which("gtk-launch"):
            subprocess.Popen(["gtk-launch", desktop_id], start_new_session=True, **detach)
        else:
            subprocess.Popen(_desktop_exec(Path(target)), start_new_session=True, **detach)
    else:
        subprocess.Popen([target], start_new_session=True, **detach)


def _open_path(path: str) -> None:
    if sys.platform == "darwin":
        subprocess.Popen(["open", path])
    elif sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", path], start_new_session=True)


def _desktop_entry(path: Path) -> dict[str, str]:
    entry: dict[str, str] = {}
    in_main = False
    try:
        for line in path.read_text(errors="ignore").splitlines():
            line = line.strip()
            if line.startswith("["):
                in_main = line == "[Desktop Entry]"
            elif in_main and "=" in line:
                k, v = line.split("=", 1)
                entry.setdefault(k.strip(), v.strip())
    except OSError:
        pass
    return entry


def _desktop_name(path: Path) -> tuple[str, bool]:
    e = _desktop_entry(path)
    hidden = e.get("NoDisplay") == "true" or e.get("Hidden") == "true" or e.get("Type", "Application") != "Application"
    return e.get("Name", ""), hidden


def _desktop_exec(path: Path) -> list[str]:
    cmd = _desktop_entry(path).get("Exec", "")
    cmd = re.sub(r"%[a-zA-Z]", "", cmd)
    return shlex.split(cmd)
