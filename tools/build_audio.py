"""Developer tool: turns the listening scripts into MP3 files with the open Kokoro voices.

Not needed to run the application. Usage:
    python tools/build_audio.py <folder with model.onnx and voices-v1.0.bin> [section ids, e.g. 1-1 1-2]
"""
import importlib
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from kokoro_onnx import Kokoro

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backend" / "app" / "content" / "audio"
SR = 24000
sys.path.insert(0, str(ROOT / "backend" / "app" / "content"))


def speak(engine, text, voice, speed):
    parts = []
    for sentence in re.split(r"(?<=[.?!])\s+", text):
        audio, _ = engine.create(sentence, voice=voice, speed=speed, lang="en-gb")
        parts += [audio, np.zeros(int(SR * 0.22), dtype=np.float32)]
    return np.concatenate(parts)


def main():
    folder, wanted = Path(sys.argv[1]), set(sys.argv[2:])
    OUT.mkdir(exist_ok=True)
    engine = Kokoro(str(folder / "model.onnx"), str(folder / "voices-v1.0.bin"))
    for number in (1, 2):
        test = getattr(importlib.import_module(f"listening_{number}"), f"TEST_{number}")
        for index, section in enumerate(test["sections"], 1):
            if wanted and f"{number}-{index}" not in wanted:
                continue
            speed = 0.94 if index < 4 else 0.97
            chunks, previous = [np.zeros(int(SR * 0.8), dtype=np.float32)], None
            for who, value in section["script"]:
                if who == "PAUSE":
                    chunks.append(np.zeros(int(SR * value), dtype=np.float32))
                    continue
                if previous and previous != who:
                    chunks.append(np.zeros(int(SR * 0.25), dtype=np.float32))
                chunks.append(speak(engine, value, section["voices"][who], speed))
                previous = who
            audio = np.concatenate(chunks)
            audio = np.clip(audio / max(abs(audio).max(), 1e-6) * 0.89, -1, 1)
            name = f"{test['key']}-s{index}.mp3"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                            "-codec:a", "libmp3lame", "-b:a", "56k", str(OUT / name)],
                           input=audio.astype("<f4").tobytes(), check=True)
            (OUT / f"{name}.json").write_text(json.dumps({"seconds": round(len(audio) / SR, 1)}))
            print(name, round(len(audio) / SR), "s", flush=True)


if __name__ == "__main__":
    main()
