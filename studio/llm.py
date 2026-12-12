"""Model access: ollama (default) or scripted (no model: demo + tests).

Answers that the pipeline must parse (ideas, script, metadata) use Ollama's schema-constrained
output: the model can only produce JSON that matches the schema, so no broken YAML. If the answer
still doesn't validate, ask() retries with the error message (max 3 tries).
"""
import copy
import json
import os
import re

from pydantic import BaseModel


def inline_schema(model: type[BaseModel]) -> dict:
    """Pydantic schema with $defs/$ref resolved (simplest form for Ollama's grammar)."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def walk(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(copy.deepcopy(defs[node["$ref"].split("/")[-1]]))
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node
    return walk(schema)


class OllamaText:
    def __init__(self, cfg: dict):
        m = cfg.get("model", {})
        self.name = m.get("name", "qwen3:8b")
        self.host = os.getenv("OLLAMA_HOST", m.get("host", "http://127.0.0.1:11434"))

    def _llm(self, fmt=None):
        from langchain_ollama import ChatOllama
        # same model + num_ctx as Nuru/Taaluma use -> no model reload, no setting changes
        return ChatOllama(model=self.name, base_url=self.host, temperature=0.4, reasoning=False,
                          num_ctx=8192, num_predict=4096, format=fmt)

    @staticmethod
    def _clean(text: str) -> str:
        return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()

    def text(self, role: str, system: str, prompt: str) -> str:
        return self._clean(self._llm().invoke([("system", system), ("human", prompt)]).content)

    def structured(self, role: str, system: str, prompt: str, model: type[BaseModel]) -> dict:
        out = self._llm(inline_schema(model)).invoke([("system", system), ("human", prompt)]).content
        return json.loads(self._clean(out))


def ask(llm, role: str, system: str, prompt: str, model: type[BaseModel], tries: int = 3,
        repair=None) -> BaseModel:
    """Structured answer, repaired (if given) and validated; on failure retry with the error shown."""
    last = None
    for _ in range(tries):
        try:
            data = llm.structured(role, system, prompt, model)
            return model.model_validate(repair(data) if repair else data)
        except Exception as e:                       # bad JSON, cut-off answer, failed validation
            last = e
            prompt += (f"\n\nYour previous answer was rejected: {str(e)[:400]}\n"
                       "Answer again: valid, complete and shorter.")
    raise RuntimeError(f"{role}: no valid answer after {tries} tries: {last}")


def get_llm(cfg: dict):
    if os.getenv("STUDIO_LLM", cfg.get("llm", "ollama")) == "scripted":
        from studio.scripted import ScriptedText
        return ScriptedText()
    return OllamaText(cfg)
