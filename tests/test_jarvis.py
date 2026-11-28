import json

from jarvis.apps import AppLauncher, normalise
from jarvis.assistant import OPEN_PATTERN, SLEEP_PATTERN, time_of_day
from jarvis.brain import Brain
from jarvis.clap import ClapDetector
from jarvis.weather import describe


def run_detector(events, quiet=0.005, duration=3.0, step=0.01):
    """events: list of (start_time, length_seconds, level). Returns times of detections."""
    d = ClapDetector()
    hits = []
    t = 0.0
    while t < duration:
        level = quiet
        for start, length, lvl in events:
            if start <= t < start + length:
                level = lvl
        if d.feed(level, t):
            hits.append(round(t, 2))
        t += step
    return hits


def test_double_clap_detected():
    assert len(run_detector([(1.0, 0.03, 0.5), (1.4, 0.03, 0.5)])) == 1


def test_single_clap_ignored():
    assert run_detector([(1.0, 0.03, 0.5)]) == []


def test_claps_too_far_apart_ignored():
    assert run_detector([(0.5, 0.03, 0.5), (2.0, 0.03, 0.5)], duration=3) == []


def test_sustained_noise_ignored():
    # Talking or music: loud for a long time, then a clap-like blip.
    assert run_detector([(0.5, 1.0, 0.5), (1.6, 0.03, 0.5)]) == []


def test_quiet_sounds_ignored():
    assert run_detector([(1.0, 0.03, 0.02), (1.4, 0.03, 0.02)]) == []


def test_open_pattern():
    assert OPEN_PATTERN.match("open Spotify").group("app") == "Spotify"
    assert OPEN_PATTERN.match("Jarvis, could you open up Google Chrome please").group("app") == "Google Chrome"
    assert OPEN_PATTERN.match("what's the weather") is None
    assert SLEEP_PATTERN.match("That's all")


def test_app_matching():
    launcher = AppLauncher({"music": "Spotify"})
    launcher._apps = {
        "google chrome": ("mac", "/Applications/Google Chrome.app"),
        "visual studio code": ("mac", "/Applications/Visual Studio Code.app"),
        "spotify": ("mac", "/Applications/Spotify.app"),
        "calculator": ("mac", "/System/Applications/Calculator.app"),
    }
    assert launcher.find("chrome")[0] == "google chrome"
    assert launcher.find("VS Code")[0] == "visual studio code"
    assert launcher.find("the Spotify app")[0] == "spotify"
    assert launcher.find("calculater")[0] == "calculator"
    assert launcher.find("music")[1] == "custom"
    assert launcher.find("photoshop") is None
    assert normalise("Spotify.app") == "spotify"


def test_brain_parses_structured_output():
    b = Brain({"web_search": False}, "sir")
    out = b.parse(json.dumps({
        "session_id": "abc", "is_error": False,
        "structured_output": {"say": "Opening Spotify, sir.", "open_apps": ["Spotify"], "open_urls": [],
                              "end_conversation": False},
    }))
    assert out["open_apps"] == ["Spotify"] and b.session_id == "abc"
    cmd = b.build_command("hi")
    assert "--resume" in cmd and "--system-prompt-file" in cmd


def test_brain_handles_garbage():
    assert "wrong" in Brain({}, "sir").parse("not json", "boom")["say"]


def test_weather_description():
    text = describe({"place": "London", "temp": 8, "feels_like": 4, "conditions": "light rain",
                     "high": 10, "low": 5, "rain_chance": 70})
    assert "London" in text and "umbrella" in text and "feels more like 4" in text


def test_time_of_day():
    from datetime import datetime
    assert time_of_day(datetime(2026, 1, 1, 9)) == "Good morning"
    assert time_of_day(datetime(2026, 1, 1, 20)) == "Good evening"


def test_auto_units():
    from jarvis.weather import use_fahrenheit
    assert use_fahrenheit("auto", "US") and not use_fahrenheit("auto", "GB")
    assert use_fahrenheit("fahrenheit", "GB") and not use_fahrenheit("celsius", "US")


def test_speaker_falls_back_and_retries():
    from jarvis.speak import Speaker
    sp = Speaker({"edge_voice": "x", "rate": "+0%", "pitch": "+0Hz"})
    calls = {"edge": 0, "system": 0}
    def bad_edge(t):
        calls["edge"] += 1
        raise OSError("network name is no longer available")
    sp._say_edge = bad_edge
    sp._say_system = lambda t: calls.__setitem__("system", calls["system"] + 1)
    sp.say("one"); sp.say("two")
    assert calls == {"edge": 4, "system": 2}  # retried, not given up after one failure
