"""Cheap checks on a script, no model needed. Their findings go to the editor pass and to you."""
import re
from collections import Counter

STOP = set("a an the and or but so to of in on for with is it this that i you we my your be are was was "
           "were at as by from not no do does did can will just then than if its it's".split())


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9']+", text.lower()) if w not in STOP]


def _shown(scene: dict) -> str:
    return " ".join([scene.get("heading", ""), scene.get("text", ""), scene.get("subtitle", ""),
                     scene.get("caption", ""), *scene.get("bullets", [])])


def issues(script: dict, facts: str = "") -> list[str]:
    out, scenes = [], script["scenes"]
    for i, s in enumerate(scenes):
        shown = set(_words(_shown(s)))
        said = set(_words(s["narration"]))
        new = len(said - shown) / max(1, len(said))           # share of words the slide doesn't show
        if (s["kind"] not in ("title", "outro") and len(shown) >= 4
                and len(shown & said) / len(shown) > 0.6 and new < 0.4):
            out.append(f"scene {i}: narration reads the slide out loud - say something the slide doesn't")
        if s["kind"] == "terminal" and s.get("output") and not facts:
            out.append(f"scene {i}: terminal output can't be checked (no real results/story) - verify it")
        elif s["kind"] == "terminal" and s.get("output"):
            lines = [l.strip() for l in s["output"].splitlines() if len(l.strip()) > 8]
            found = sum(1 for l in lines if l in facts)
            if lines and found / len(lines) < 0.5:
                out.append(f"scene {i}: terminal output is not in your real results - it looks invented")
    grams = Counter()
    for s in scenes:
        w = _words(s["narration"])
        grams.update({" ".join(w[j:j + 3]) for j in range(len(w) - 2)})
    rep = [g for g, n in grams.items() if n >= 2]
    if rep:
        out.append("phrases repeated across scenes: " + "; ".join(rep[:6]))
    counts = Counter(w for s in scenes for w in _words(s["narration"]) if len(w) > 4)
    heavy = [f"{w} x{n}" for w, n in counts.most_common(8) if n >= 4]
    if heavy:
        out.append("overused words: " + ", ".join(heavy))
    starts = Counter(" ".join(re.findall(r"[A-Za-z']+", sent)[:2]).lower()
                     for s in scenes for sent in re.split(r"(?<=[.!?])\s+", s["narration"]) if sent.strip())
    same = [f'"{k}..." x{n}' for k, n in starts.most_common(3) if n >= 3 and k]
    if same:
        out.append("sentences start the same way: " + ", ".join(same))
    return out
