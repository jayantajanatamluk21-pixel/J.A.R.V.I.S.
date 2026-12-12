import os
import sys
from pathlib import Path
from response_timing import report_response_time

ROOT = str(Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend.services.decision import decide_intent
from core.SystemGuardian import get_system_health_report, get_daily_briefing
from core.KnowledgeVault import save_note, ask_vault
from core.Vision import DescribeScreen

@report_response_time
def test_intent_routing():
    queries = [
        ("explain my screen", "vision"),
        ("system health", "system_health"),
        ("daily briefing", "daily_briefing"),
        ("remember that my gate code is 4412", "save_note"),
        ("search notes for gate code", "ask_vault")
    ]
    for q, expected in queries:
        d = decide_intent(q)
        print(f"Query: '{q}' -> Decision: {d}")
        assert any(expected in item for item in d), f"Expected {expected} in {d}"
    print("Intent routing test passed!")

@report_response_time
def test_guardian():
    report = get_system_health_report()
    print("Health report:\n", report)
    assert len(report) > 0

    briefing = get_daily_briefing()
    print("\nBriefing:\n", briefing)
    assert len(briefing) > 0
    print("System guardian test passed!")

@report_response_time
def test_knowledge_vault():
    res1 = save_note("Flight Details", "Flight to Tokyo departs at 10:30 AM from Terminal 3.")
    print("Saved note:", res1)
    ans = ask_vault("What terminal is the Tokyo flight?")
    print("Vault answer:\n", ans)
    assert len(ans) > 0
    print("Knowledge vault test passed!")

@report_response_time
def test_vision():
    desc = DescribeScreen("Test screenshot capture")
    print("Vision output:\n", desc)
    assert len(desc) > 0
    print("Vision screen capture test passed!")

if __name__ == "__main__":
    print("Running All Upgrades Test Suite...")
    test_intent_routing()
    test_guardian()
    test_knowledge_vault()
    test_vision()
    print("\nALL UPGRADES TEST SUITE PASSED SUCCESSFULLY!")
