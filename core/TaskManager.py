"""
TaskManager.py
--------------
Implements "Plan first, ask permission for sensitive actions."

Flow for every incoming command:
  1. plan(query)        -> builds a short plan (list of steps) + flags
                            whether any step is "sensitive".
  2. needs_approval()    -> True for: delete, send message/email, make a
                            payment, shut down / restart PC, change system
                            settings, post to social media, run a script/
                            command, force-overwrite a file.
  3. If sensitive: JARVIS states the plan out loud/on screen and waits for
     an explicit "yes/confirm/go ahead" before calling execute().
  4. execute(task) runs the actual action and logs the outcome to
     Backend.Memory.log_task so JARVIS has task memory.
"""

import re
import Backend.Memory as Memory

SENSITIVE_PATTERNS = [
    r"\bdelete\b", r"\bremove\b", r"\buninstall\b", r"\bformat\b",
    r"\bshut ?down\b", r"\brestart\b", r"\breboot\b",
    r"\bsend (?:a )?(?:message|email|whatsapp|text)\b",
    r"\b(?:tell|text|message)\b.*\bwhatsapp\b",
    r"\b(?:talk|chat)\s+(?:to|with)\b.*\bwhatsapp\b",
    r"\bpost (?:to|on)\b", r"\bpublish\b",
    r"\bpay\b", r"\bpayment\b", r"\btransfer money\b",
    r"\brun (?:command|script)\b", r"\bexecute (?:command|script)\b",
    r"\bchange (?:system )?settings\b", r"\boverwrite\b",
    r"\bkill\b.*\bprocess\b", r"\bfactory reset\b",
]
_SENSITIVE_RE = re.compile("|".join(SENSITIVE_PATTERNS), re.I)

CONFIRM_WORDS = {"yes", "confirm", "go ahead", "do it", "proceed", "approve", "ok", "okay", "sure", "affirmative"}
DENY_WORDS = {"no", "cancel", "stop", "deny", "don't", "do not", "negative", "abort"}

# Pending sensitive action waiting for the user's yes/no, keyed by nothing
# (single-user desktop assistant -> one slot is enough).
_pending = {"query": None, "plan": None, "action_fn": None}


def is_sensitive(query: str) -> bool:
    return bool(_SENSITIVE_RE.search(query))


def make_plan(query: str) -> list:
    """Very small, readable plan the assistant can say out loud before acting."""
    steps = [f"Understand request: \"{query}\""]
    if is_sensitive(query):
        steps.append("Flag as a sensitive action requiring Sir's approval")
    steps.append("Execute the required module (file ops / automation / integration / chat brain)")
    steps.append("Log the outcome to task memory")
    return steps


def queue_for_approval(query: str, action_fn, plan: list) -> str:
    """Stores the action and returns the confirmation prompt to show/speak."""
    _pending["query"] = query
    _pending["plan"] = plan
    _pending["action_fn"] = action_fn
    Memory.log_task(query, "awaiting_approval", "")
    return (f"This is a sensitive action: \"{query}\". My plan: "
            f"{'; '.join(plan)}. Shall I proceed, Sir? (yes/no)")


def has_pending_approval() -> bool:
    return _pending["action_fn"] is not None


def resolve_pending(user_reply: str) -> str:
    """Call this when has_pending_approval() is True and the user just replied."""
    reply = user_reply.strip().lower()
    action_fn = _pending["action_fn"]
    query = _pending["query"]

    if any(w in reply for w in CONFIRM_WORDS) and not any(w in reply for w in DENY_WORDS):
        _pending["action_fn"] = None
        try:
            result = action_fn()
            Memory.log_task(query, "executed", str(result))
            return result if isinstance(result, str) else "Done, Sir."
        except Exception as e:
            Memory.log_task(query, "failed", str(e))
            return f"Sir, that action failed: {e}"

    _pending["action_fn"] = None
    Memory.log_task(query, "cancelled", "")
    return "Understood, Sir. I will not proceed with that action."


def run(query: str, action_fn):
    """
    Top-level helper used by Main.py:
      - if the action is sensitive, queue it and return the approval prompt
      - otherwise run it immediately and log the result
    """
    plan = make_plan(query)
    if is_sensitive(query):
        return queue_for_approval(query, action_fn, plan)
    try:
        result = action_fn()
        Memory.log_task(query, "executed", str(result))
        return result if isinstance(result, str) else "Done, Sir."
    except Exception as e:
        Memory.log_task(query, "failed", str(e))
        return f"Sir, that action failed: {e}"