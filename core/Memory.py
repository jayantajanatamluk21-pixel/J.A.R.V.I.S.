"""
Memory.py
---------
Gives JARVIS three kinds of memory, all stored locally in
Data/jarvis_memory.db (SQLite - no server, no cloud, works offline):

1. conversation_history - every user/assistant turn (short-term context)
2. long_term_facts       - durable facts JARVIS is told to remember
                            ("remember that my car's number is ...")
3. task_memory           - every task JARVIS has planned/executed and its
                            outcome, so it can say "last time you asked me
                            to X, I did Y"

This is intentionally lightweight (pure stdlib sqlite3) so it runs fine on
a 4GB RAM machine.
"""

import os
import json
import sqlite3
import datetime
import threading

DB_PATH = os.path.join("Data", "jarvis_memory.db")
CHAT_LOG_PATH = os.path.join("data", "ChatLog.json")
_lock = threading.Lock()


def _connect():
    os.makedirs("Data", exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("""CREATE TABLE IF NOT EXISTS conversation_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        role TEXT, content TEXT, ts TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS long_term_facts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        fact_key TEXT UNIQUE, fact_value TEXT, ts TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS task_memory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task TEXT, status TEXT, result TEXT, ts TEXT)""")
    return conn


_conn = _connect()


def log_turn(role: str, content: str):
    with _lock:
        _conn.execute("INSERT INTO conversation_history (role, content, ts) VALUES (?,?,?)",
                       (role, content, datetime.datetime.now().isoformat()))
        _conn.commit()
        try:
            os.makedirs("data", exist_ok=True)
            entries = []
            if os.path.exists(CHAT_LOG_PATH):
                with open(CHAT_LOG_PATH, "r", encoding="utf-8") as f:
                    entries = json.load(f)
                if not isinstance(entries, list):
                    entries = []
            entries.append({"role": role, "content": content})
            with open(CHAT_LOG_PATH, "w", encoding="utf-8") as f:
                json.dump(entries[-200:], f, indent=2, ensure_ascii=False)
        except Exception:
            pass


def recent_history(limit: int = 20):
    with _lock:
        rows = _conn.execute(
            "SELECT role, content FROM conversation_history ORDER BY id DESC LIMIT ?",
            (limit,)).fetchall()
    return list(reversed(rows))


def remember_fact(key: str, value: str):
    with _lock:
        _conn.execute(
            "INSERT INTO long_term_facts (fact_key, fact_value, ts) VALUES (?,?,?) "
            "ON CONFLICT(fact_key) DO UPDATE SET fact_value=excluded.fact_value, ts=excluded.ts",
            (key.lower().strip(), value, datetime.datetime.now().isoformat()))
        _conn.commit()


def recall_fact(key: str):
    with _lock:
        row = _conn.execute("SELECT fact_value FROM long_term_facts WHERE fact_key=?",
                             (key.lower().strip(),)).fetchone()
    return row[0] if row else None


def all_facts():
    with _lock:
        return _conn.execute("SELECT fact_key, fact_value FROM long_term_facts").fetchall()


def log_task(task: str, status: str, result: str = ""):
    with _lock:
        _conn.execute("INSERT INTO task_memory (task, status, result, ts) VALUES (?,?,?,?)",
                       (task, status, result, datetime.datetime.now().isoformat()))
        _conn.commit()


def recent_tasks(limit: int = 10):
    with _lock:
        return _conn.execute(
            "SELECT task, status, result, ts FROM task_memory ORDER BY id DESC LIMIT ?",
            (limit,)).fetchall()


# ---- Natural-language hooks used by Main.py / Chatbot ---------------------

import re
_REMEMBER_RE = re.compile(r"remember (?:that )?my (.+?) is (.+)", re.I)
_RECALL_RE = re.compile(r"what(?:'s| is) my (.+)", re.I)


def try_handle_memory_command(query: str):
    """Returns a reply string if this query was a memory command, else None."""
    m = _REMEMBER_RE.search(query)
    if m:
        key, value = m.group(1).strip(), m.group(2).strip()
        remember_fact(key, value)
        return f"Noted, Sir. I will remember that your {key} is {value}."

    m = _RECALL_RE.search(query)
    if m:
        key = m.group(1).strip()
        value = recall_fact(key)
        if value:
            return f"Your {key} is {value}, Sir."
    return None
