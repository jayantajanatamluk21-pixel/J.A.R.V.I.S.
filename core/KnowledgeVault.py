"""
KnowledgeVault.py
-----------------
Local Personal Document and Note Retrieval-Augmented Knowledge Engine for J.A.R.V.I.S.
Stores and searches local files, notes, and documentation using SQLite FTS5 Full-Text Search.
"""

import os
import re
import sqlite3
import datetime
import hashlib
import logging
from pathlib import Path
from backend.services.model import generate_sync
from core.VectorStore import ChromaVectorStore, embedding_model_name

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = str(PROJECT_ROOT / "data" / "KnowledgeVault.db")
_vector_store = None
_logger = logging.getLogger(__name__)


def _get_connection():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            content TEXT,
            source TEXT,
            created_at TEXT
        )
    """)
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(
            title,
            content,
            content='documents',
            content_rowid='id'
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS vector_index_state (
            document_id INTEGER PRIMARY KEY,
            content_hash TEXT NOT NULL,
            status TEXT NOT NULL,
            indexed_at TEXT
        )
    """)
    return conn


def _get_vector_store():
    global _vector_store
    if _vector_store is None:
        _vector_store = ChromaVectorStore()
    return _vector_store


def _content_hash(title: str, content: str, source: str) -> str:
    digest = hashlib.sha256()
    for value in (title, content, source):
        digest.update(value.encode("utf-8"))
        digest.update(b"\0")
    digest.update(embedding_model_name().encode("utf-8"))
    return digest.hexdigest()


def _index_document(document_id: int, title: str, content: str, source: str) -> None:
    _index_documents([(document_id, title, content, source)])


def _index_documents(documents: list[tuple[int, str, str, str]]) -> None:
    conn = _get_connection()
    try:
        _get_vector_store().upsert_many([
            (document_id, f"{title}\n\n{content}", {"title": title, "source": source})
            for document_id, title, content, source in documents
        ])
        indexed_at = datetime.datetime.now().isoformat()
        conn.executemany(
            """INSERT INTO vector_index_state
               (document_id, content_hash, status, indexed_at)
               VALUES (?, ?, 'indexed', ?)
               ON CONFLICT(document_id) DO UPDATE SET
                   content_hash=excluded.content_hash,
                   status='indexed',
                   indexed_at=excluded.indexed_at""",
            [
                (document_id, _content_hash(title, content, source), indexed_at)
                for document_id, title, content, source in documents
            ],
        )
        conn.commit()
    except Exception as exc:
        conn.executemany(
            """INSERT INTO vector_index_state (document_id, content_hash, status)
               VALUES (?, ?, 'pending')
               ON CONFLICT(document_id) DO UPDATE SET
                   content_hash=excluded.content_hash,
                   status='pending',
                   indexed_at=NULL""",
            [
                (document_id, _content_hash(title, content, source))
                for document_id, title, content, source in documents
            ],
        )
        conn.commit()
        _logger.warning(
            "Could not index %s knowledge document(s) in ChromaDB; SQLite/FTS remains available: %s",
            len(documents),
            exc,
        )
    finally:
        conn.close()


def _sync_vector_index() -> None:
    """Backfill legacy SQLite documents and retry indexing failures."""
    conn = _get_connection()
    try:
        documents = conn.execute(
            """SELECT d.id, d.title, d.content, d.source, s.content_hash, s.status
               FROM documents d
               LEFT JOIN vector_index_state s ON s.document_id = d.id"""
        ).fetchall()
    finally:
        conn.close()

    pending = []
    for document_id, title, content, source, indexed_hash, status in documents:
        if status == "indexed" and indexed_hash == _content_hash(title, content, source):
            continue
        pending.append((document_id, title, content, source))
    for start in range(0, len(pending), 32):
        _index_documents(pending[start:start + 32])


def _semantic_search(query: str, limit: int) -> list:
    _sync_vector_index()
    try:
        matches = _get_vector_store().search(query, limit)
    except Exception as exc:
        _logger.warning(
            "ChromaDB semantic search failed; using SQLite full-text search instead: %s",
            exc,
        )
        return []

    if not matches:
        return []

    conn = _get_connection()
    try:
        placeholders = ",".join("?" for _ in matches)
        rows = conn.execute(
            f"SELECT id, title, content, source FROM documents WHERE id IN ({placeholders})",
            [document_id for document_id, _ in matches],
        ).fetchall()
        rows_by_id = {
            row[0]: {"title": row[1], "content": row[2], "source": row[3]}
            for row in rows
        }
        return [
            rows_by_id[document_id]
            for document_id, _ in matches
            if document_id in rows_by_id
        ]
    finally:
        conn.close()


