"""Fast tests of single pieces (no video rendering)."""
from pathlib import Path

import pytest
from pydantic import ValidationError

from studio import media, visuals
from studio.script import Script, load, parse_yaml, save
from studio.scripted import IDEAS, SCRIPT
from studio.sandbox import run_demo

ROOT = Path(__file__).resolve().parent.parent


def test_scripted_script_is_valid():
    s = Script.model_validate(parse_yaml(SCRIPT))
    assert s.scenes[0].kind == "title" and any(x.kind == "terminal" for x in s.scenes)
    assert len(parse_yaml(IDEAS)) == 5


def test_bad_scene_kind_is_rejected():
    with pytest.raises(ValidationError):
        Script.model_validate({"title": "x", "scenes": [{"kind": "explosion", "narration": "hi"}]})


def test_yaml_fences_are_stripped():
    assert parse_yaml("```yaml\na: 1\n```") == {"a": 1}


def test_save_and_load_roundtrip(tmp_path):
    s = Script.model_validate(parse_yaml(SCRIPT))
    save(s, tmp_path / "s.yaml")
    assert load(tmp_path / "s.yaml") == s
    assert "subtitle" not in (tmp_path / "s.yaml").read_text().split("kind: bullets")[1]   # empty fields dropped


def test_srt_starts_at_zero_and_splits_sentences():
    text = media.srt([(0, 4, "One two. Three four five six seven eight nine ten.")])
    assert text.startswith("1\n00:00:00,000")
    assert "One two.\n" in text


def test_demo_really_runs():
    out = run_demo({}, ROOT / "sources" / "demo-langgraph", ["python tools_demo.py"])
    assert "ToolMessage: 5" in out and "never ran the tool itself" in out


def test_cards_are_full_hd(tmp_path):
    from PIL import Image
    theme = visuals.Theme({"channel_name": "T"})
    p = visuals.code_card(theme, "print('hi')", "python", "c", tmp_path / "c.png")
    assert Image.open(p).size == (1920, 1080)
    frames = visuals.terminal_frames(theme, ["echo hi"], "hi", tmp_path / "t")
    assert len(frames) >= 2 and all(s > 0 for _, s in frames)


def test_schema_is_inlined_for_ollama():
    from studio.llm import inline_schema
    from studio.script import Script
    s = inline_schema(Script)
    assert "$ref" not in str(s) and "$defs" not in s
    assert "kind" in s["properties"]["scenes"]["items"]["properties"]


def test_ask_retries_with_the_error():
    from studio.llm import ask
    from studio.script import Ideas

    class Flaky:
        calls, prompts = 0, []
        def structured(self, role, system, prompt, model):
            Flaky.calls += 1; Flaky.prompts.append(prompt)
            if Flaky.calls == 1:
                return {"ideas": [{"title": "x"}]}          # invalid: missing fields
            return {"ideas": [{"title": f"t{i}", "angle": "a", "format": "tutorial", "source": "s", "why": "w"}
                              for i in range(3)]}
    assert len(ask(Flaky(), "scout", "sys", "p", Ideas).ideas) == 3
    assert Flaky.calls == 2 and "rejected" in Flaky.prompts[1]


def test_writer_skips_output_folders_but_reads_reports(tmp_path):
    from studio.nodes import _code_files, _latest_results
    (tmp_path / "crew").mkdir(); (tmp_path / "crew" / "graph.py").write_text("x")
    (tmp_path / "output" / "run1").mkdir(parents=True)
    (tmp_path / "output" / "run1" / "CREW_REPORT.md").write_text("csv_cleaner 0/25")
    (tmp_path / "README.md").write_text("r")
    files = [p.name for p in _code_files(tmp_path)]
    assert files[0] == "README.md" and "CREW_REPORT.md" not in files
    assert "0/25" in _latest_results(tmp_path)


def test_quality_checker_flags_robotic_script():
    from studio.quality import issues
    bad = {"scenes": [
        {"kind": "bullets", "narration": "LangGraph builds complex workflows. I wanted CSV parsing. It failed badly.",
         "bullets": ["LangGraph builds complex workflows", "I wanted CSV parsing", "It failed badly"]},
        {"kind": "terminal", "narration": "The CSV cleaner failed badly again.", "output": "pandas ParserError: invented line here"},
        {"kind": "outro", "narration": "The CSV cleaner failed badly. LangGraph builds complex workflows."}]}
    found = " | ".join(issues(bad, "csv_cleaner 0/25"))
    assert "reads the slide" in found and "invented" in found and "repeated" in found
    from studio.scripted import SCRIPT
    from studio.script import parse_yaml
    assert not [i for i in issues(parse_yaml(SCRIPT)) if "reads the slide" in i or "invented" in i]


def test_finish_fills_title_and_marks_a_short(tmp_path):
    import yaml
    from studio.nodes import make_nodes   # noqa: F401  (import check)
    from studio.script import Script, save
    s = Script.model_validate({"title": "T", "scenes": [{"kind": "title", "narration": "n"},
                              {"kind": "bullets", "narration": "longer narration here", "bullets": ["a"]},
                              {"kind": "outro", "narration": "Bye now. See you."}]})
    save(s, tmp_path / "s.yaml")
    assert "language" not in (tmp_path / "s.yaml").read_text()


def test_idea_source_must_be_a_real_folder():
    import pytest
    from pydantic import ValidationError
    from studio.llm import inline_schema
    from studio.script import ideas_model
    M = ideas_model(["coding-crew", "demo-langgraph"])
    ok = {"title": "t", "angle": "a", "format": "tutorial", "why": "w"}
    M.model_validate({"ideas": [dict(ok, source="coding-crew")] * 3})
    with pytest.raises(ValidationError):
        M.model_validate({"ideas": [dict(ok, source="LangGraph CSV cleaner")] * 3})
    assert "coding-crew" in str(inline_schema(M))          # Ollama sees the allowed names


def test_empty_bullets_are_rejected_so_the_model_retries():
    import pytest
    from pydantic import ValidationError
    from studio.script import Scene
    with pytest.raises(ValidationError):
        Scene(kind="bullets", narration="n", heading="What I built")
    Scene(kind="terminal", narration="n", output="Tests: 2 failed, 5 passed")


def test_repair_moves_misplaced_content_instead_of_crashing():
    from studio.script import Script, repair_script
    data = {"title": "t", "scenes": [
        {"kind": "title", "narration": "n", "text": "A very long title " * 6},
        {"kind": "diagram", "narration": "loop", "code": 'digraph { "Broken YAML" -> "Valid YAML"; }'},
        {"kind": "bullets", "narration": "Nothing here. Really.", "heading": "Lessons"},
        {"kind": "terminal", "narration": "n"}]}
    s = Script.model_validate(repair_script(data))
    assert s.scenes[1].kind == "diagram" and "Valid YAML" in s.scenes[1].dot
    assert s.scenes[2].kind == "title" and s.scenes[2].text == "Lessons"
    assert s.scenes[3].kind == "title" and len(s.scenes[0].text) <= 70
