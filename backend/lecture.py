import argparse
import os
from contextlib import nullcontext
from audio_route import AudioRoutingError, automatic_output
from silence import SilenceMonitor
import queue
import signal
import time
import threading
import wave
import math
from datetime import datetime
from pathlib import Path

import numpy as np
import sounddevice as sd
import mlx_whisper
from scipy.signal import resample_poly


MODEL = os.environ.get("MELLON_MODEL", "mlx-community/whisper-large-v3-turbo")
DEFAULT_CHUNK_SECONDS = 10
DEVICE = "BlackHole 2ch"

parser = argparse.ArgumentParser()
parser.add_argument("name", help="Lecture name")
parser.add_argument("--lang", default="en")
parser.add_argument("--chunk-seconds", type=int, default=DEFAULT_CHUNK_SECONDS,
                    help="Seconds per live transcript block (default: %(default)s)")
parser.add_argument("--keep-output", action="store_true", help="Do not change the default output")
default_home = Path(os.environ.get("MELLON_HOME", Path.home() / "Library/Application Support/Mellon"))
parser.add_argument("--recordings-dir", type=Path, default=default_home / "recordings")
args = parser.parse_args()
args.name = args.name.strip()
if (not args.name or len(args.name.encode("utf-8")) > 200
        or "/" in args.name or "\\" in args.name
        or any(ord(char) < 32 or ord(char) == 127 for char in args.name)):
    parser.error("Choose a title under 200 bytes without slashes or control characters.")
if not 5 <= args.chunk_seconds <= 60:
    parser.error("--chunk-seconds must be between 5 and 60")

device = sd.query_devices(DEVICE, "input")
rate = int(device["default_samplerate"])

folder = args.recordings_dir / (
    datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    + "_" + Path(args.name).name
)
folder.mkdir(mode=0o700, parents=True, exist_ok=False)

audio_path = folder / "audio.wav"
text_path = folder / "transcript.txt"

audio_queue = queue.Queue()
whisper_queue = queue.Queue()

buffer = []
buffer_frames = 0
processed_frames = 0
completed_frames = 0
had_errors = False
worker_failures = []
stop_requested = False


def request_stop(signum, frame):
    global stop_requested
    stop_requested = True


def timestamp(seconds):
    seconds = int(seconds)
    return (
        f"{seconds // 3600:02}:"
        f"{seconds % 3600 // 60:02}:"
        f"{seconds % 60:02}"
    )


# Capture system audio continuously.
def audio_callback(indata, frames, time_info, status):
    if status:
        print(f"Audio warning: {status}", flush=True)

    audio_queue.put(indata.copy())


# Transcribe in a separate thread.
# Recording continues during inference.
def transcriber():
    global completed_frames, had_errors
    divisor = math.gcd(rate, 16000)

    with text_path.open("w", encoding="utf-8") as file:
        file.write(f"Lecture: {args.name}\n\n")
        file.flush()

        while True:
            job = whisper_queue.get()

            if job is None:
                break

            offset, audio = job

            # Stereo to mono.
            mono = audio.mean(axis=1)

            # Ignore digital silence.
            if np.max(np.abs(mono)) < 0.001:
                completed_frames += len(audio)
                continue

            # Whisper requires 16 kHz audio.
            mono = resample_poly(
                mono,
                16000 // divisor,
                rate // divisor
            ).astype(np.float32)

            try:
                result = mlx_whisper.transcribe(
                    mono,
                    path_or_hf_repo=MODEL,
                    language=args.lang,
                    task="transcribe",
                    condition_on_previous_text=False,
                    verbose=None
                )

                for segment in result["segments"]:
                    start = timestamp(offset + segment["start"])
                    end = timestamp(offset + segment["end"])
                    text = segment["text"].strip()

                    if text:
                        line = f"[{start} - {end}] {text}"

                        print(line, flush=True)
                        file.write(line + "\n")
                        file.flush()

            except Exception as error:
                had_errors = True
                message = (
                    f"[{timestamp(offset)}] "
                    f"Transcription error: {error}"
                )
                print(message, flush=True)
                file.write(message + "\n")
                file.flush()


            completed_frames += len(audio)


def run_worker():
    try:
        transcriber()
    except Exception as error:
        worker_failures.append(error)


def save_chunk():
    global buffer_frames, processed_frames

    if not buffer:
        return

    audio = np.concatenate(buffer, axis=0)

    whisper_queue.put(
        (processed_frames / rate, audio)
    )

    processed_frames += len(audio)
    buffer.clear()
    buffer_frames = 0


def process_audio(data, wav):
    global buffer_frames

    # Save the original audio.
    pcm = (np.clip(data, -1, 1) * 32767).astype("<i2")
    wav.writeframesraw(pcm.tobytes())

    buffer.append(data)
    buffer_frames += len(data)

    if buffer_frames >= rate * args.chunk_seconds:
        save_chunk()




print("=" * 60)
print("MELLON")
print("=" * 60)
print(f"Lecture:  {args.name}")
print(f"Language: {args.lang}")
print(f"Device:   {DEVICE}")
print(f"Model:    {MODEL}")
print(f"Output:   {folder.resolve()}")
print()
print("=" * 60)

with wave.open(str(audio_path), "wb") as wav:
    wav.setnchannels(2)
    wav.setsampwidth(2)
    wav.setframerate(rate)

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    worker = threading.Thread(target=run_worker)
    worker.start()
    try:
        with (nullcontext() if args.keep_output else automatic_output()), sd.InputStream(
            device=DEVICE,
            samplerate=rate,
            channels=2,
            dtype="float32",
            callback=audio_callback
        ):
            print("Recording started. Press Ctrl+C to stop.", flush=True)
            print(f"Live text: blocks of about {args.chunk_seconds}s, plus transcription time.", flush=True)
            monitor = SilenceMonitor(time.monotonic())
            next_report = time.monotonic() + 1
            peak = None
            while not stop_requested and not worker_failures:
                try:
                    data = audio_queue.get(timeout=0.2)
                except queue.Empty:
                    pass
                else:
                    process_audio(data, wav)
                    level = float(np.max(np.abs(data.mean(axis=1))))
                    peak = max(peak or 0, level)
                if time.monotonic() >= next_report:
                    state = ("No audio data" if peak is None else
                             "Silence" if peak < 0.001 else "Audio detected")
                    pending = (processed_frames - completed_frames) / rate
                    print(f"{state} | Pending transcription: {pending:.1f} s",
                          flush=True)
                    if monitor.update(time.monotonic(), peak):
                        print("Warning: No audio for 60 seconds. Check playback and BlackHole.", flush=True)
                    peak = None
                    next_report = time.monotonic() + 1

    except AudioRoutingError as error:
        raise SystemExit(f"Audio routing: {error}") from None
    finally:
        print("Capture stopped. Saving remaining audio…", flush=True)
        while not audio_queue.empty():
            process_audio(audio_queue.get(), wav)

        save_chunk()
        whisper_queue.put(None)

        print("Processing remaining audio...")
        worker.join()

if worker_failures:
    raise SystemExit(f"Transcription incomplete: {worker_failures[0]}")
if had_errors:
    raise SystemExit(f"Transcription incomplete. See {text_path.resolve()}")
print("\nRecording saved.")
print(f"Audio: {audio_path.resolve()}")
print(f"Text:  {text_path.resolve()}")
