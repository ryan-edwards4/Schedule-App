"""API tests for GET /stats/daily, with a fake clock and rows inserted directly.

The fake "now" is in 2025, so tasks you've made in your local database while
trying the app never fall inside these tests' date windows.
"""

from datetime import UTC, date, datetime, timedelta

import pytest

from app import timer
from app.db import get_db
from app.main import app
from app.models import Break, FocusSession, Task, TaskStatus

# Noon UTC on June 15, 2025 = 8:00 in New York (EDT, UTC-4).
NOW = datetime(2025, 6, 15, 12, 0, tzinfo=UTC)
MIN = 60_000


@pytest.fixture
def clock(monkeypatch):
    holder = {"now": NOW}
    monkeypatch.setattr(timer, "utcnow", lambda: holder["now"])
    return holder


@pytest.fixture
def db(client):
    """The same database session the routes use inside this test."""
    return app.dependency_overrides[get_db]()


def utc(day, hour, minute=0) -> datetime:
    return datetime(2025, 6, day, hour, minute, tzinfo=UTC)


def add_task(db, estimate_min=60, completed_at=None) -> Task:
    task = Task(
        title="Study",
        estimate_min=estimate_min,
        status=TaskStatus.DONE if completed_at else TaskStatus.TODO,
        completed_at=completed_at,
    )
    db.add(task)
    db.flush()
    return task


def add_session(db, task, started_at, ended_at=None, breaks=()) -> FocusSession:
    session = FocusSession(task=task, started_at=started_at, ended_at=ended_at)
    session.breaks = [Break(started_at=s, ended_at=e) for s, e in breaks]
    db.add(session)
    db.flush()
    return session


def get_stats(client, **params):
    return client.get("/stats/daily", params=params)


def test_returns_seven_zero_filled_days_by_default(client, clock):
    response = get_stats(client)

    assert response.status_code == 200
    body = response.json()
    assert [d["date"] for d in body] == [str(date(2025, 6, d)) for d in range(9, 16)]
    assert all(
        d["focused_ms"] == d["break_ms"] == d["estimated_min"] == d["tasks_finished"] == 0
        for d in body
    )


def test_totals_for_today(client, clock, db):
    task = add_task(db, estimate_min=50, completed_at=utc(15, 10))
    add_session(
        db,
        task,
        started_at=utc(15, 9),
        ended_at=utc(15, 10),
        breaks=[(utc(15, 9, 30), utc(15, 9, 35))],
    )

    today = get_stats(client, days=1).json()[0]

    assert today == {
        "date": "2025-06-15",
        "estimated_min": 50,
        "focused_ms": 55 * MIN,
        "break_ms": 5 * MIN,
        "tasks_finished": 1,
    }


def test_unfinished_session_counts_up_to_now(client, clock, db):
    add_session(db, add_task(db), started_at=utc(15, 11, 40))

    today = get_stats(client, days=1).json()[0]

    assert today["focused_ms"] == 20 * MIN


def test_session_crossing_midnight_in_the_users_zone(client, clock, db):
    # 03:30–04:30 UTC on June 14 is 23:30–00:30 in New York, across midnight.
    add_session(db, add_task(db), started_at=utc(14, 3, 30), ended_at=utc(14, 4, 30))

    body = get_stats(client, days=3, tz="America/New_York").json()

    by_date = {d["date"]: d["focused_ms"] for d in body}
    assert by_date == {"2025-06-13": 30 * MIN, "2025-06-14": 30 * MIN, "2025-06-15": 0}


def test_same_data_in_utc_is_one_day(client, clock, db):
    add_session(db, add_task(db), started_at=utc(14, 3, 30), ended_at=utc(14, 4, 30))

    body = get_stats(client, days=3, tz="UTC").json()

    assert {d["date"]: d["focused_ms"] for d in body}["2025-06-14"] == 60 * MIN


def test_sessions_outside_the_window_are_ignored(client, clock, db):
    add_session(db, add_task(db), started_at=utc(1, 9), ended_at=utc(1, 10))

    body = get_stats(client).json()

    assert sum(d["focused_ms"] for d in body) == 0


def test_unknown_time_zone_is_rejected(client, clock):
    response = get_stats(client, tz="Mars/Olympus_Mons")

    assert response.status_code == 422
    assert "Unknown time zone" in response.json()["detail"]


@pytest.mark.parametrize("days", [0, 32])
def test_days_out_of_range_is_rejected(client, clock, days):
    assert get_stats(client, days=days).status_code == 422


def test_finishing_a_session_records_completed_at(client, clock, db):
    # Close any session your local database already has running (rolled back later).
    for leftover in db.query(FocusSession).filter(FocusSession.ended_at.is_(None)):
        leftover.ended_at = NOW
    db.flush()
    task_id = client.post("/tasks", json={"title": "Read", "estimate_min": 30}).json()["id"]
    session_id = client.post(f"/tasks/{task_id}/sessions").json()["id"]
    clock["now"] = NOW + timedelta(minutes=25)

    client.post(f"/sessions/{session_id}/finish")

    task = next(t for t in client.get("/tasks").json() if t["id"] == task_id)
    assert task["status"] == "DONE"
    assert task["completed_at"] == "2025-06-15T12:25:00Z"
    today = get_stats(client, days=1).json()[0]
    assert today["tasks_finished"] == 1
    assert today["estimated_min"] == 30
    assert today["focused_ms"] == 25 * MIN
