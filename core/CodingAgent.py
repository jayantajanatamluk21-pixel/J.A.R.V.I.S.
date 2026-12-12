"""
core/CodingAgent.py — J.A.R.V.I.S Autonomous Coding Agent
Generates code, runs in sandboxed subprocess, auto-fixes bugs, co-pilot for CLI.
"""
import os
import sys
import re
import json
import tempfile
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.services.model import generate_sync

MAX_FIX_RETRIES = 3
TIMEOUT = 30  # seconds for sandboxed execution


def _llm(messages: list, temperature=0.2) -> str:
    try:
        answer, _, _ = generate_sync(messages, temperature=temperature)
        return answer.strip()
    except Exception as e:
        return f"[CodingAgent LLM Error]: {e}"


def _extract_code_block(text: str, language: str = None) -> str:
    """Extract the first fenced code block from LLM output."""
    patterns = []
    if language:
        patterns.append(rf"```{language}\s*(.*?)```")
    patterns += [r"```python\s*(.*?)```", r"```powershell\s*(.*?)```",
                 r"```bash\s*(.*?)```", r"```\s*(.*?)```"]
    for pat in patterns:
        m = re.search(pat, text, re.DOTALL | re.IGNORECASE)
        if m:
            return m.group(1).strip()
    # No fence found — return raw text
    return text.strip()


def generate_code(task_description: str, language: str = "python") -> dict:
    """
    Generate code for the given task description.
    Returns {"code": str, "explanation": str, "language": str}
    """
    sys_prompt = (
        f"You are JARVIS, an expert {language} programmer. "
        "Write clean, efficient, well-commented code. "
        "Return ONLY a fenced code block followed by a 1-2 sentence explanation. "
        "No extra text before the code block."
    )
    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": f"Task: {task_description}"}
    ]
    raw = _llm(messages)
    code = _extract_code_block(raw, language)
    # Extract explanation (text after last ```)
    after_block = re.sub(r"```[\s\S]*?```", "", raw).strip()
    return {
        "code": code,
        "explanation": after_block or "Code generated successfully.",
        "language": language
    }


def run_in_sandbox(code: str, language: str = "python", timeout: int = TIMEOUT) -> dict:
    """
    Execute code in a temporary sandbox directory.
    Returns {"stdout": str, "stderr": str, "returncode": int, "success": bool}
    """
    with tempfile.TemporaryDirectory(prefix="jarvis_sandbox_") as tmpdir:
        if language == "python":
            script_path = os.path.join(tmpdir, "sandbox_script.py")
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(code)
            cmd = [sys.executable, script_path]
        elif language in ("powershell", "ps1"):
            script_path = os.path.join(tmpdir, "sandbox_script.ps1")
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(code)
            cmd = ["powershell", "-ExecutionPolicy", "Bypass", "-File", script_path]
        elif language in ("batch", "bat", "cmd"):
            script_path = os.path.join(tmpdir, "sandbox_script.bat")
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(code)
            cmd = ["cmd", "/c", script_path]
        else:
            return {"stdout": "", "stderr": f"Unsupported language: {language}", "returncode": -1, "success": False}

        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=timeout, cwd=tmpdir
            )
            return {
                "stdout": result.stdout[:2000],
                "stderr": result.stderr[:2000],
                "returncode": result.returncode,
                "success": result.returncode == 0
            }
        except subprocess.TimeoutExpired:
            return {"stdout": "", "stderr": f"Execution timed out after {timeout}s.", "returncode": -1, "success": False}
        except Exception as e:
            return {"stdout": "", "stderr": str(e), "returncode": -1, "success": False}


def auto_fix_bugs(code: str, error_msg: str, language: str = "python", retries: int = MAX_FIX_RETRIES) -> dict:
    """
    Self-healing: feed error back to LLM for fix suggestions. Up to `retries` attempts.
    Returns {"code": str, "result": dict, "attempts": int, "fixed": bool}
    """
    current_code = code
    for attempt in range(1, retries + 1):
        sys_prompt = (
            f"You are JARVIS, an expert {language} debugger. "
            "Fix the bug in the code below based on the error message. "
            "Return ONLY the corrected fenced code block. No explanations."
        )
        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": f"Code:\n```{language}\n{current_code}\n```\n\nError:\n{error_msg}"}
        ]
        raw = _llm(messages)
        fixed_code = _extract_code_block(raw, language)
        result = run_in_sandbox(fixed_code, language)
        if result["success"]:
            return {"code": fixed_code, "result": result, "attempts": attempt, "fixed": True}
        error_msg = result["stderr"] or result["stdout"]
        current_code = fixed_code

    return {"code": current_code, "result": run_in_sandbox(current_code, language), "attempts": retries, "fixed": False}


def command_line_copilot(query: str) -> str:
    """
    Explains and suggests shell/CLI commands from natural language.
    Does NOT auto-execute — returns a formatted suggestion.
    """
    sys_prompt = (
        "You are JARVIS, a Windows PowerShell and CMD expert. "
        "Given the user's request, explain the best command to use on Windows. "
        "Format: 1) Brief explanation 2) The exact command in a code block. "
        "If multiple steps, number them. Keep it concise."
    )
    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": query}
    ]
    return _llm(messages)


def handle_coding_query(query: str) -> str:
    """
    Main entry point for coding agent queries from Main.py.
    Detects intent (generate, run, fix, explain command) and dispatches.
    """
    q = query.lower()

    # Detect language
    language = "python"
    if any(w in q for w in ["powershell", "ps1", "ps script"]):
        language = "powershell"
    elif any(w in q for w in ["batch", "bat file", "cmd script"]):
        language = "batch"

    # CLI copilot
    if any(w in q for w in ["how do i", "what command", "command to", "cli ", "terminal ", "run command", "shell command"]):
        return command_line_copilot(query)

    # Code generation
    if any(w in q for w in ["write", "create", "generate", "code", "script", "program", "function", "class", "make a"]):
        result = generate_code(query, language)
        code = result["code"]
        explanation = result["explanation"]

        # Auto-run if explicitly asked
        if any(w in q for w in ["run it", "execute it", "and run", "and execute", "run the script", "run this"]):
            exec_result = run_in_sandbox(code, language)
            if exec_result["success"]:
                out = exec_result["stdout"] or "(no output)"
                return (
                    f"Code generated and executed successfully, Sir.\n\n"
                    f"```{language}\n{code}\n```\n\n"
                    f"Output:\n```\n{out}\n```\n\n{explanation}"
                )
            else:
                # Try auto-fix
                fix = auto_fix_bugs(code, exec_result["stderr"], language)
                if fix["fixed"]:
                    out = fix["result"]["stdout"] or "(no output)"
                    return (
                        f"Code had a bug — auto-fixed in {fix['attempts']} attempt(s), Sir.\n\n"
                        f"```{language}\n{fix['code']}\n```\n\nOutput:\n```\n{out}\n```"
                    )
                else:
                    return (
                        f"Generated code, but could not auto-fix after {fix['attempts']} attempts, Sir.\n\n"
                        f"```{language}\n{fix['code']}\n```\n\n"
                        f"Last error: {fix['result']['stderr'][:300]}"
                    )
        else:
            return f"Here is the code, Sir:\n\n```{language}\n{code}\n```\n\n{explanation}"

    # Fallback: treat as CLI copilot
    return command_line_copilot(query)
