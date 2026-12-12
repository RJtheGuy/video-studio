"""Voices.

    python -m studio.voices             download the Kokoro voice files (~120 MB, once)
    python -m studio.voices --samples   write one sample per voice to output/voice_samples/ to choose

Kokoro runs on the CPU (never the GPU), so it doesn't compete with your other models.
"""
import argparse
import threading
import urllib.request
from pathlib import Path

BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = ["kokoro-v1.0.int8.onnx", "voices-v1.0.bin"]
SAMPLE_VOICES = ["am_michael", "am_adam", "am_eric", "am_liam", "bm_george", "bm_lewis", "af_heart", "bf_emma"]
SAMPLE_TEXT = ("When you give an AI agent tools, who actually runs them? Not the model. "
               "In LangGraph, two lines decide everything, and once you see them, agents stop feeling like magic.")

_model, _lock = None, threading.Lock()


def download(data_dir: str = "/voices") -> None:
    d = Path(data_dir); d.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        if not (d / f).exists():
            print(f"downloading {f} ...")
            urllib.request.urlretrieve(BASE + f, d / (f + ".part"))
            (d / (f + ".part")).rename(d / f)


def _get(data_dir: str):
    global _model
    with _lock:
        if _model is None:
            download(data_dir)
            from kokoro_onnx import Kokoro
            _model = Kokoro(str(Path(data_dir) / FILES[0]), str(Path(data_dir) / FILES[1]))
    return _model


def kokoro_say(text: str, out: Path, voice: str, speed: float, data_dir: str) -> None:
    import soundfile as sf
    samples, rate = _get(data_dir).create(text, voice=voice, speed=speed,
                                          lang="en-gb" if voice.startswith("b") else "en-us")
    sf.write(str(out), samples, rate)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="/voices")
    ap.add_argument("--samples", action="store_true")
    args = ap.parse_args()
    download(args.dir)
    if args.samples:
        out = Path(__file__).resolve().parent.parent / "output" / "voice_samples"
        out.mkdir(parents=True, exist_ok=True)
        for v in SAMPLE_VOICES:
            kokoro_say(SAMPLE_TEXT, out / f"{v}.wav", v, 1.0, args.dir)
            print(f"  {out.name}/{v}.wav")
        print("Pick one, then set voice.kokoro_voice in config.yaml.")
