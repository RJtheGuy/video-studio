"""The production steps. Each is a node in graph.py.

scout          model   5 ideas from your sources (+ YouTube search trends if you set an API key)
pick           you     choose one (interrupt)
write_script   model   a scene-by-scene script, saved as script.yaml
review_script  you     edit script.yaml, then continue (interrupt)
render_scene   code    ONE scene -> voice + pictures + clip; all scenes in parallel (Send)
assemble       code    join the clips, captions, chapters
package        model+code  Shorts, thumbnail, title/description/tags, UPLOAD_ME.md
review_video   you     watch it, approve or not (interrupt)
publish        code    manual package (default) or YouTube API upload (after Google's audit)
report         code    STUDIO_REPORT.md with the trace
"""
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from langgraph.types import Send, interrupt

from studio import media, visuals
from studio.llm import ask
from studio.quality import issues as script_issues
from studio.sandbox import SKIP, run_demo
from studio.script import Metadata, Script, ideas_model, load, repair_metadata, repair_script, save
from studio.tracing import format_trace

ROOT = Path(__file__).resolve().parent.parent


def _code_files(folder: Path, suffixes=(".py", ".md", ".ipynb")):
    """Source files only: no output/, .git, venvs... README first, then short paths first."""
    files = [p for p in folder.rglob("*") if p.is_file() and p.suffix in suffixes
             and not (set(p.relative_to(folder).parts) & SKIP)]
    return sorted(files, key=lambda p: (not p.name.lower().startswith("readme"), len(p.parts), str(p)))


def _latest_results(folder: Path, n: int = 2) -> str:
    """Newest run reports (e.g. output/*/CREW_REPORT.md): real numbers for the script."""
    reports = sorted(folder.glob("output/*/*REPORT*.md"), key=lambda p: p.stat().st_mtime, reverse=True)[:n]
    return "".join(f"\n### {p.relative_to(folder)}\n{p.read_text(errors='ignore')[:1500]}" for p in reports)


def _ask(state, question: dict) -> str:
    return "yes" if state.get("auto") else str(interrupt(question)).strip()


