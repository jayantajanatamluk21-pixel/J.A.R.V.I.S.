"""Local ChromaDB index used for semantic search over the knowledge vault."""

import os
import re
from pathlib import Path
from typing import Any

import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHROMA_PATH = PROJECT_ROOT / "data" / "chroma_db"


def embedding_model_name() -> str:
    return os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text").strip() or "nomic-embed-text"


def _collection_name(model_name: str) -> str:
    safe_model_name = re.sub(r"[^a-zA-Z0-9._-]", "_", model_name).strip("._-").lower()
    return f"jarvis_{safe_model_name or 'default'}"[:63]


class OllamaEmbeddingFunction:
    """Generate embeddings through Ollama so text remains on the local machine."""

    def __init__(self, model_name: str | None = None, base_url: str | None = None) -> None:
        self.model_name = model_name or embedding_model_name()
        self.base_url = (base_url or os.getenv(
            "OLLAMA_BASE_URL", "http://127.0.0.1:11434"
        )).rstrip("/")

    def __call__(self, input: list[str]) -> list[list[float]]:
        response = requests.post(
            f"{self.base_url}/api/embed",
            json={"model": self.model_name, "input": input},
            timeout=120,
        )
        response.raise_for_status()
        embeddings = response.json().get("embeddings")
        if not isinstance(embeddings, list) or len(embeddings) != len(input):
            raise RuntimeError("Ollama returned an invalid embedding response")
        return [[float(value) for value in embedding] for embedding in embeddings]

    def embed_query(self, input: list[str] | str) -> list[list[float]]:
        """ChromaDB >= 1.x query interface."""
        texts = [input] if isinstance(input, str) else list(input)
        return self.__call__(texts)

    def embed_documents(self, input: list[str]) -> list[list[float]]:
        """ChromaDB document embedding interface."""
        return self.__call__(list(input))

    def name(self) -> str:
        return "jarvis_ollama"

    def get_config(self) -> dict:
        return {"model_name": self.model_name, "base_url": self.base_url}

    @staticmethod
    def build_from_config(config: dict) -> "OllamaEmbeddingFunction":
        return OllamaEmbeddingFunction(**config)


class ChromaVectorStore:
    """Persistent local vector index; SQLite remains the source of truth."""

    def __init__(self) -> None:
        self._collection: Any = None

    def _get_collection(self):
        if self._collection is None:
            import chromadb
            from chromadb.config import Settings

            CHROMA_PATH.mkdir(parents=True, exist_ok=True)
            model_name = embedding_model_name()
            client = chromadb.PersistentClient(
                path=str(CHROMA_PATH),
                settings=Settings(anonymized_telemetry=False),
            )
            self._collection = client.get_or_create_collection(
                name=_collection_name(model_name),
                metadata={"hnsw:space": "cosine"},
                embedding_function=OllamaEmbeddingFunction(model_name=model_name),
            )
        return self._collection

    def upsert(self, document_id: int, text: str, metadata: dict) -> None:
        if not text.strip():
            return
        self.upsert_many([(document_id, text, metadata)])

    def upsert_many(self, documents: list[tuple[int, str, dict]]) -> None:
        documents = [document for document in documents if document[1].strip()]
        if not documents:
            return
        self._get_collection().upsert(
            ids=[str(document_id) for document_id, _, _ in documents],
            documents=[text for _, text, _ in documents],
            metadatas=[metadata for _, _, metadata in documents],
        )

    def search(self, query: str, limit: int = 4) -> list[tuple[int, float]]:
        if not query.strip() or limit <= 0:
            return []

        results = self._get_collection().query(
            query_texts=[query],
            n_results=limit,
            include=["distances"],
        )
        ids = results.get("ids", [[]])[0]
        distances = results.get("distances", [[]])[0]
        return [
            (int(document_id), float(distance))
            for document_id, distance in zip(ids, distances)
        ]
