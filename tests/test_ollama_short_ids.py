"""More targeted tests for the reduced-UUID Ollama prompt and diagnosis."""
import json
import logging
from datetime import datetime

import ai_planner
from ai_planner import generate_daily_plan
from pawpal_system import Owner
from task_management import create_care_task


class FakeResponse:
    def __init__(self, contents):
        self.contents = contents

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, *args):
        return json.dumps({"message": {"content": json.dumps(self.contents)}}).encode()


def setup_owner():
    owner = Owner("Taylor")
    owner.add_pet("Mochi", "Cat")
    create_care_task(owner, "Mochi", "Breakfast", datetime(2026, 12, 9, 8, 0))
    create_care_task(owner, "Mochi", "Water", datetime(2026, 12, 9, 9, 0))
    return owner


def test_short_ids_are_restored_and_validated(monkeypatch):
    owner = setup_owner()
    seen = {}

    def fake_urlopen(request, timeout):
        seen.update(json.loads(request.data))
        return FakeResponse({
            "summary": "Check recorded tasks.",
            "recommendations": [
                {"task_id": "1", "priority": "high", "reason": "Overdue; verify completion."},
                {"task_id": "2", "priority": "high", "reason": "Past the scheduled time."},
            ],
        })

    monkeypatch.setattr(ai_planner, "urlopen", fake_urlopen)
    plan = generate_daily_plan(owner, datetime(2026, 12, 9).date(),
                               now=datetime(2026, 12, 9, 12, 0),
                               use_ai=True, provider="ollama")
    assert plan.mode == "AI (local Ollama)"
    assert len(plan.items) == 2
    assert {item.task_id for item in plan.items} == {task.id for task in owner.get_tasks()}
    assert seen["format"]["properties"]["recommendations"]["items"]["properties"]["task_id"]["enum"] == ["1", "2"]
    assert all(item.priority == "High" for item in plan.items)


def test_duplicate_short_id_still_rejected_and_logs_reason(monkeypatch, caplog):
    owner = setup_owner()
    monkeypatch.setattr(ai_planner, "urlopen", lambda request, timeout: FakeResponse({
        "summary": "Check recorded tasks.",
        "recommendations": [
            {"task_id": "1", "priority": "high", "reason": "First."},
            {"task_id": "1", "priority": "high", "reason": "Repeated."},
        ],
    }))
    with caplog.at_level(logging.WARNING):
        plan = generate_daily_plan(owner, datetime(2026, 12, 9).date(),
                                   now=datetime(2026, 12, 9, 12, 0),
                                   use_ai=True, provider="ollama")
    assert plan.mode == "Rules-only preview"
    assert len(plan.items) == 2
    assert "AI response contained an unknown or duplicate task ID" in caplog.text
