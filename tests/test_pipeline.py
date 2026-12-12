"""The whole studio with no model and a silent voice: ideas -> pick -> script -> YOUR EDIT -> video."""
import json
from pathlib import Path

import yaml
from langgraph.types import Command

from studio.graph import build_graph
from studio.media import duration

ROOT = Path(__file__).resolve().parent.parent
CFG = yaml.safe_load((ROOT / "config.yaml").read_text())


def _run_until_interrupt(app, inputs, config):
    for _ in app.stream(inputs, config, stream_mode="updates"):
        pass
    snap = app.get_state(config)
    return snap.interrupts[0].value if snap.interrupts else None


def test_full_run_with_human_steps(tmp_path):
    app = build_graph(CFG)
    config = {"configurable": {"thread_id": "t1"}, "recursion_limit": 100}
    q = _run_until_interrupt(app, {"out_dir": str(tmp_path), "auto": False, "idea_index": None}, config)
    assert q["question"] == "Pick an idea" and len(q["options"]) == 5

    q = _run_until_interrupt(app, Command(resume="1"), config)
    assert "script.yaml" in q["question"]

    # the human edits the script: keep 3 scenes and change a line -> the video must follow the edit
    path = tmp_path / "script.yaml"
    script = yaml.safe_load(path.read_text())
    script["scenes"] = [script["scenes"][0], script["scenes"][4], script["scenes"][-1]]
    script["scenes"][0]["narration"] = "My own opening line."
    path.write_text(yaml.safe_dump(script))

    q = _run_until_interrupt(app, Command(resume="ok"), config)
    assert "Approve" in q["question"]
    state = app.get_state(config).values
    assert len(state["rendered"]) == 3
    assert "My own opening line." in Path(state["captions_path"]).read_text()
    assert abs(duration(state["video_path"]) - sum(r["duration"] for r in state["rendered"])) < 0.5
    assert len(state["shorts"]) == 1 and duration(state["shorts"][0]) <= 60

    assert _run_until_interrupt(app, Command(resume="yes"), config) is None
    final = app.get_state(config).values
    assert final["publish"]["status"] == "ready"
    meta = json.loads((tmp_path / "metadata.json").read_text())
    assert meta["title"] and "synthetic" in meta["description"]
    for f in ["video.mp4", "thumbnail.png", "captions.srt", "UPLOAD_ME.md", "STUDIO_REPORT.md"]:
        assert (tmp_path / f).exists(), f


def test_stop_at_script_review_renders_nothing(tmp_path):
    app = build_graph(CFG)
    config = {"configurable": {"thread_id": "t2"}, "recursion_limit": 100}
    _run_until_interrupt(app, {"out_dir": str(tmp_path), "auto": False, "idea_index": 0}, config)
    assert _run_until_interrupt(app, Command(resume="stop"), config) is None
    final = app.get_state(config).values
    assert final["stopped"] and not final.get("rendered") and not (tmp_path / "video.mp4").exists()


def test_rerender_an_edited_script(tmp_path):
    import shutil
    from studio.scripted import SCRIPT
    (tmp_path / "script.yaml").write_text(SCRIPT)
    app = build_graph(CFG)
    config = {"configurable": {"thread_id": "t3"}, "recursion_limit": 100}
    q = _run_until_interrupt(app, {"out_dir": str(tmp_path), "auto": False, "idea_index": None,
                                   "script_path": str(tmp_path / "script.yaml")}, config)
    assert "script.yaml" in q["question"]                     # went straight to your review
    assert _run_until_interrupt(app, Command(resume="ok"), config)["question"].startswith("Watch")
    assert (tmp_path / "video.mp4").exists() and not app.get_state(config).values.get("ideas")
