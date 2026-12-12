"""The studio as a LangGraph graph.

START -> scout -> pick -> write_script -> review_script ==Send x scenes==> render_scene -> assemble
      -> package -> review_video -> publish -> report -> END        (stop at review_script -> report)
"""
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy

from studio.llm import get_llm
from studio.nodes import make_nodes
from studio.state import StudioState
from studio.tracing import traced


def build_graph(cfg: dict, llm=None):
    n = make_nodes(cfg, llm or get_llm(cfg))
    retry = RetryPolicy(max_attempts=2)     # a local model sometimes writes broken YAML: try again
    g = StateGraph(StudioState)
    for name in ["pick", "review_script", "assemble", "review_video", "publish", "report"]:
        g.add_node(name, traced(name, n[name]))
    for name in ["scout", "write_script", "package"]:
        g.add_node(name, traced(name, n[name]), retry_policy=retry)
    g.add_node("render_scene", traced("render_scene", n["render_scene"]), retry_policy=retry)
    # --script: start from a script you already have (skip ideas + writing)
    g.add_conditional_edges(START, lambda s: "review_script" if s.get("script_path") else "scout",
                            ["scout", "review_script"])
    g.add_edge("scout", "pick")
    g.add_edge("pick", "write_script")
    g.add_edge("write_script", "review_script")
    g.add_conditional_edges("review_script", n["fan_out"], ["render_scene", "report"])
    g.add_edge("render_scene", "assemble")
    g.add_edge("assemble", "package")
    g.add_edge("package", "review_video")
    g.add_edge("review_video", "publish")
    g.add_edge("publish", "report")
    g.add_edge("report", END)
    return g.compile(checkpointer=InMemorySaver())
