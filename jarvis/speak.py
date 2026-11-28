"""Text to speech in a calm British voice.

Uses Microsoft's neural voices through edge-tts (free, needs internet). If that
fails, falls back to the computer's own British voice.
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys
import time

# Windows' built-in speech engine. Prefers a British voice if one is installed.
WINDOWS_SPEAK = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$gb = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -eq 'en-GB' } | Select-Object -First 1
if ($gb) { $s.SelectVoice($gb.VoiceInfo.Name) }
else {
  $male = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Gender -eq 'Male' } | Select-Object -First 1
  if ($male) { $s.SelectVoice($male.VoiceInfo.Name) }
}
$s.Rate = -1
$s.Speak([Console]::In.ReadToEnd())
"""


class Speaker:
    def __init__(self, cfg: dict):
        self.voice = cfg["edge_voice"]
        self.rate = cfg["rate"]
        self.pitch = cfg["pitch"]
        self._edge_failures = 0
        self._edge_retry_at = 0.0

    def say(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        print(f"Jarvis: {text}", flush=True)
        if time.monotonic() >= self._edge_retry_at:
            for attempt in range(2):  # connections sometimes drop; try twice
                try:
                    self._say_edge(text)
                    self._edge_failures = 0
                    return
                except ImportError as e:
                    error = e
                    break
                except Exception as e:  # no internet, blocked connection, audio error
                    error = e
            self._edge_failures += 1
            print(f"British voice failed: {error!r}", file=sys.stderr)  # details for the log
            if self._edge_failures == 1:
                print("  (The British voice can't connect right now, so I'm using the backup voice.)", file=sys.stderr)
            if self._edge_failures >= 3:
                # Stop waiting on it for a while, then try again.
                self._edge_retry_at = time.monotonic() + 300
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
        if sys.platform == "win32":
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", WINDOWS_SPEAK],
                input=text, text=True, encoding="utf-8",
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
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
