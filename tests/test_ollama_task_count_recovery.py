"""Mocked tests for a small local model that omits tasks from its JSON plan.

These do not replace a live Ollama test on the user's computer.
"""

import json
from datetime import datetime

import ai_planner
from ai_planner import generate_daily_plan
from pawpal_system import Owner
from task_management import create_care_task

NOW = datetime(2026, 12, 9, 12, 0)


class FakeResponse:
    def __init__(self, content):
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, *unused):
        return False

    def read(self, *unused):
        return json.dumps({"message": {"content": json.dumps(self.content)}}).encode()


def two_conflicting_daily_tasks():
    owner = Owner("Taylor")
    owner.add_pet("Mochi", "Cat")
    create_care_task(owner, "Mochi", "Breakfast", datetime(2026, 12, 9, 8), "daily")
    create_care_task(owner, "Mochi", "Water check", datetime(2026, 12, 9, 8), "daily")
    return owner


def test_ollama_omits_second_daily_task_then_per_task_retry_succeeds(monkeypatch):
    owner = two_conflicting_daily_tasks()
    sent = []

    def fake_urlopen(request, timeout):
        body = json.loads(request.data)
        sent.append(body)
        if len(sent) == 1:
            # Matches the reported failure: one suggestion for two tasks.
            return FakeResponse({"summary": "Review tasks", "recommendations": [
                {"task_id": "1", "priority": "high", "reason": "Check breakfast."},
            ]})
        return FakeResponse({"priority": "high", "reason": "Check this overdue care task."})

    monkeypatch.setattr(ai_planner, "urlopen", fake_urlopen)
    plan = generate_daily_plan(owner, NOW.date(), now=NOW, use_ai=True, provider="ollama")

    assert len(sent) == 3  # failed batch + two single-task requests
    assert sent[0]["format"]["properties"]["recommendations"]["minItems"] == 2
    assert sent[0]["format"]["properties"]["recommendations"]["maxItems"] == 2
    assert [req["format"]["required"] for req in sent[1:]] == [
        ["priority", "reason"], ["priority", "reason"],
    ]
    assert plan.mode == "AI (local Ollama)"
    assert len(plan.items) == 2
    assert all(item.overdue and item.conflict for item in plan.items)
    assert all(item.priority == "High" for item in plan.items)
    assert {item.task_id for item in plan.items} == {task.id for task in owner.get_tasks()}
    assert all(not task.completed for task in owner.get_tasks())


def test_ollama_retry_fails_validation_and_returns_rules_fallback(monkeypatch):
    owner = two_conflicting_daily_tasks()
    responses = iter([
        {"summary": "Review tasks", "recommendations": []},
        {"priority": "high", "reason": "Review this overdue task."},
        {"priority": "low", "reason": "No conflict."},  # unsafe for overdue/conflict
    ])

    monkeypatch.setattr(ai_planner, "urlopen", lambda request, timeout: FakeResponse(next(responses)))
    plan = generate_daily_plan(owner, NOW.date(), now=NOW, use_ai=True, provider="ollama")
    assert plan.mode == "Rules-only preview"
    assert plan.warning
    assert len(plan.items) == 2
    assert all(item.priority == "High" for item in plan.items)


def test_ollama_extra_tasks_trigger_same_recovery(monkeypatch):
    owner = two_conflicting_daily_tasks()
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(json.loads(request.data))
        if len(calls) == 1:
            return FakeResponse({"summary": "Review", "recommendations": [
                {"task_id": str(i), "priority": "high", "reason": "Check."}
                for i in range(1, 4)
            ]})
        return FakeResponse({"priority": "high", "reason": "Check if already done."})

    monkeypatch.setattr(ai_planner, "urlopen", fake_urlopen)
    plan = generate_daily_plan(owner, NOW.date(), now=NOW, use_ai=True, provider="ollama")
    assert len(calls) == 3
    assert plan.mode == "AI (local Ollama)"
    assert len(plan.items) == 2
