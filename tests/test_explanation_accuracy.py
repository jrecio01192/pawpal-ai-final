"""Accuracy regression tests: model wording must agree with stored task flags."""
from datetime import datetime

from ai_planner import _validate_ai_plan, generate_daily_plan
from pawpal_system import Owner
from task_management import create_care_task


def _owner_with_conflicting_tasks():
    owner = Owner("Jordan")
    owner.add_pet("bug", "Other")
    walk = create_care_task(owner, "bug", "walk", datetime(2026, 12, 9, 8, 0), "daily")
    feed = create_care_task(owner, "bug", "feed", datetime(2026, 12, 9, 8, 0), "daily")
    return owner, walk, feed


def test_false_overdue_claim_is_corrected_for_future_conflicting_tasks():
    owner, walk, feed = _owner_with_conflicting_tasks()
    day = datetime(2026, 12, 9).date()
    # Before 8 AM, neither task is overdue; both have a schedule conflict.
    base = generate_daily_plan(owner, day, now=datetime(2026, 12, 9, 3, 15))
    assert all(i.conflict and not i.overdue for i in base.items)
    payload = {
        "summary": "Schedule a walk for the bug.",
        "recommendations": [
            {"task_id": walk.id, "priority": "high", "reason": "The bug needs exercise and the walk is overdue."},
            {"task_id": feed.id, "priority": "medium", "reason": "The bug needs food and the feeding is also overdue."},
        ],
    }
    plan = _validate_ai_plan(payload, base, mode="AI (local Ollama)")
    assert plan.mode == "AI (local Ollama)"
    assert plan.summary == base.summary
    assert len(plan.items) == 2
    assert {i.priority for i in plan.items} == {"High", "Medium"}
    assert all("overdue" not in i.reason.casefold() for i in plan.items)
    assert all("the bug" not in i.reason.casefold() for i in plan.items)
    assert all(i.conflict for i in plan.items)


def test_proper_name_article_removed_but_valid_reason_preserved():
    owner, walk, _ = _owner_with_conflicting_tasks()
    day = datetime(2026, 12, 9).date()
    base = generate_daily_plan(owner, day, now=datetime(2026, 12, 9, 3, 15))
    items_by_id = {i.task_id: i for i in base.items}
    payload = {
        "summary": "Take the bug for a walk.",
        "recommendations": [
            {"task_id": task_id, "priority": "medium", "reason": "Give the bug attention today."}
            for task_id in items_by_id
        ],
    }
    plan = _validate_ai_plan(payload, base)
    assert plan.summary == base.summary
    assert all("the bug" not in i.reason.casefold() for i in plan.items)
    assert all("bug attention" in i.reason for i in plan.items)


def test_correct_overdue_claim_is_not_replaced():
    owner, walk, feed = _owner_with_conflicting_tasks()
    now = datetime(2026, 12, 9, 12)
    base = generate_daily_plan(owner, now.date(), now=now)
    assert all(i.overdue for i in base.items)
    payload = {
        "summary": "Review overdue tasks.",
        "recommendations": [
            {"task_id": i.task_id, "priority": "high", "reason": "This task is overdue; check whether it was done."}
            for i in base.items
        ],
    }
    plan = _validate_ai_plan(payload, base)
    assert all("overdue" in i.reason for i in plan.items)


def test_false_conflict_claim_is_corrected():
    owner = Owner("Jordan")
    owner.add_pet("Bug", "Other")
    task = create_care_task(owner, "Bug", "walk", datetime(2026, 12, 9, 9, 0))
    base = generate_daily_plan(owner, datetime(2026, 12, 9).date(), now=datetime(2026, 12, 9, 8))
    assert not base.items[0].conflict
    plan = _validate_ai_plan({
        "summary": "Review tasks.",
        "recommendations": [{"task_id": task.id, "priority": "low", "reason": "There is a scheduling conflict."}],
    }, base)
    assert "conflict" not in plan.items[0].reason
    assert plan.items[0].reason == base.items[0].reason


def test_invalid_model_priority_still_rejected():
    owner, _, _ = _owner_with_conflicting_tasks()
    base = generate_daily_plan(owner, datetime(2026, 12, 9).date(), now=datetime(2026, 12, 9, 3))
    payload = {
        "summary": "Review tasks.",
        "recommendations": [{"task_id": i.task_id, "priority": "low", "reason": "A routine."} for i in base.items],
    }
    import pytest
    with pytest.raises(ValueError, match="scheduling conflict"):
        _validate_ai_plan(payload, base)


def test_model_claim_of_missed_completion_is_not_shown():
    owner, _, _ = _owner_with_conflicting_tasks()
    base = generate_daily_plan(owner, datetime(2026, 12, 9).date(), now=datetime(2026, 12, 9, 9))
    payload = {"summary": "Review.", "recommendations": [
        {"task_id": i.task_id, "priority": "high", "reason": "You missed this task."}
        for i in base.items
    ]}
    plan = _validate_ai_plan(payload, base)
    assert all("missed" not in i.reason for i in plan.items)
    assert all("check whether" in i.reason.lower() for i in plan.items)
