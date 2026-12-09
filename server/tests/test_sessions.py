"""API tests for focus sessions, using a fake clock so times are exact."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import update

from app import timer
from app.db import get_db
from app.main import app
from app.models import FocusSession

START = datetime(2026, 12, 9, 9, 0, tzinfo=UTC)


class FakeClock:
    def __init__(self) -> None:
        self.now = START

    def advance(self, minutes: float) -> None:
        self.now += timedelta(minutes=minutes)


@pytest.fixture(autouse=True)
def no_leftover_sessions(client):
    """Only one session can run at a time, so close any your local database
    already has. This runs inside the test's transaction and is rolled back."""
    db = app.dependency_overrides[get_db]()
    db.execute(
        update(FocusSession).where(FocusSession.ended_at.is_(None)).values(ended_at=START)
    )


@pytest.fixture
def clock(monkeypatch):
    fake = FakeClock()
    # Routes call timer.utcnow(), so swapping it here controls "now" everywhere.
    monkeypatch.setattr(timer, "utcnow", lambda: fake.now)
    return fake


def create_task(client, estimate_min=60):
    response = client.post("/tasks", json={"title": "Study", "estimate_min": estimate_min})
    return response.json()["id"]


def start(client, task_id):
    return client.post(f"/tasks/{task_id}/sessions")


def test_start_session(client, clock):
    task_id = create_task(client, estimate_min=60)

    response = start(client, task_id)

    assert response.status_code == 201
    body = response.json()
    assert body["state"] == "running"
    assert body["remaining_ms"] == 60 * 60_000
    assert body["breaks_total"] == 2
    assert body["breaks_left"] == 2
    assert body["task_title"] == "Study"
    tasks = client.get("/tasks").json()
    assert next(t for t in tasks if t["id"] == task_id)["status"] == "IN_PROGRESS"


def test_active_session_survives_a_reload(client, clock):
    task_id = create_task(client, estimate_min=60)
    session_id = start(client, task_id).json()["id"]
    clock.advance(10)

    # A page reload just asks the server again; the answer comes from timestamps.
    body = client.get("/sessions/active").json()

    assert body["id"] == session_id
    assert body["remaining_ms"] == 50 * 60_000


def test_no_active_session_returns_null(client, clock):
    response = client.get("/sessions/active")

    assert response.status_code == 200
    assert response.json() is None


def test_only_one_session_at_a_time(client, clock):
    start(client, create_task(client))

    response = start(client, create_task(client))

    assert response.status_code == 409


def test_pause_and_resume(client, clock):
    session_id = start(client, create_task(client, estimate_min=60)).json()["id"]
    clock.advance(10)

    paused = client.post(f"/sessions/{session_id}/pause").json()
    clock.advance(20)  # time passes while paused...
    resumed = client.post(f"/sessions/{session_id}/resume").json()

    assert paused["state"] == "paused"
    assert resumed["state"] == "running"
    assert resumed["remaining_ms"] == 50 * 60_000  # ...but none of it counts


def test_pause_twice_is_a_conflict(client, clock):
    session_id = start(client, create_task(client)).json()["id"]
    client.post(f"/sessions/{session_id}/pause")

    assert client.post(f"/sessions/{session_id}/pause").status_code == 409


def test_resume_when_not_paused_is_a_conflict(client, clock):
    session_id = start(client, create_task(client)).json()["id"]

    assert client.post(f"/sessions/{session_id}/resume").status_code == 409


def test_break_flow(client, clock):
    session_id = start(client, create_task(client, estimate_min=60)).json()["id"]
    clock.advance(20)

    on_break = client.post(f"/sessions/{session_id}/breaks").json()
    clock.advance(2)
    during = client.get("/sessions/active").json()
    clock.advance(3)
    after = client.post(f"/sessions/{session_id}/breaks/end").json()

    assert on_break["state"] == "on_break"
    assert on_break["breaks_left"] == 1
    assert during["break_remaining_ms"] == 3 * 60_000
    assert after["state"] == "running"
    assert after["remaining_ms"] == 40 * 60_000  # the break didn't use focus time


def test_break_budget_used_up(client, clock):
    # 30 minutes earns exactly one break.
    session_id = start(client, create_task(client, estimate_min=30)).json()["id"]
    client.post(f"/sessions/{session_id}/breaks")
    client.post(f"/sessions/{session_id}/breaks/end")

    response = client.post(f"/sessions/{session_id}/breaks")

    assert response.status_code == 409
    assert response.json()["detail"] == "No breaks left for this task"


def test_short_task_gets_no_breaks(client, clock):
    session_id = start(client, create_task(client, estimate_min=25)).json()["id"]

    assert client.post(f"/sessions/{session_id}/breaks").status_code == 409


def test_break_while_paused_is_a_conflict(client, clock):
    session_id = start(client, create_task(client)).json()["id"]
    client.post(f"/sessions/{session_id}/pause")

    assert client.post(f"/sessions/{session_id}/breaks").status_code == 409


def test_end_break_when_not_on_one_is_a_conflict(client, clock):
    session_id = start(client, create_task(client)).json()["id"]

    assert client.post(f"/sessions/{session_id}/breaks/end").status_code == 409


def test_finish_marks_task_done(client, clock):
    task_id = create_task(client, estimate_min=60)
    session_id = start(client, task_id).json()["id"]
    clock.advance(10)
    client.post(f"/sessions/{session_id}/breaks")  # finish while on a break
    clock.advance(2)

    response = client.post(f"/sessions/{session_id}/finish")

    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "finished"
    assert body["remaining_ms"] == 50 * 60_000
    tasks = client.get("/tasks").json()
    assert next(t for t in tasks if t["id"] == task_id)["status"] == "DONE"
    # Nothing is active any more, and a finished session can't change.
    assert client.get("/sessions/active").json() is None
    assert client.post(f"/sessions/{session_id}/pause").status_code == 409


def test_cannot_start_a_done_task(client, clock):
    task_id = create_task(client)
    client.patch(f"/tasks/{task_id}", json={"status": "DONE"})

    assert start(client, task_id).status_code == 409


def test_missing_task_and_session_return_404(client, clock):
    assert start(client, 999999).status_code == 404
    assert client.post("/sessions/999999/pause").status_code == 404
    assert client.post("/sessions/999999/finish").status_code == 404
