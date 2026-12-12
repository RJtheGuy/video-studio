"""Everything you SEE: title cards, bullet slides, code, diagrams, a terminal, the thumbnail.

All drawn with Pillow (and Graphviz for diagrams), so no screen recording is ever needed.
Each scene becomes a list of frames: [(png_path, seconds), ...].
"""
import subprocess
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pygments import lex
from pygments.lexers import get_lexer_by_name
from pygments.styles import get_style_by_name

W, H = 1920, 1080
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")


def font(size: int, kind: str = "sans") -> ImageFont.FreeTypeFont:
    name = {"sans": "DejaVuSans.ttf", "bold": "DejaVuSans-Bold.ttf", "mono": "DejaVuSansMono.ttf",
            "mono-bold": "DejaVuSansMono-Bold.ttf"}[kind]
    return ImageFont.truetype(str(FONT_DIR / name), size)


def hex_rgb(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


class Theme:
    def __init__(self, cfg: dict):
        t = cfg.get("theme", {})
        self.bg = hex_rgb(t.get("background", "#0F172A"))
        self.panel = hex_rgb(t.get("panel", "#1E293B"))
        self.fg = hex_rgb(t.get("text", "#F1F5F9"))
        self.muted = hex_rgb(t.get("muted", "#94A3B8"))
        self.accent = hex_rgb(t.get("accent", "#38BDF8"))
        self.channel = cfg.get("channel_name", "My Channel")


def _canvas(theme: Theme) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (W, H), theme.bg)
    d = ImageDraw.Draw(img)
    d.rectangle([0, H - 8, W, H], fill=theme.accent)                         # accent line at the bottom
    d.text((60, H - 60), theme.channel, font=font(28, "bold"), fill=theme.muted)
    return img, d


def _wrap(d, text, f, max_w) -> list[str]:
    words, lines, line = text.split(), [], ""
    for w in words:
        test = (line + " " + w).strip()
        if d.textlength(test, font=f) <= max_w:
            line = test
        else:
            lines.append(line)
            line = w
    return lines + ([line] if line else [])


