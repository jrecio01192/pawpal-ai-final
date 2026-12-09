"""Offline tests of PawPal+ -> local Ollama request and fail-safe validation.

These tests mock the localhost HTTP response. They do not assert that a live
Ollama model is installed or that its generated explanations are accurate.
"""

import json
from datetime import datetime

import ai_planner
from ai_planner import generate_daily_plan
from pawpal_system import Owner
from task_management import create_care_task

NOW = datetime(2026, 11, 22, 12, 0)


class FakeHTTPResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, *args):
        return json.dumps(self.payload).encode()


def make_owner_with_task():
    owner = Owner("Jordan")
    owner.add_pet("Mochi", "Cat")
    task = create_care_task(owner, "Mochi", "Breakfast", datetime(2026, 11, 22, 8))
    return owner, task


def test_local_ollama_request_no_key_and_grounded_schema(monkeypatch):
    owner, task = make_owner_with_task()
    sent = {}

    def fake_urlopen(request, timeout):
        sent["url"] = request.full_url
        sent["timeout"] = timeout
        sent["body"] = json.loads(request.data)
        answer = {
            "summary": "Check the recorded morning feeding.",
            "recommendations": [{
                "task_id": task.id,
                "priority": "high",
                "reason": "The feeding task is overdue; check whether it was completed.",
            }],
        }
        return FakeHTTPResponse({"message": {"content": json.dumps(answer)}})

    monkeypatch.setattr(ai_planner, "urlopen", fake_urlopen)
    plan = generate_daily_plan(owner, NOW.date(), now=NOW, use_ai=True, provider="ollama")
    assert plan.mode == "AI (local Ollama)"
    assert plan.items[0].priority == "High"
    assert plan.items[0].task_id == task.id
    assert sent["url"] == "http://127.0.0.1:11434/api/chat"
    assert sent["body"]["model"] == "gemma3:1b"
    assert sent["body"]["stream"] is False
    assert sent["body"]["format"]["type"] == "object"
    assert "\"task_id\": \"1\"" in sent["body"]["messages"][1]["content"]
    assert sent["body"]["format"]["properties"]["recommendations"]["items"]["properties"]["task_id"]["enum"] == ["1"]
    assert "api_key" not in sent["body"]


def test_local_ollama_respects_selected_model(monkeypatch):
    owner, task = make_owner_with_task()
    seen = {}

    def fake_urlopen(request, timeout):
        seen.update(json.loads(request.data))
        return FakeHTTPResponse({"message": {"content": json.dumps({
            "summary": "Review care tasks.",
            "recommendations": [{"task_id": task.id, "priority": "high", "reason": "Overdue."}],
        })}})

    monkeypatch.setattr(ai_planner, "urlopen", fake_urlopen)
    plan = generate_daily_plan(owner, NOW.date(), now=NOW, use_ai=True,
                               provider="ollama", model="gemma3:4b")
    assert plan.mode == "AI (local Ollama)"
    assert seen["model"] == "gemma3:4b"


def test_local_ollama_unavailable_falls_back(monkeypatch):
    owner, task = make_owner_with_task()

    def unavailable(request, timeout):
        raise ConnectionError("Ollama not running")

    monkeypatch.setattr(ai_planner, "urlopen", unavailable)
    plan = generate_daily_plan(owner, NOW.date(), now=NOW, use_ai=True, provider="ollama")
    assert plan.mode == "Rules-only preview"
    assert plan.warning
    assert plan.items[0].priority == "High"
    assert not task.completed


def test_local_ollama_invalid_json_falls_back(monkeypatch):
    owner, task = make_owner_with_task()
    monkeypatch.setattr(ai_planner, "urlopen", lambda request, timeout: FakeHTTPResponse(
        {"message": {"content": "this is not json"}}
    ))
    plan = generate_daily_plan(owner, NOW.date(), now=NOW, use_ai=True, provider="ollama")
    assert plan.mode == "Rules-only preview"
    assert plan.items[0].task_id == task.id
    assert plan.warning


def test_local_ollama_rejects_fabricated_task_id(monkeypatch):
    owner, task = make_owner_with_task()
    monkeypatch.setattr(ai_planner, "urlopen", lambda request, timeout: FakeHTTPResponse(
        {"message": {"content": json.dumps({
            "summary": "Check care tasks.",
            "recommendations": [{"task_id": "fake", "priority": "high", "reason": "Do this."}],
        })}}
    ))
    plan = generate_daily_plan(owner, NOW.date(), now=NOW, use_ai=True, provider="ollama")
    assert plan.mode == "Rules-only preview"
    assert plan.warning
    assert plan.items[0].task_id == task.id


def test_unsupported_provider_is_rejected():
    owner, _ = make_owner_with_task()
    try:
        generate_daily_plan(owner, NOW.date(), now=NOW, use_ai=True, provider="external")
    except ValueError as e:
        assert "provider" in str(e)
    else:
        assert False, "Unknown provider should not be allowed"
