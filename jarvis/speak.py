"""Text to speech in a calm British voice.

Uses Microsoft's neural voices through edge-tts (free, needs internet). If that
fails, falls back to the computer's own British voice.
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys


class Speaker:
    def __init__(self, cfg: dict):
        self.voice = cfg["edge_voice"]
        self.rate = cfg["rate"]
        self.pitch = cfg["pitch"]
        self._edge_ok = True

    def say(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        print(f"Jarvis: {text}", flush=True)
        if self._edge_ok:
            try:
                self._say_edge(text)
                return
            except Exception as e:  # no internet, missing package, audio error
                print(f"  (neural voice unavailable: {e}; using the system voice)", file=sys.stderr)
                self._edge_ok = False
        self._say_system(text)

    # -- edge-tts ---------------------------------------------------------
    def _say_edge(self, text: str) -> None:
        import edge_tts
        import miniaudio
        import numpy as np
        import sounddevice as sd

        async def synth() -> bytes:
            comm = edge_tts.Communicate(text, self.voice, rate=self.rate, pitch=self.pitch)
            chunks = []
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    chunks.append(chunk["data"])
            return b"".join(chunks)

        mp3 = asyncio.run(synth())
        if not mp3:
            raise RuntimeError("no audio returned")
        decoded = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1)
        samples = np.frombuffer(decoded.samples, dtype=np.int16)
        sd.play(samples, decoded.sample_rate)
        sd.wait()

    # -- fallbacks --------------------------------------------------------
    def _say_system(self, text: str) -> None:
        if sys.platform == "darwin":
            subprocess.run(["say", "-v", "Daniel", "-r", "175", text])
            return
        if shutil.which("espeak-ng") or shutil.which("espeak"):
            exe = shutil.which("espeak-ng") or shutil.which("espeak")
            subprocess.run([exe, "-v", "en-gb", "-s", "160", text], stderr=subprocess.DEVNULL)
            return
        try:
            import pyttsx3

            engine = pyttsx3.init()
            for v in engine.getProperty("voices"):
                desc = f"{v.id} {v.name}".lower()
                if "gb" in desc or "uk" in desc or "george" in desc or "hazel" in desc:
                    engine.setProperty("voice", v.id)
                    break
            engine.setProperty("rate", 170)
            engine.say(text)
            engine.runAndWait()
        except Exception:
            pass  # text was already printed
