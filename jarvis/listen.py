"""Record what you say and turn it into text."""

from __future__ import annotations

import sys

SAMPLE_RATE = 16000
BLOCK = 480  # 30 ms


def record_utterance(wait_seconds: float, pause_seconds: float, max_seconds: float, cancel=None, on_level=None):
    """Record from the mic until you stop talking. Returns int16 numpy audio, or None if silent."""
    import numpy as np
    import sounddevice as sd

    blocks_per_sec = SAMPLE_RATE / BLOCK
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=BLOCK) as stream:
        # Measure the room for a moment so we know what "silence" sounds like.
        calib = [stream.read(BLOCK)[0] for _ in range(int(0.3 * blocks_per_sec))]
        noise = float(np.mean([np.sqrt(np.mean(b.astype(np.float32) ** 2)) for b in calib]))
        start_level = max(500.0, noise * 3.0)
        keep_level = max(350.0, noise * 2.0)

        pre_roll: list = []
        frames: list = []
        speaking = False
        quiet = 0
        waited = 0
        while True:
            if cancel is not None and cancel.is_set():
                return None
            block, _ = stream.read(BLOCK)
            level = float(np.sqrt(np.mean(block.astype(np.float32) ** 2)))
            if on_level:
                on_level(level / 32768.0)
            if not speaking:
                pre_roll = (pre_roll + [block.copy()])[-10:]
                waited += 1
                if level >= start_level:
                    speaking = True
                    frames = list(pre_roll)
                elif waited > wait_seconds * blocks_per_sec:
                    return None
                continue
            frames.append(block.copy())
            quiet = quiet + 1 if level < keep_level else 0
            if quiet > pause_seconds * blocks_per_sec or len(frames) > max_seconds * blocks_per_sec:
                break
    if len(frames) < 0.4 * blocks_per_sec:
        return None
    return np.concatenate(frames).reshape(-1)


class Listener:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.engine = cfg["engine"]
        self._whisper = None

    def listen(self, cancel=None, on_level=None) -> str | None:
        print("  (listening…)", flush=True)
        audio = record_utterance(self.cfg["wait_seconds"], self.cfg["pause_seconds"], self.cfg["max_seconds"],
                                 cancel=cancel, on_level=on_level)
        if audio is None:
            return None
        text = self._transcribe(audio)
        if text:
            print(f"You: {text}", flush=True)
        return text or None

    def _transcribe(self, audio) -> str:
        if self.engine == "whisper":
            return self._whisper_transcribe(audio)
        import speech_recognition as sr

        data = sr.AudioData(audio.tobytes(), SAMPLE_RATE, 2)
        try:
            return sr.Recognizer().recognize_google(data, language=self.cfg["language"])
        except sr.UnknownValueError:
            return ""
        except sr.RequestError as e:
            print(f"  (speech recognition failed: {e})", file=sys.stderr)
            return ""

    def _whisper_transcribe(self, audio) -> str:
        import numpy as np

        if self._whisper is None:
            from faster_whisper import WhisperModel

            print("  (loading Whisper model, first time only…)", flush=True)
            self._whisper = WhisperModel(self.cfg["whisper_model"], device="auto", compute_type="int8")
        segments, _ = self._whisper.transcribe(audio.astype(np.float32) / 32768.0, language="en", beam_size=1)
        return " ".join(s.text.strip() for s in segments).strip()
