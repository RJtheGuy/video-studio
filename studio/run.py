"""Make a video.

    python -m studio.run                    ideas -> you pick -> script -> you edit -> video -> you approve
    python -m studio.run --idea 1 --yes     no questions (first idea, auto-approve) - for testing
    python -m studio.run --script output/X/script.yaml   re-render an edited script (no model)
    python -m studio.run --auth             one-time YouTube login (only for upload.mode: api)
In Docker:  docker compose run --rm studio
"""
import argparse
import uuid
from datetime import datetime
from pathlib import Path

import yaml
from langgraph.types import Command

from studio.graph import build_graph
from studio.tracing import format_trace

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None):
    ap = argparse.ArgumentParser(description="Video studio")
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    ap.add_argument("--idea", type=int, help="pick idea N (1-5) without asking")
    ap.add_argument("--yes", action="store_true", help="approve everything")
    ap.add_argument("--out", help="output folder")
    ap.add_argument("--auth", action="store_true", help="log in to YouTube (api upload mode)")
    ap.add_argument("--script", help="render this script.yaml (skips ideas and writing)")
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(open(args.config, encoding="utf-8"))
    if args.auth:
        from studio.upload import authorize
        return authorize(cfg)

    if args.script:
        script = Path(args.script).resolve()
        out = Path(args.out or script.parent)      # render next to the script (overwrites old video)
    else:
        out = Path(args.out or ROOT / "output" / datetime.now().strftime("%Y%m%d-%H%M%S"))
    out.mkdir(parents=True, exist_ok=True)
    app = build_graph(cfg)
    config = {"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": 100,
              "max_concurrency": int(cfg.get("render", {}).get("parallel_scenes", 3))}
    inputs = {"out_dir": str(out), "auto": args.yes,
              "idea_index": (args.idea - 1) if args.idea else None}
    if args.script:
        inputs["script_path"] = str(script)
    while True:
        for update in app.stream(inputs, config, stream_mode="updates"):
            for _, data in update.items():
                for t in (data or {}).get("trace", []) if isinstance(data, dict) else []:
                    print(f"  {t['agent']:<14}{t['ms']:>8} ms  {t.get('note', '')}")
        snap = app.get_state(config)
        if not snap.interrupts:
            break
        q = snap.interrupts[0].value
        opts = q["options"]
        if isinstance(opts, dict):
            print("\n" + "\n".join(f"   {k}. {v}" for k, v in opts.items()))
        answer = input(f"\n  ? {q['question']} {'' if isinstance(opts, dict) else opts}: ").strip()
        inputs = Command(resume=answer)
    final = app.get_state(config).values
    print("\n" + format_trace(final.get("trace", [])))
    print(f"\nOutput: {out}")


if __name__ == "__main__":
    main()
