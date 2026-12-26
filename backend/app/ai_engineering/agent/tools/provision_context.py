"""Keep internal history guidance out of tool JSON and quoted passage text."""
import json

from langchain_core.messages import HumanMessage
from langgraph.prebuilt import ToolRuntime

from app.ai_engineering.legal_rag.context_builder import build_legal_context
from app.ai_engineering.legal_rag.provisions import history_notes, order_history, question_date


def user_question(runtime: ToolRuntime | None) -> str:
    if runtime is None:
        return ""
    return next((m.text for m in reversed(runtime.state["messages"]) if isinstance(m, HumanMessage)), "")


def tool_context(hits, refs, question: str, top_k: int):
    when = question_date(question)
    ordered = order_history(hits, refs, when)[:top_k]
    content = build_legal_context(ordered)
    shown = {item["citation_id"] for item in json.loads(content)["evidence"]}
    notes = history_notes([hit for hit in ordered if hit.chunk_id in shown], refs, when)
    return content, notes or None