def save_note(title: str, content: str, source: str = "user_note") -> str:
    """Stores a note or fact into the vault."""
    conn = _get_connection()
    now = datetime.datetime.now().isoformat()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO documents (title, content, source, created_at) VALUES (?, ?, ?, ?)",
        (title, content, source, now)
    )
    doc_id = cur.lastrowid
    cur.execute(
        "INSERT INTO docs_fts (rowid, title, content) VALUES (?, ?, ?)",
        (doc_id, title, content)
    )
    conn.commit()
    conn.close()
    _index_document(doc_id, title, content, source)
    return f"Sir, I have recorded '{title}' in your personal knowledge vault."


def search_vault(query: str, limit: int = 4) -> list:
    """Combine semantic vector matches with SQLite full-text results."""
    if limit <= 0 or not query.strip():
        return []

    conn = _get_connection()
    cur = conn.cursor()

    stopwords = {'what', 'is', 'the', 'are', 'a', 'an', 'in', 'on', 'of', 'for', 'at', 'to', 'where', 'when', 'who', 'how', 'which', 'tell', 'me', 'about', 'my'}
    clean_words = [w.strip() for w in re.sub(r'[^a-zA-Z0-9\s]', ' ', query).lower().split() if w.strip() and w.strip() not in stopwords]
    if not clean_words:
        clean_words = [w.strip() for w in re.sub(r'[^a-zA-Z0-9\s]', ' ', query).lower().split() if w.strip()]

    fts_rows = []
    try:
        if clean_words:
            fts_query = " OR ".join(clean_words)
            cur.execute(
                """
                SELECT d.title, d.content, d.source
                FROM docs_fts f
                JOIN documents d ON d.id = f.rowid
                WHERE docs_fts MATCH ?
                ORDER BY rank
                LIMIT ?
                """,
                (fts_query, limit),
            )
            fts_rows = [
                {"title": row[0], "content": row[1], "source": row[2]}
                for row in cur.fetchall()
            ]
    except sqlite3.Error:
        if clean_words:
            like_terms = [f"%{word}%" for word in clean_words[:3]]
            query_sql = (
                "SELECT title, content, source FROM documents WHERE "
                + " OR ".join(["content LIKE ?" for _ in like_terms])
                + " LIMIT ?"
            )
            cur.execute(query_sql, (*like_terms, limit))
            fts_rows = [
                {"title": row[0], "content": row[1], "source": row[2]}
                for row in cur.fetchall()
            ]
    finally:
        conn.close()

    semantic_rows = _semantic_search(query, limit)
    results = []
    seen = set()
    for row in semantic_rows + fts_rows:
        identity = (row["title"], row["source"])
        if identity not in seen:
            seen.add(identity)
            results.append(row)
        if len(results) >= limit:
            break
    return results


def index_directory(folder_path: str, max_files: int = 50) -> str:
    """Indexes local text/code/markdown files from a target directory."""
    p = Path(folder_path)
    if not p.exists() or not p.is_dir():
        return f"Directory '{folder_path}' was not found, Sir."

    indexed_count = 0
    extensions = {".txt", ".md", ".py", ".json", ".csv", ".log"}
    conn = _get_connection()
    cur = conn.cursor()

    for file in p.rglob("*"):
        if indexed_count >= max_files:
            break
        if file.is_file() and file.suffix.lower() in extensions:
            try:
                with open(file, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                if content.strip():
                    title = file.name
                    now = datetime.datetime.now().isoformat()
                    cur.execute(
                        "INSERT INTO documents (title, content, source, created_at) VALUES (?, ?, ?, ?)",
                        (title, content[:8000], str(file), now)
                    )
                    doc_id = cur.lastrowid
                    cur.execute(
                        "INSERT INTO docs_fts (rowid, title, content) VALUES (?, ?, ?)",
                        (doc_id, title, content[:8000])
                    )
                    indexed_count += 1
            except Exception:
                continue

    conn.commit()
    conn.close()
    _sync_vector_index()
    return f"Sir, I have indexed {indexed_count} documents from {folder_path} into your knowledge vault."


def ask_vault(question: str) -> str:
    """Retrieves relevant vault snippets and synthesizes an answer."""
    docs = search_vault(question)
    if not docs:
        return f"Sir, I found no relevant notes or documents regarding '{question}' in your vault."

    context_str = "\n\n".join([f"Document: {d['title']}\n{d['content'][:1200]}" for d in docs])
    messages = [
        {
            "role": "system",
            "content": "You are JARVIS. Answer the user's question directly based on their private vault documents."
        },
        {
            "role": "user",
            "content": f"Vault Documents:\n{context_str}\n\nQuestion: {question}\n\nAnswer:"
        }
    ]
    try:
        answer, _, _ = generate_sync(messages, temperature=0.2)
        return answer
    except Exception as e:
        return f"Sir, here are the matching documents from your vault: {', '.join([d['title'] for d in docs])}."


if __name__ == "__main__":
    print(save_note("Project Apollo", "Project Apollo is scheduled for deployment on December 15."))
    print(ask_vault("When is Project Apollo deployment?"))