def make_nodes(cfg: dict, llm):
    theme = visuals.Theme(cfg)
    voice = media.Voice(cfg)
    sources_dir = ROOT / cfg.get("sources_dir", "sources")

    # ------------------------------------------------------------- scout --
    def youtube_trends(topic: str) -> list[str]:
        key = os.getenv("YOUTUBE_API_KEY")
        if not key:
            return []
        after = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        q = urllib.parse.urlencode({"part": "snippet", "q": topic, "type": "video", "order": "viewCount",
                                    "publishedAfter": after, "maxResults": 8, "key": key})
        try:
            with urllib.request.urlopen(f"https://www.googleapis.com/youtube/v3/search?{q}", timeout=15) as r:
                return [i["snippet"]["title"] for i in json.load(r).get("items", [])]
        except Exception:
            return []

    def scout(state):
        summaries = []
        for folder in sorted(p for p in sources_dir.iterdir() if p.is_dir()):
            readme = (folder / "STORY.md") if (folder / "STORY.md").exists() else next(iter(folder.glob("README*")), None)
            files = [str(p.relative_to(folder)) for p in _code_files(folder)][:15]
            text = readme.read_text(errors="ignore")[:1200] if readme else ""
            summaries.append(f"## source: {folder.name}\nfiles: {files}\n{text}")
        trends = {t: youtube_trends(t) for t in cfg.get("topics", [])}
        prompt = (f"Channel: {cfg.get('channel_name')} - {cfg.get('channel_about', '')}\n\n"
                  f"My sources (real code I wrote):\n" + "\n\n".join(summaries) +
                  f"\n\nPopular recent video titles per topic: {json.dumps(trends)}\n\n"
                  "Suggest 5 video ideas I can make from MY sources. Mix formats (tutorial, i-tried, "
                  "failure-story, comparison). title: max 70 chars, no clickbait lies. source: exactly one "
                  "of the source folder names above.")
        names = sorted(p.name for p in sources_dir.iterdir() if p.is_dir())
        ideas = [i.model_dump() for i in ask(llm, "scout", "You plan videos for a small, honest tech channel.",
                                               prompt, ideas_model(names)).ideas]
        return {"ideas": ideas, "note": f"{len(ideas)} ideas" + (" (+YouTube trends)" if any(trends.values()) else "")}

    def pick(state):
        if state.get("idea_index") is not None:
            i = int(state["idea_index"])
        else:
            menu = {str(n + 1): f"{i['title']}  [{i.get('format')}]" for n, i in enumerate(state["ideas"])}
            answer = "1" if state.get("auto") else str(interrupt({"question": "Pick an idea", "options": menu}))
            i = int(answer.strip() or "1") - 1
        idea = state["ideas"][i]
        return {"idea": idea, "note": f"picked: {idea['title']} (source: {idea.get('source')})"}

    # ------------------------------------------------------------- script --
    def write_script(state):
        idea = state["idea"]
        folder = sources_dir / idea.get("source", "")
        if not folder.is_dir():
            raise RuntimeError(f"idea source '{idea.get('source')}' is not a folder in sources/ - "
                               "the script would be invented. Put the project in sources/ and run again.")
        material, results, story = "", "", ""
        if folder.is_dir():
            for p in _code_files(folder, (".py", ".md")):
                if p.name.upper() != "STORY.MD":
                    material += f"\n### {p.relative_to(folder)}\n{p.read_text(errors='ignore')[:2500]}"
            results = _latest_results(folder)
            if (folder / "STORY.md").exists():
                story = (folder / "STORY.md").read_text(encoding="utf-8", errors="ignore")[:3000]
        rules = (ROOT / "STYLE.md").read_text(encoding="utf-8")
        prompt = (f"Video idea: {json.dumps(idea)}\n\n"
                  + (f"MY STORY (the truth - follow it, use my opinions and numbers):\n{story}\n\n" if story else "")
                  + (f"REAL RESULTS from my latest runs (copy numbers/output from here, never invent):{results[:2500]}\n\n"
                     if results else "")
                  + f"Source folder '{idea.get('source')}' contents:{material[:5000 if story else 6000]}\n\n"
                  "Write the script (title + scenes) following the style guide.")
        script = ask(llm, "writer", rules, prompt, Script, repair=repair_script)

        # editor pass: a second look, only at the words, with concrete problems listed
        facts = story + results + material
        found = script_issues(script.model_dump(), facts)
        edit_prompt = (f"Script draft (JSON):\n{script.model_dump_json()}\n\n"
                       + (f"MY STORY:\n{story}\n\n" if story else "")
                       + "Problems found:\n- " + "\n- ".join(found or ["none, just polish"]) + "\n\n"
                       "Rewrite it so it sounds like one person talking to a friend. Keep the same scenes "
                       "and visuals unless a scene is invented or empty (then fix or drop it). Narration must add "
                       "what the slide doesn't show. No sentence or phrase twice in the whole video. "
                       "Vary sentence length and openings. Keep real numbers exactly.")
        try:
            edited = ask(llm, "editor", rules, edit_prompt, Script, repair=repair_script)
            if len(script_issues(edited.model_dump(), facts)) <= len(found):
                script = edited
        except RuntimeError:
            pass                                          # keep the draft; you'll see the problems

        script = _finish(script)
        path = Path(state["out_dir"]) / "script.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        save(script, str(path))
        left = script_issues(script.model_dump(), facts)
        return {"script_path": str(path), "script": script.model_dump(), "facts": facts[:20000],
                "note": f"{len(script.scenes)} scenes -> {path.name}" + (f", {len(left)} thing(s) to fix" if left else "")}

    def _finish(script: Script) -> Script:
        """Fix what code can fix: empty title card, missing Short."""
        sc = script.scenes
        if sc and sc[0].kind == "title" and not sc[0].text:
            sc[0].text = script.title
        for s in sc:
            if s.kind == "outro" and not s.text:
                s.text = s.narration.split(".")[0][:60]
        for s in sc:                                   # keep it readable on a phone
            if s.kind == "code" and len(s.code.splitlines()) > 14:
                s.code = "\n".join(s.code.splitlines()[:12]) + "\n# ..."
            if s.kind == "terminal" and s.output:
                lines = [l for l in s.output.splitlines() if l.strip()]
                if len(lines) > 10:                    # results are usually at the end
                    s.output = "\n".join(lines[-10:])
            s.bullets = s.bullets[:4]
        if not any(s.short for s in sc):
            best = next((s for s in sc if s.kind == "terminal"), None) or max(
                (s for s in sc if s.kind not in ("title", "outro")), key=lambda s: len(s.narration), default=None)
            if best:
                best.short = True
        return script

    def review_script(state):
        current = state.get("script") or load(state["script_path"]).model_dump()
        todo = script_issues(current, state.get("facts", ""))
        q = f"Edit {state['script_path']} (add YOUR opinion, a real result), then answer ok to render, or stop"
        if todo:
            q = "Things to fix in the script:\n    - " + "\n    - ".join(todo) + "\n  " + q
        answer = _ask(state, {"question": q, "options": ["ok", "stop"]})
        if answer.lower().startswith("stop"):
            return {"stopped": True, "note": "stopped by you"}
        script = load(state["script_path"])           # your edits win
        return {"script": script.model_dump(), "stopped": False, "note": f"approved, {len(script.scenes)} scenes"}

    def fan_out(state):
        if state.get("stopped"):
            return "report"
        return [Send("render_scene", {"index": i, "scene": sc, "out_dir": state["out_dir"]})
                for i, sc in enumerate(state["script"]["scenes"])]

    # ------------------------------------------------------------- render --
    def render_scene(job):
        i, sc, out = job["index"], job["scene"], Path(job["out_dir"]) / "scenes" / f"{job['index']:02d}"
        audio = out / "voice.wav"
        secs = voice.say(sc["narration"], audio)
        frames, picture, output = [], None, sc.get("output", "")
        kind = sc["kind"]
        if kind in ("title", "outro"):
            frames = [(visuals.title_card(theme, sc.get("text") or "", sc.get("subtitle", ""), out / "card.png"), 1.0)]
        elif kind == "bullets":
            imgs = visuals.bullet_frames(theme, sc.get("heading", ""), sc.get("bullets", []), out)
            step = max(0.6, (secs - 0.6) / max(1, len(imgs) - 1))
            frames = [(imgs[0], 0.6)] + [(p, step) for p in imgs[1:]]
        elif kind == "code":
            picture = visuals.code_card(theme, sc.get("code", ""), sc.get("language", "python"), sc.get("caption", ""), out / "code.png")
            frames = [(picture, 1.0)]
        elif kind == "diagram":
            card = visuals.diagram_card(theme, sc.get("dot", "digraph {}"), sc.get("caption", ""), out / "diagram.png")
            picture, frames = str(out / "diagram.dot.png"), [(card, 1.0)]
        elif kind == "terminal":
            if not output:
                output = run_demo(cfg, sources_dir / sc.get("source", ""), sc.get("commands", []))
            frames = visuals.terminal_frames(theme, sc.get("commands", []), output, out)
        total = max(secs, sum(s for _, s in frames)) + 0.6
        path = media.clip(frames, str(audio), total, out / "clip.mp4")
        return {"rendered": [{"index": i, "clip": path, "duration": total, "narration": sc["narration"],
                              "kind": kind, "short": sc.get("short", False), "picture": picture,
                              "label": sc.get("heading") or sc.get("caption") or sc.get("text") or kind.title(),
                              "output": output}],
                "note": f"scene {i} {kind}: {total:.1f}s"}

    # ----------------------------------------------------------- assemble --
    def assemble(state):
        scenes = sorted(state["rendered"], key=lambda r: r["index"])
        out = Path(state["out_dir"])
        raw = media.concat([s["clip"] for s in scenes], out / "raw.mp4")
        t, segments, chapters = 0.0, [], []
        for s in scenes:
            segments.append((t, t + s["duration"], s["narration"]))
            if not chapters or t - chapters[-1]["t"] >= 10:
                chapters.append({"t": t, "label": "Intro" if s["index"] == 0 else s["label"]})
            t += s["duration"]
        captions = out / "captions.srt"
        captions.write_text(media.srt(segments), encoding="utf-8")
        video = str(out / "video.mp4")
        if cfg.get("captions", {}).get("burn", True):
            media.burn_captions(raw, str(captions), video)
            for f in (raw, out / "raw.txt"):
                Path(f).unlink(missing_ok=True)
        else:
            Path(raw).rename(video)
        return {"video_path": video, "captions_path": str(captions), "chapters": chapters,
                "note": f"video {t:.0f}s, {len(scenes)} scenes"}

    # ------------------------------------------------------------ package --
    def package(state):
        out, scenes = Path(state["out_dir"]), sorted(state["rendered"], key=lambda r: r["index"])
        meta = ask(llm, "metadata", "You write honest YouTube titles and descriptions.",
                   f"Script: {json.dumps(state['script'])[:6000]}\nWrite: title (max 70 chars), description "
                   "(2 short paragraphs), tags (max 12), thumbnail_text (max 4 words).", Metadata,
                   repair=repair_metadata).model_dump()
        # chapters: YouTube shows them only if they start at 0:00, there are 3+, each at least 10 s
        ch = state["chapters"]
        ok = len(ch) >= 3 and all(b["t"] - a["t"] >= 10 for a, b in zip(ch, ch[1:]))
        chapter_text = "\n".join(f"{int(c['t'] // 60)}:{int(c['t'] % 60):02d} {c['label']}" for c in ch) if ok else ""
        footer = cfg.get("description_footer", "")
        meta["description"] = "\n\n".join(x for x in [meta["description"].strip(), chapter_text, footer] if x)

        shorts, group = [], []
        for s in scenes + [None]:                 # consecutive short scenes, max ~58 s each
            if s and s["short"] and sum(g["duration"] for g in group) + s["duration"] <= 58:
                group.append(s)
                continue
            if group:
                n = len(shorts) + 1
                raw = media.concat([g["clip"] for g in group], out / f"short_{n}_raw.mp4")
                t, segs = 0.0, []
                for g in group:
                    segs.append((t, t + g["duration"], g["narration"])); t += g["duration"]
                (out / f"short_{n}.srt").write_text(media.srt(segs, 4), encoding="utf-8")
                shorts.append(media.vertical_short(raw, meta.get("thumbnail_text", meta["title"]),
                                                   str(out / f"short_{n}.srt"), str(out / f"short_{n}.mp4")))
                for f in (raw, out / f"short_{n}_raw.txt"):
                    Path(f).unlink(missing_ok=True)
                group = []
            if s and s["short"]:
                group = [s]
        pictures = [s["picture"] for s in scenes if s.get("picture")]       # a diagram reads best small
        picture = next((p for p in pictures if p.endswith(".dot.png")), pictures[0] if pictures else None)
        thumb = visuals.thumbnail(theme, meta.get("thumbnail_text", meta["title"]), out / "thumbnail.png", picture)
        (out / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        (out / "UPLOAD_ME.md").write_text(
            f"# Upload in YouTube Studio (about 2 minutes)\n\n1. studio.youtube.com -> Create -> Upload videos -> `video.mp4`\n"
            f"2. Title:\n\n```\n{meta['title']}\n```\n3. Description:\n\n```\n{meta['description']}\n```\n"
            f"4. Thumbnail: `thumbnail.png`  ·  Tags: {', '.join(meta.get('tags', []))}\n"
            f"5. Audience: **No, it's not made for kids**  ·  Subtitles: upload `captions.srt` (English)\n"
            f"6. Visibility: Private or Schedule. Shorts: upload each `short_N.mp4` the same way.\n", encoding="utf-8")
        return {"metadata": meta, "shorts": shorts, "thumbnail_path": thumb,
                "note": f"{len(shorts)} short(s), thumbnail, metadata"}

    def review_video(state):
        answer = _ask(state, {"question": f"Watch {state['video_path']} (and the Shorts). Approve?",
                              "options": ["yes", "no"]})
        return {"approved": answer.lower().startswith("y"), "note": "approved" if answer.lower().startswith("y") else "not approved"}

    def publish(state):
        if not state.get("approved"):
            return {"publish": {"status": "not approved"}, "note": "nothing published"}
        mode = cfg.get("upload", {}).get("mode", "manual")
        if mode == "manual":
            return {"publish": {"status": "ready", "how": "UPLOAD_ME.md"}, "note": "ready: follow UPLOAD_ME.md"}
        from studio.upload import upload_all
        result = upload_all(cfg, state)
        return {"publish": result, "note": f"uploaded: {result.get('video_id')}"}

    def report(state):
        out = Path(state["out_dir"])
        lines = [f"# Studio report\n", f"**Idea:** {state.get('idea', {}).get('title')}  ",
                 f"**Video:** {state.get('video_path', '-')}  ", f"**Shorts:** {state.get('shorts') or '-'}  ",
                 f"**Publish:** {state.get('publish', {})}\n", "## Trace\n", "```", format_trace(state.get("trace", [])), "```"]
        (out / "STUDIO_REPORT.md").write_text("\n".join(lines), encoding="utf-8")
        return {"report_path": str(out / "STUDIO_REPORT.md"), "note": "report written"}

    return dict(scout=scout, pick=pick, write_script=write_script, review_script=review_script,
                fan_out=fan_out, render_scene=render_scene, assemble=assemble, package=package,
                review_video=review_video, publish=publish, report=report)
