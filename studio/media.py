"""Sound and video: text-to-speech, clips, captions, the final cut, Shorts. All with ffmpeg."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

FPS = 30


def run(cmd: list[str], cwd: str | None = None) -> None:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {r.stderr[-1500:]}")


def duration(path: str) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
                       capture_output=True, text=True, check=True)
    return float(json.loads(r.stdout)["format"]["duration"])


# ------------------------------------------------------------------- voice --
class Voice:
    """kokoro (most natural, default) | piper (good, fast) | espeak (robotic) | silent (tests)."""

    def __init__(self, cfg: dict):
        v = cfg.get("voice", {})
        self.engine = os.getenv("STUDIO_VOICE", v.get("engine", "piper"))
        self.model = v.get("piper_voice", "en_US-lessac-medium")
        self.data_dir = v.get("piper_dir", "/voices")
        self.speed = float(v.get("speed", 1.0))
        self.kokoro_voice = os.getenv("STUDIO_KOKORO_VOICE", v.get("kokoro_voice", "am_michael"))

    def say(self, text: str, out: Path) -> float:
        out.parent.mkdir(parents=True, exist_ok=True)
        if self.engine == "kokoro":
            from studio.voices import kokoro_say
            kokoro_say(text, out, self.kokoro_voice, self.speed, self.data_dir)
        elif self.engine == "piper":
            if not list(Path(self.data_dir).glob(f"{self.model}*.onnx")):
                run(["python", "-m", "piper.download_voices", self.model, "--download-dir", self.data_dir])
            p = subprocess.run(["python", "-m", "piper", "-m", self.model, "--data-dir", self.data_dir,
                                "--length-scale", str(1 / self.speed), "-f", str(out)],
                               input=text, text=True, capture_output=True)
            if p.returncode != 0:
                raise RuntimeError(f"piper failed: {p.stderr[-800:]}")
        elif self.engine == "espeak":
            run(["espeak-ng", "-s", str(int(165 * self.speed)), "-w", str(out), text])
        elif self.engine != "silent":
            raise ValueError(f"unknown voice engine '{self.engine}': use kokoro, piper, espeak or silent")
        else:  # silent: as long as reading the text would take
            secs = max(1.5, len(text.split()) / 2.6)
            run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{secs:.2f}", str(out)])
        return duration(str(out))


# ------------------------------------------------------------------- clips --
def clip(frames: list[tuple[str, float]], audio: str, total: float, out: Path) -> str:
    """Frames (image, seconds) + narration -> one clip of exactly `total` seconds."""
    shown = sum(s for _, s in frames)
    if shown < total:                                   # hold the last frame until the voice ends
        frames = frames[:-1] + [(frames[-1][0], frames[-1][1] + total - shown)]
    lst = out.with_suffix(".txt")
    with open(lst, "w") as f:
        for path, secs in frames:
            f.write(f"file '{Path(path).resolve()}'\nduration {secs:.3f}\n")
        f.write(f"file '{Path(frames[-1][0]).resolve()}'\n")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", audio,
         "-filter_complex", f"[0:v]fps={FPS},format=yuv420p,tpad=stop_mode=clone:stop_duration={total:.3f}[v];"
                            f"[1:a]aresample=48000,volume=-1dB,apad,atrim=0:{total:.3f}[a]",
         "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k", str(out)])
    return str(out)


def concat(clips: list[str], out: Path) -> str:
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{Path(c).resolve()}'\n" for c in clips))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])
    return str(out)


# ---------------------------------------------------------------- captions --
def _ts(t: float) -> str:
    h, rem = divmod(int(t * 1000), 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def srt(segments: list[tuple[float, float, str]], words_per_line: int = 7) -> str:
    """(start, end, narration) per scene -> subtitle lines timed by word share."""
    out, n = [], 0
    for start, end, text in segments:
        words = text.split()
        if not words:
            continue
        chunks, cur = [], []
        for w in words:                         # break at sentence ends, or every N words
            cur.append(w)
            if len(cur) >= words_per_line or w[-1] in ".?!:":
                chunks.append(" ".join(cur))
                cur = []
        if cur:
            chunks.append(" ".join(cur))
        per = (end - start) / len(words)
        t = start
        for c in chunks:
            d = per * len(c.split())
            n += 1
            out.append(f"{n}\n{_ts(t)} --> {_ts(t + d)}\n{c}\n")
            t += d
    return "\n".join(out)


CAPTION_STYLE = ("FontName=DejaVu Sans,FontSize={size},PrimaryColour=&H00FFFFFF,"
                 "BackColour=&H99000000,BorderStyle=3,Outline=6,Shadow=0,MarginV={margin},Alignment=2")


def burn_captions(video: str, captions: str, out: str, size: int = 18, margin: int = 40) -> str:
    """Burn subtitles into the picture (many people watch without sound)."""
    work = Path(out).parent
    shutil.copy(captions, work / "_captions.srt")
    run(["ffmpeg", "-y", "-i", Path(video).name if Path(video).parent == work else video,
         "-vf", f"subtitles=_captions.srt:force_style='{CAPTION_STYLE.format(size=size, margin=margin)}'",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy", Path(out).name], cwd=str(work))
    (work / "_captions.srt").unlink(missing_ok=True)
    return out


def vertical_short(video: str, title: str, captions: str, out: str, bg: str = "0x0F172A") -> str:
    """16:9 clip -> 9:16 Short: picture in the middle, title on top, big captions below."""
    work = Path(out).parent
    (work / "_title.txt").write_text(re.sub(r"[%\\]", "", title))
    shutil.copy(captions, work / "_short.srt")
    fontfile = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    # whole frame, full width (nothing cut off), a bit above centre; title on top, captions below.
    # Subtitle sizes/margins are in libass units: the frame is 288 units high whatever its pixels.
    vf = (f"scale=1080:-2,pad=1080:1920:0:(oh-ih)/2-100:color={bg},"
          f"drawtext=fontfile={fontfile}:textfile=_title.txt:fontcolor=white:fontsize=64:"
          f"x=(w-text_w)/2:y=330,"
          f"subtitles=_short.srt:force_style='{CAPTION_STYLE.format(size=11, margin=75)}'")
    run(["ffmpeg", "-y", "-i", str(Path(video).resolve()), "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "21", "-c:a", "copy", Path(out).name], cwd=str(work))
    for f in ("_title.txt", "_short.srt"):
        (work / f).unlink(missing_ok=True)
    return out
