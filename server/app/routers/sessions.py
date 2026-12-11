"""Focus session routes: start, pause, resume, breaks, finish.

A session moves through a small state machine:

    running ──pause──▶ paused ──resume──▶ running
    running ──break──▶ on_break ──end break──▶ running
    any of the above ──finish──▶ finished

Any request that doesn't fit the current state gets 409 Conflict.
The timing rules themselves live in app/timer.py.
"""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import timer
from app.models import Break, FocusSession, TaskStatus
from app.routers.tasks import DbSession, get_task_or_404
from app.schemas import SessionRead

router = APIRouter(tags=["sessions"])


def conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def get_active_session(db: Session) -> FocusSession | None:
    query = select(FocusSession).where(FocusSession.ended_at.is_(None))
    return db.scalars(query).first()


def get_open_session_or_error(session_id: int, db: Session) -> FocusSession:
    """Load a session that can still change: 404 if missing, 409 if finished."""
    session = db.get(FocusSession, session_id)
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if session.ended_at is not None:
        raise conflict("This session is already finished")
    return session


def save_and_read(session: FocusSession, db: Session) -> SessionRead:
    db.commit()
    db.refresh(session)
    return SessionRead.build(session, timer.utcnow())


@router.post(
    "/tasks/{task_id}/sessions",
    response_model=SessionRead,
    status_code=status.HTTP_201_CREATED,
)
def start_session(task_id: int, db: DbSession) -> SessionRead:
    task = get_task_or_404(task_id, db)
    if task.status == TaskStatus.DONE:
        raise conflict("This task is already done")
    if get_active_session(db) is not None:
        raise conflict("Another focus session is already running")

    session = FocusSession(task=task, started_at=timer.utcnow())
    task.set_status(TaskStatus.IN_PROGRESS, session.started_at)
    db.add(session)
    return save_and_read(session, db)


@router.get("/sessions/active", response_model=SessionRead | None)
def read_active_session(db: DbSession) -> SessionRead | None:
    session = get_active_session(db)
    return SessionRead.build(session, timer.utcnow()) if session else None


@router.post("/sessions/{session_id}/pause", response_model=SessionRead)
def pause_session(session_id: int, db: DbSession) -> SessionRead:
    session = get_open_session_or_error(session_id, db)
    if session.paused_at is not None:
        raise conflict("The timer is already paused")
    if timer.open_span(session.breaks) is not None:
        raise conflict("End the break before pausing")

    session.paused_at = timer.utcnow()
    return save_and_read(session, db)


@router.post("/sessions/{session_id}/resume", response_model=SessionRead)
def resume_session(session_id: int, db: DbSession) -> SessionRead:
    session = get_open_session_or_error(session_id, db)
    if session.paused_at is None:
        raise conflict("The timer is not paused")

    # Fold this pause into the running total, then clear it.
    session.paused_ms += timer.ms_between(session.paused_at, timer.utcnow())
    session.paused_at = None
    return save_and_read(session, db)


@router.post("/sessions/{session_id}/breaks", response_model=SessionRead)
def start_break(session_id: int, db: DbSession) -> SessionRead:
    session = get_open_session_or_error(session_id, db)
    if session.paused_at is not None:
        raise conflict("Resume the timer before taking a break")
    if timer.open_span(session.breaks) is not None:
        raise conflict("You're already on a break")
    if timer.breaks_left(session.task.estimate_min, len(session.breaks)) == 0:
        raise conflict("No breaks left for this task")

    session.breaks.append(Break(started_at=timer.utcnow()))
    return save_and_read(session, db)


@router.post("/sessions/{session_id}/breaks/end", response_model=SessionRead)
def end_break(session_id: int, db: DbSession) -> SessionRead:
    session = get_open_session_or_error(session_id, db)
    current_break = timer.open_span(session.breaks)
    if current_break is None:
        raise conflict("You're not on a break")

    current_break.ended_at = timer.utcnow()
    return save_and_read(session, db)


@router.post("/sessions/{session_id}/finish", response_model=SessionRead)
def finish_session(session_id: int, db: DbSession) -> SessionRead:
    session = get_open_session_or_error(session_id, db)
    now = timer.utcnow()

    # Close anything still open, so the saved times add up.
    if session.paused_at is not None:
        session.paused_ms += timer.ms_between(session.paused_at, now)
        session.paused_at = None
    current_break = timer.open_span(session.breaks)
    if current_break is not None:
        current_break.ended_at = now

    session.ended_at = now
    session.task.set_status(TaskStatus.DONE, now)
    return save_and_read(session, db)
