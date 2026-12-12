import sys
import types
from pathlib import Path

ROOT = str(Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import core.RealtimeSearchEngine as realtime


def test_search_web_returns_titles_snippets_and_sources(monkeypatch):
    class FakeDDGS:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def text(self, query, max_results):
            assert query == "latest weather"
            assert max_results == 3
            return [{
                "title": "Weather report",
                "body": "Forecast details",
                "href": "https://example.com/weather",
            }]

    monkeypatch.setitem(sys.modules, "ddgs", types.SimpleNamespace(DDGS=FakeDDGS))

    results = realtime.SearchWeb("search latest weather", max_results=3)

    assert "Weather report" in results
    assert "Forecast details" in results
    assert "https://example.com/weather" in results


def test_realtime_search_does_not_invent_when_providers_return_nothing(monkeypatch):
    monkeypatch.setattr(realtime, "get_live_financial_quote", lambda query: "")
    monkeypatch.setattr(realtime, "_search_web_results", lambda query: [])
    monkeypatch.setattr(
        realtime,
        "generate_sync",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("LLM should not run")),
    )

    answer = realtime.RealtimeSearchEngine("current event")

    assert "couldn't retrieve live results" in answer


def test_realtime_answer_uses_results_and_lists_source(monkeypatch):
    captured = {}
    results = [{
        "title": "Trusted report",
        "body": "The event happened today.",
        "url": "https://example.com/report",
        "provider": "test",
    }]
    monkeypatch.setattr(realtime, "get_live_financial_quote", lambda query: "")
    monkeypatch.setattr(realtime, "_search_web_results", lambda query: results)

    def fake_generate(messages, temperature):
        captured["messages"] = messages
        return "The event occurred today [1].", "test-model", False

    monkeypatch.setattr(realtime, "generate_sync", fake_generate)

    answer = realtime.RealtimeSearchEngine("What happened today?")

    assert "The event occurred today [1]." in answer
    assert "https://example.com/report" in answer
    assert "untrusted quoted data" in captured["messages"][0]["content"]


def test_financial_quote_matches_ticker_names_by_word(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "chart": {
                    "result": [{
                        "meta": {
                            "regularMarketPrice": 190.5,
                            "chartPreviousClose": 189.0,
                            "currency": "USD",
                            "regularMarketTime": 1795176000,
                        }
                    }],
                    "error": None,
                }
            }

    requested = []
    monkeypatch.setattr(
        realtime.requests,
        "get",
        lambda url, **kwargs: (requested.append(url) or FakeResponse()),
    )

    answer = realtime.get_live_financial_quote("What is Apple's stock price?")

    assert requested == ["https://query1.finance.yahoo.com/v8/finance/chart/AAPL"]
    assert "190.50 USD" in answer
    assert "Source: https://query1.finance.yahoo.com" in answer


def test_financial_quote_avoids_partial_company_name(monkeypatch):
    monkeypatch.setattr(
        realtime.requests,
        "get",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("unexpected quote")),
    )

    assert realtime.get_live_financial_quote("stock price of pineapple") == ""
