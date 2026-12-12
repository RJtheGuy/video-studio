"""Where tools plug into LangGraph: a runnable demo that needs no LLM.

A scripted model asks for one tool call, ToolNode runs it, the model answers.
Run: python tools_demo.py
"""
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition


@tool
def add_numbers(a: int, b: int) -> int:
    """Add two whole numbers."""
    return a + b


class ScriptedModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


model = ScriptedModel(messages=iter([
    AIMessage(content="", tool_calls=[{"name": "add_numbers", "args": {"a": 2, "b": 3}, "id": "call_1"}]),
    AIMessage(content="2 + 3 = 5"),
]))


def agent(state: MessagesState):
    return {"messages": [model.invoke(state["messages"])]}


graph = StateGraph(MessagesState)
graph.add_node("agent", agent)
graph.add_node("tools", ToolNode([add_numbers]))
graph.add_edge(START, "agent")
graph.add_conditional_edges("agent", tools_condition)
graph.add_edge("tools", "agent")
app = graph.compile()

for step in app.stream({"messages": [("user", "add 2 and 3")]}, stream_mode="updates"):
    for node, update in step.items():
        m = update["messages"][-1]
        if getattr(m, "tool_calls", None):
            call = m.tool_calls[0]
            print(f"[{node}]  model asks: {call['name']}({call['args']})")
        else:
            print(f"[{node}]  {type(m).__name__}: {m.content}")
print("done: the model never ran the tool itself")
