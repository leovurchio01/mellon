"""Simulate captured audio without accessing microphones or the system route."""
import contextlib
import numpy as np
from pathlib import Path
import runpy
import signal
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import wave

BASE = Path(__file__).resolve().parents[1]
ENGINE = BASE / "backend" / "lecture.py"


class CaptureLifecycleTests(unittest.TestCase):
    def test_restores_route_before_saving_final_chunk(self):
        phases = []

        @contextlib.contextmanager
        def route():
            phases.append("selected")
            try:
                yield
            finally:
                phases.append("restored")

        class Stream:
            def __init__(self, *, callback, **_):
                self.callback = callback
            def __enter__(self):
                self.callback(np.full((800, 2), 0.1, dtype=np.float32), 800, None, None)
                signal.raise_signal(signal.SIGINT)
                return self
            def __exit__(self, *_):
                self.callback(np.full((800, 2), 0.1, dtype=np.float32), 800, None, None)

        def fake_whisper(samples, **_):
            self.assertIn("restored", phases)
            phases.append("transcribed")
            return {"segments": [{"start": 0, "end": 0.1, "text": "synthetic recording"}]}

        previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
        modules = {
            "sounddevice": types.SimpleNamespace(query_devices=lambda *_: {"default_samplerate": 16000}, InputStream=Stream),
            "mlx_whisper": types.SimpleNamespace(transcribe=fake_whisper),
        }
        try:
            with tempfile.TemporaryDirectory() as scratch, \
                 patch.dict(sys.modules, modules), \
                 patch("audio_route.automatic_output", route), \
                 patch.object(sys, "argv", [str(ENGINE), "--recordings-dir", scratch, "Synthetic"]):
                runpy.run_path(str(ENGINE), run_name="__main__")
                (completed,) = Path(scratch).iterdir()
                self.assertIn("synthetic recording", (completed / "transcript.txt").read_text())
                with wave.open(str(completed / "audio.wav"), "rb") as wav:
                    self.assertEqual(1600, wav.getnframes())
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
        self.assertEqual(["selected", "restored", "transcribed"], phases)
