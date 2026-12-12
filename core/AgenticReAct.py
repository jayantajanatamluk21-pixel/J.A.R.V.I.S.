"""A small allow-listed Planner/Executor for compound J.A.R.V.I.S requests.

Only search, local knowledge-vault writes, and conversational answers are
executed here. It does not interpret arbitrary model output as shell commands.
"""
from __future__ import annotations
import re
from typing import Any

ALLOWED_TOOLS = {"web_search", "save_note", "answer"}


def is_compound_task(query: str) -> bool:
    q = str(query or "").lower()
    connectors = (" and then ", " then ", " after that ", " followed by ", "; then ")
    has_connector = any(c in q for c in connectors)
    has_actions = any(w in q for w in ("search", "find", "look up", "save", "remember", "write", "summarize"))
    return has_connector and has_actions


def _generate_plan(query: str) -> list[dict[str, Any]]:
    parts = [p.strip(" ,.") for p in re.split(r"\s+(?:and then|then|after that|followed by)\s+|;\s*then\s+", query, flags=re.I) if p.strip()]
    if not parts:
        parts = [str(query).strip()]
    plan = []
    for part in parts[:5]:
        low = part.lower()
        if any(w in low for w in ("search", "look up", "find out", "latest", "weather", "news")):
            tool = "web_search"
        elif any(w in low for w in ("save note", "save it", "remember", "store this", "in my vault")):
            tool = "save_note"
        else:
            tool = "answer"
        plan.append({"tool": tool, "input": part})
    return plan


def run_react_pipeline(query: str) -> dict[str, Any]:
    plan = _generate_plan(query)
    results = []
    for step in plan:
        tool = step.get("tool")
        text = str(step.get("input", ""))
        if tool not in ALLOWED_TOOLS:
            results.append("Skipped an unsupported action.")
            continue
        try:
            if tool == "web_search":
                from core.RealtimeSearchEngine import SearchWeb
                result = SearchWeb(text)
            elif tool == "save_note":
                from core.KnowledgeVault import save_note
                clean = re.sub(r"^(?:please\s+)?(?:save|remember)(?:\s+that|\s+note)?\s*", "", text, flags=re.I).strip() or text
                result = save_note("Compound task note", clean)
            else:
                from core.BrainRouter import route_and_answer
                routed = route_and_answer(text, system_prompt="Answer the user's subtask. Do not claim unperformed actions.")
                result = routed.get("answer", "I could not complete that subtask.")
        except Exception as exc:
            result = f"This step failed: {type(exc).__name__}."
        results.append(str(result))
    reply = " ".join(r for r in results if r.strip()) or "I could not build an executable plan, Sir."
    return {"success": bool(results), "reply": reply, "steps": plan, "results": results}
