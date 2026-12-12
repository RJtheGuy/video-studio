"""Scripted 'model': fixed answers so the whole studio runs with no LLM (demo + tests).

It writes one real episode, 'Where tools plug into LangGraph', using sources/demo-langgraph.
"""
IDEAS = """
- title: "Where tools plug into LangGraph (and who really runs them)"
  angle: "The model never runs a tool: two lines decide everything"
  format: tutorial
  source: demo-langgraph
  why: "Tool calling is the first thing people get confused by"
- title: "I built an AI coding team. It passed 0 out of 25."
  angle: "An honest failure story with real numbers"
  format: failure-story
  source: demo-langgraph
  why: "Failure stories with data are rare and get shared"
- title: "Run AI agents for free on your own PC"
  angle: "Ollama + LangGraph, no cloud, no bill"
  format: tutorial
  source: demo-langgraph
  why: "Cost is the top beginner question"
- title: "LangGraph vs Agno: same agent, two frameworks"
  angle: "When the graph matters and when it doesn't"
  format: comparison
  source: demo-langgraph
  why: "Framework comparisons get searched a lot"
- title: "The 4 bugs every LangGraph beginner hits"
  angle: "Real error messages and their one-line fixes"
  format: tutorial
  source: demo-langgraph
  why: "Error messages are what people paste into search"
"""

SCRIPT = '''
title: "Where tools plug into LangGraph (and who really runs them)"
scenes:
- kind: title
  text: "Where tools plug into LangGraph"
  subtitle: "and who really runs them"
  narration: "When you give an AI agent tools, who actually runs them? Not the model. In LangGraph, two lines decide everything, and once you see them, agents stop feeling like magic."
- kind: bullets
  heading: "Two places, two jobs"
  bullets:
  - "bind_tools: what the model MAY ask for"
  - "ToolNode: the step that RUNS the call"
  - "tools_condition: the loop between them"
  narration: "There are two places, with two different jobs. bind tools tells the model which tools exist, so it may ask for them. ToolNode is a separate step that really runs the call. And tools condition decides whether we loop back or stop."
  short: true
- kind: code
  caption: "The three lines"
  language: python
  code: |
    model = llm.bind_tools(tools)
    graph.add_node("tools", ToolNode(tools))
    graph.add_conditional_edges("agent", tools_condition)
  narration: "Here are the three lines. The model gets the tool list. A tools node gets the same list. And a conditional edge connects them."
- kind: diagram
  caption: "The loop"
  dot: 'digraph { agent -> tools [label="tool call"]; tools -> agent [label="result"]; agent -> END [label="no call"]; }'
  narration: "As a picture, it is a loop. The agent asks for a tool, the tools node runs it and sends the result back, and when the agent asks for nothing more, the graph ends."
- kind: terminal
  source: demo-langgraph
  commands:
  - "python tools_demo.py"
  narration: "Let us run it. The model asks for add numbers with two and three. The tools node runs it and returns five. Then the model writes the answer. It never ran the tool itself."
  short: true
- kind: outro
  text: "The model asks. Your code runs."
  narration: "So remember: the model asks, your code runs. That is also why you can check, limit or approve every tool call. The full code is in the description. See you in the next one."
'''

METADATA = """
title: "Where tools plug into LangGraph (and who really runs them)"
description: |
  When an AI agent uses a tool, the model never runs it. In LangGraph two lines decide everything: bind_tools and ToolNode.
  In this video you will see both, the loop between them, and a real run you can try yourself without any LLM.
tags: [langgraph, ai agents, tool calling, python, llm, langchain, tutorial]
thumbnail_text: "Who runs the tool?"
"""


class ScriptedText:
    def text(self, role: str, system: str, prompt: str) -> str:
        return {"scout": IDEAS, "writer": SCRIPT, "editor": SCRIPT, "metadata": METADATA}[role]

    def structured(self, role: str, system: str, prompt: str, model) -> dict:
        import yaml
        data = yaml.safe_load(self.text(role, system, prompt))
        return {"ideas": data} if role == "scout" else data
