import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fastapi.testclient import TestClient
from backend.server import app
from response_timing import report_response_time

client = TestClient(app)


@report_response_time
def test_root_endpoint():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"
    print("Root endpoint verified:", data)


@report_response_time
def test_health_endpoint():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    print("Health endpoint verified:", data)


@report_response_time
def test_model_status_endpoint():
    response = client.get("/api/model/status")
    assert response.status_code == 200
    data = response.json()
    assert data["ollama_reachable"] is True
    print("Model status endpoint verified:", data["installed_models"])


@report_response_time
def test_chat_endpoint():
    payload = {"message": "Hello Jarvis, answer in 3 words."}
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "reply" in data
    assert len(data["reply"]) > 0
    print("Chat endpoint verified:", data)


if __name__ == "__main__":
    print("Running API Server Tests...")
    test_root_endpoint()
    test_health_endpoint()
    test_model_status_endpoint()
    test_chat_endpoint()
    print("ALL API SERVER TESTS PASSED!")
