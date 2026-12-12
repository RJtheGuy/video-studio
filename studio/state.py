"""Shared state of one video production run."""
import operator
from typing import Annotated, TypedDict


class StudioState(TypedDict, total=False):
    out_dir: str
    auto: bool                    # approve everything (tests / --yes)
    idea_index: int | None        # pick this idea without asking

    ideas: list[dict]             # [{title, angle, format, source, why}]
    idea: dict
    script_path: str              # script.yaml: YOU edit this
    script: dict
    facts: str                    # your story + real results + code: what the script may claim
    stopped: bool

    rendered: Annotated[list[dict], operator.add]   # one per scene, in any order (parallel)
    video_path: str
    captions_path: str
    chapters: list[dict]
    shorts: list[str]
    thumbnail_path: str
    metadata: dict
    approved: bool
    publish: dict
    report_path: str

    trace: Annotated[list[dict], operator.add]
