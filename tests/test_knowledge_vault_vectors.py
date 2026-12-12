import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core import KnowledgeVault
from core import VectorStore


class FakeVectorStore:
    def __init__(self):
        self.documents = {}

    def upsert(self, document_id, text, metadata):
        self.documents[document_id] = (text, metadata)

    def upsert_many(self, documents):
        for document_id, text, metadata in documents:
            self.upsert(document_id, text, metadata)

    def search(self, query, limit=4):
        return [(document_id, 0.1) for document_id in self.documents][:limit]


def test_vault_writes_sqlite_and_indexes_chroma(monkeypatch, tmp_path):
    store = FakeVectorStore()
    monkeypatch.setattr(KnowledgeVault, "DB_PATH", str(tmp_path / "KnowledgeVault.db"))
    monkeypatch.setattr(KnowledgeVault, "_vector_store", store)

    KnowledgeVault.save_note("Travel plan", "The train leaves from platform seven.")

    results = KnowledgeVault.search_vault("departure platform", limit=2)
    assert results == [
        {
            "title": "Travel plan",
            "content": "The train leaves from platform seven.",
            "source": "user_note",
        }
    ]
    assert "Travel plan" in store.documents[1][0]


def test_vault_keeps_fts_search_when_vector_index_fails(monkeypatch, tmp_path):
    class BrokenVectorStore:
        def upsert(self, document_id, text, metadata):
            raise RuntimeError("ChromaDB unavailable")

        def upsert_many(self, documents):
            raise RuntimeError("ChromaDB unavailable")

        def search(self, query, limit=4):
            raise RuntimeError("ChromaDB unavailable")

    monkeypatch.setattr(KnowledgeVault, "DB_PATH", str(tmp_path / "KnowledgeVault.db"))
    monkeypatch.setattr(KnowledgeVault, "_vector_store", BrokenVectorStore())

    KnowledgeVault.save_note("Train platform", "The train leaves from platform seven.")

    results = KnowledgeVault.search_vault("train platform")
    assert results
    assert results[0]["title"] == "Train platform"


def test_ollama_embedding_function_uses_local_endpoint(monkeypatch):
    calls = []

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"embeddings": [[0.25, 0.75]]}

    def fake_post(url, json, timeout):
        calls.append((url, json, timeout))
        return Response()

    monkeypatch.setattr(VectorStore.requests, "post", fake_post)
    embed = VectorStore.OllamaEmbeddingFunction(
        model_name="nomic-embed-text",
        base_url="http://127.0.0.1:11434/",
    )

    assert embed(["private note"]) == [[0.25, 0.75]]
    assert calls == [
        (
            "http://127.0.0.1:11434/api/embed",
            {"model": "nomic-embed-text", "input": ["private note"]},
            120,
        )
    ]
