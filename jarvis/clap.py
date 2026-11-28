"""Double-clap wake detection.

A clap is a sudden, loud, short burst of sound. ClapDetector is fed the RMS
level of each small block of microphone audio and reports when it has heard
two claps close together. Speech, music and long noises are ignored because
they stay loud for longer than a clap does.
"""

from __future__ import annotations

import time

SAMPLE_RATE = 16000
BLOCK = 160  # 10 ms of audio per block


class ClapDetector:
    def __init__(
        self,
        sensitivity: float = 6.0,
        min_level: float = 0.04,
        max_clap_ms: float = 160,
        min_gap: float = 0.12,
        max_gap: float = 0.9,
    ):
        self.sensitivity = sensitivity
        self.min_level = min_level
        self.max_clap = max_clap_ms / 1000.0
        self.min_gap = min_gap
        self.max_gap = max_gap
        self.ambient = None  # running estimate of the room's background level
        self.burst_start = None
        self.burst_peak = 0.0
        self.claps: list[float] = []
        self.noisy = False  # set after a long noise; cleared once the room is quiet again

    def threshold(self) -> float:
        ambient = self.ambient if self.ambient is not None else self.min_level
        return max(self.min_level, ambient * self.sensitivity)

    def feed(self, level: float, now: float) -> bool:
        """Feed one block's RMS level. Returns True on a double clap."""
        if self.ambient is None:
            self.ambient = level
            return False

        trigger = self.threshold()

        if self.burst_start is None:
            if self.noisy:
                # Adapt slowly too, in case the room has simply got louder.
                self.ambient = 0.995 * self.ambient + 0.005 * level
                if level < trigger * 0.5:
                    self.noisy = False
                return False
            if level >= trigger:
                self.burst_start = now
                self.burst_peak = level
            else:
                # Only learn the room's level while it is quiet-ish.
                self.ambient = 0.98 * self.ambient + 0.02 * level
            self._expire(now)
            return False

        # Inside a burst: wait for it to die away.
        self.burst_peak = max(self.burst_peak, level)
        duration = now - self.burst_start
        if level < trigger * 0.5 or level < self.burst_peak * 0.25:
            start = self.burst_start
            self.burst_start = None
            if duration <= self.max_clap:
                return self._register(start)
            self.claps.clear()  # long noise, not a clap
        elif duration > self.max_clap * 3:
            # Something loud and sustained (speech, music). Reset.
            self.burst_start = None
            self.noisy = True
            self.claps.clear()
        return False

    def _register(self, t: float) -> bool:
        if self.claps:
            gap = t - self.claps[-1]
            if gap < self.min_gap:
                return False  # echo of the same clap
            if gap <= self.max_gap:
                self.claps.clear()
                return True
        self.claps = [t]
        return False

    def _expire(self, now: float) -> None:
        if self.claps and now - self.claps[-1] > self.max_gap:
            self.claps.clear()


def wait_for_double_clap(cfg: dict, on_level=None, stop=None) -> bool:
    """Block until a double clap is heard. Returns False if `stop` (a threading.Event) was set instead."""
    import numpy as np
    import sounddevice as sd

    detector = ClapDetector(
        sensitivity=cfg["sensitivity"],
        min_level=cfg["min_level"],
        max_clap_ms=cfg["max_clap_ms"],
        min_gap=cfg["min_gap"],
        max_gap=cfg["max_gap"],
    )
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", blocksize=BLOCK) as stream:
        while True:
            if stop is not None and stop.is_set():
                return False
            data, _ = stream.read(BLOCK)
            level = float(np.sqrt(np.mean(np.square(data))))
            if on_level:
                on_level(level, detector.threshold())
            if detector.feed(level, time.monotonic()):
                return True