def _save(img: Image.Image, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return str(path)


# ---------------------------------------------------------------- scenes ---
def title_card(theme, text: str, subtitle: str, out: Path) -> str:
    img, d = _canvas(theme)
    f = font(96, "bold")
    lines = _wrap(d, text, f, W - 300)
    y = H // 2 - len(lines) * 60 - 40
    for ln in lines:
        d.text(((W - d.textlength(ln, font=f)) / 2, y), ln, font=f, fill=theme.fg)
        y += 120
    d.rectangle([W / 2 - 80, y + 10, W / 2 + 80, y + 18], fill=theme.accent)
    if subtitle:
        fs = font(42)
        d.text(((W - d.textlength(subtitle, font=fs)) / 2, y + 50), subtitle, font=fs, fill=theme.muted)
    return _save(img, out)


def bullet_frames(theme, heading: str, bullets: list[str], out_dir: Path) -> list[str]:
    """One image per step: heading, then one more bullet each time."""
    paths = []
    for step in range(len(bullets) + 1):
        img, d = _canvas(theme)
        d.text((140, 120), heading, font=font(72, "bold"), fill=theme.fg)
        d.rectangle([140, 220, 300, 228], fill=theme.accent)
        y, fb = 300, font(50)
        for i, b in enumerate(bullets[:step]):
            d.ellipse([150, y + 18, 172, y + 40], fill=theme.accent)
            for j, ln in enumerate(_wrap(d, b, fb, W - 400)):
                d.text((210, y + j * 64), ln, font=fb, fill=theme.fg)
            y += 64 * max(1, len(_wrap(d, b, fb, W - 400))) + 40
        paths.append(_save(img, out_dir / f"bullets_{step}.png"))
    return paths


def code_card(theme, code: str, language: str, caption: str, out: Path) -> str:
    img, d = _canvas(theme)
    lines = code.rstrip("\n").splitlines() or [""]
    size = 40 if len(lines) <= 14 else max(22, int(40 * 14 / len(lines)))
    fm = font(size, "mono")
    line_h = int(size * 1.35)
    box_h = line_h * len(lines) + 80
    box_w = min(W - 200, int(max(d.textlength(ln, font=fm) for ln in lines)) + 120)
    x0, y0 = (W - box_w) // 2, max(140, (H - box_h) // 2)
    d.rounded_rectangle([x0, y0, x0 + box_w, y0 + box_h], radius=24, fill=theme.panel)
    style = get_style_by_name("monokai")
    try:
        lexer = get_lexer_by_name(language or "text")
    except Exception:
        lexer = get_lexer_by_name("text")
    x, y = x0 + 60, y0 + 40
    for tok, text in lex(code, lexer):
        color = style.style_for_token(tok).get("color")
        fill = hex_rgb(color) if color else theme.fg
        parts = text.split("\n")
        for k, part in enumerate(parts):
            if k:
                x, y = x0 + 60, y + line_h
            if part:
                d.text((x, y), part, font=fm, fill=fill)
                x += d.textlength(part, font=fm)
    if caption:
        d.text((x0, y0 - 70), caption, font=font(40, "bold"), fill=theme.accent)
    return _save(img, out)


def diagram_card(theme, dot: str, caption: str, out: Path) -> str:
    """Graphviz DOT -> PNG, styled to match the theme, centred on a slide."""
    fg, panel, accent = ("#%02x%02x%02x" % c for c in (theme.fg, theme.panel, theme.accent))
    style = (f'bgcolor="transparent"; rankdir=LR; pad=0.4; '
             f'node [shape=box, style="rounded,filled", fillcolor="{panel}", color="{accent}", '
             f'fontcolor="{fg}", fontname="DejaVu Sans", fontsize=22, penwidth=2, margin="0.3,0.2"]; '
             f'edge [color="{fg}", fontcolor="{fg}", fontname="DejaVu Sans", fontsize=18, penwidth=2];')
    src = dot.replace("{", "{ " + style, 1)
    png = out.with_suffix(".dot.png")
    png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["dot", "-Tpng", "-Gdpi=150", "-o", str(png)], input=src.encode(), check=True,
                   capture_output=True)
    img, d = _canvas(theme)
    g = Image.open(png).convert("RGBA")
    scale = min((W - 240) / g.width, (H - 360) / g.height, 2.2)      # grow small graphs, shrink big ones
    g = g.resize((int(g.width * scale), int(g.height * scale)), Image.LANCZOS)
    img.paste(g, ((W - g.width) // 2, (H - g.height) // 2 + 40), g)
    if caption:
        f = font(64, "bold")
        d.text(((W - d.textlength(caption, font=f)) / 2, 110), caption, font=f, fill=theme.fg)
    return _save(img, out)


def terminal_frames(theme, commands: list[str], output: str, out_dir: Path,
                    type_cps: int = 28, line_s: float = 0.18) -> list[tuple[str, float]]:
    """A terminal window: each command typed out, then its output appears line by line."""
    fm, rows = font(32, "mono"), 20
    frames, shown, n = [], [], 0

    def draw(lines):
        nonlocal n
        img, d = _canvas(theme)
        x0, y0, x1, y1 = 120, 90, W - 120, H - 110
        d.rounded_rectangle([x0, y0, x1, y1], radius=20, fill=(12, 12, 16))
        d.rounded_rectangle([x0, y0, x1, y0 + 56], radius=20, fill=theme.panel)
        d.rectangle([x0, y0 + 36, x1, y0 + 56], fill=theme.panel)
        for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
            d.ellipse([x0 + 26 + i * 34, y0 + 18, x0 + 46 + i * 34, y0 + 38], fill=c)
        d.text((x0 + 150, y0 + 12), "terminal", font=font(26), fill=theme.muted)
        y = y0 + 80
        for kind, text in lines[-rows:]:
            for chunk in textwrap.wrap(text, 88) or [""]:
                d.text((x0 + 40, y), chunk, font=fm, fill=theme.accent if kind == "cmd" else theme.fg)
                y += 42
        n += 1
        return _save(img, out_dir / f"term_{n:04d}.png")

    out_lines = output.rstrip("\n").splitlines()
    for cmd in commands:
        typed = "$ "
        for i in range(0, len(cmd), 2):                       # type 2 characters per frame
            typed = "$ " + cmd[: i + 2]
            frames.append((draw(shown + [("cmd", typed)]), 2 / type_cps))
        shown.append(("cmd", "$ " + cmd))
        frames.append((draw(shown), 0.4))
    for ln in out_lines:
        shown.append(("out", ln))
        frames.append((draw(shown), line_s))
    frames.append((draw(shown), 1.0))
    return frames


def thumbnail(theme, text: str, out: Path, picture: str | None = None) -> str:
    """1280x720: big words on the left, a picture from the video on the right."""
    img = Image.new("RGB", (1280, 720), theme.bg)
    d = ImageDraw.Draw(img)
    if picture and Path(picture).exists():
        p = Image.open(picture).convert("RGBA")
        scale = min(600 / p.width, 600 / p.height, 3.0)
        p = p.resize((int(p.width * scale), int(p.height * scale)), Image.LANCZOS)
        img.paste(p, (1280 - p.width - 30, (720 - p.height) // 2), p)
    words = text.upper().split()
    f = font(104, "bold")
    lines = _wrap(d, " ".join(words), f, 600)[:4]
    y = (720 - len(lines) * 118) // 2
    for i, ln in enumerate(lines):
        d.text((50, y), ln, font=f, fill=theme.accent if i == len(lines) - 1 else theme.fg)
        y += 118
    d.rectangle([0, 700, 1280, 720], fill=theme.accent)
    return _save(img, out)
