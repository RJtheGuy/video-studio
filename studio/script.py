"""The script format: a list of scenes, saved as script.yaml so you can edit it by hand.

Scene kinds:
  title    text, subtitle            big title card
  bullets  heading, bullets          points appear one by one while the voice talks
  code     code, language, caption   highlighted code
  diagram  dot, caption              a Graphviz diagram (digraph { a -> b })
  terminal commands, source          the commands are RUN in a sandbox and filmed
  outro    text                      closing card
Every scene has `narration` (what the voice says). `short: true` puts it in a Short.
"""
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator


class Scene(BaseModel):
    kind: Literal["title", "bullets", "code", "diagram", "terminal", "outro"]
    narration: str
    text: str = Field("", max_length=70)          # title/outro card: short, the voice says the rest
    subtitle: str = ""
    heading: str = ""
    bullets: list[str] = Field(default_factory=list)
    code: str = ""
    language: str = "python"
    caption: str = ""
    dot: str = ""
    commands: list[str] = Field(default_factory=list)
    source: str = ""              # folder in sources/ that the commands run in
    output: str = ""              # filled in by the studio after running (or by you)
    short: bool = False

    @model_validator(mode="after")
    def _has_its_content(self):
        need = {"bullets": self.bullets, "code": self.code, "diagram": self.dot,
                "terminal": self.commands or self.output}
        if self.kind in need and not need[self.kind]:
            field = {"bullets": "bullets", "code": "code", "diagram": "dot", "terminal": "commands or output"}[self.kind]
            raise ValueError(f"a {self.kind} scene must have {field}")
        return self


class Script(BaseModel):
    title: str
    scenes: list[Scene] = Field(min_length=3, max_length=12)


class Idea(BaseModel):
    title: str
    angle: str
    format: Literal["tutorial", "i-tried", "failure-story", "comparison"]
    source: str
    why: str


class Ideas(BaseModel):
    ideas: list[Idea] = Field(min_length=3, max_length=6)


def repair_script(data: dict) -> dict:
    """Fix what a small model typically gets wrong, before validating: content in the wrong field,
    empty visual scenes (-> a simple text card that keeps the narration), too-long card text."""
    if not isinstance(data, dict):
        return data
    for s in data.get("scenes") or []:
        if not isinstance(s, dict):
            continue
        kind = s.get("kind")
        looks_dot = lambda v: isinstance(v, str) and ("digraph" in v or "->" in v)
        if kind == "diagram" and not s.get("dot"):
            for k in ("code", "output", "text", "caption"):
                if looks_dot(s.get(k)):
                    s["dot"] = s.pop(k)
                    break
        if kind == "code" and not s.get("code") and s.get("output"):
            s["code"] = s.pop("output")
        if kind == "terminal" and not (s.get("commands") or s.get("output")) and s.get("code"):
            s["output"] = s.pop("code")
        if kind == "bullets" and not s.get("bullets"):
            lines = [l.strip("-* ").strip() for l in str(s.get("text") or s.get("code") or "").splitlines()]
            s["bullets"] = [l for l in lines if l][:4]
        need = {"bullets": "bullets", "code": "code", "diagram": "dot"}
        if (kind in need and not s.get(need[kind])) or (kind == "terminal" and not (s.get("commands") or s.get("output"))):
            first = str(s.get("narration", "")).split(".")[0]
            s["kind"] = "title"                          # keep the narration on a plain text card
            s["text"] = s.get("heading") or s.get("caption") or first
        if isinstance(s.get("text"), str) and len(s["text"]) > 70:
            s["text"] = s["text"][:67].rsplit(" ", 1)[0] + "..."
    return data


def repair_metadata(data: dict) -> dict:
    if isinstance(data, dict):
        for k, n in (("title", 100), ("thumbnail_text", 40)):
            if isinstance(data.get(k), str) and len(data[k]) > n:
                data[k] = data[k][:n].rsplit(" ", 1)[0]
        if isinstance(data.get("tags"), list):
            data["tags"] = data["tags"][:15]
    return data


def ideas_model(sources: list[str]):
    """Ideas whose `source` can ONLY be one of the real folder names (enforced while the model writes)."""
    from pydantic import create_model
    src = Literal[tuple(sources)] if sources else str
    idea = create_model("Idea", __base__=Idea, source=(src, ...))
    return create_model("Ideas", ideas=(list[idea], Field(min_length=3, max_length=6)))


class Metadata(BaseModel):
    title: str = Field(max_length=100)
    description: str
    tags: list[str] = Field(max_length=15)
    thumbnail_text: str = Field(max_length=40)


def load(path: str) -> Script:
    with open(path, encoding="utf-8") as f:
        return Script.model_validate(yaml.safe_load(f))


def save(script: Script, path: str) -> None:
    data = script.model_dump()
    for s in data["scenes"]:                      # keep the file short: drop empty fields
        for k in [k for k, v in s.items() if v in ("", [], False) and k not in ("kind", "narration")]:
            s.pop(k)
        if s["kind"] != "code":
            s.pop("language", None)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True, width=100)


def parse_yaml(text: str) -> dict:
    """Models often wrap YAML in ``` fences: strip them."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    return yaml.safe_load(text)
