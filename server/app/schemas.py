from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app import timer
from app.models import FocusSession, TaskStatus


class TaskCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    estimate_min: int = Field(ge=1, le=600)

    
class TaskUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    estimate_min: int | None = Field(default=None, ge=1, le=600)
    status: TaskStatus | None = None


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    estimate_min: int
    status: TaskStatus
    created_at: datetime
    completed_at: datetime | None


class SessionRead(BaseModel):
    """A focus session plus everything the client needs to draw the timer."""

    id: int
    task_id: int
    task_title: str
    estimate_min: int
    started_at: datetime
    ended_at: datetime | None
    paused_at: datetime | None
    state: timer.SessionState
    remaining_ms: int
    breaks_total: int
    breaks_used: int
    breaks_left: int
    current_break_started_at: datetime | None
    break_remaining_ms: int | None
    # The server's clock when this was built, so the client can correct for
    # its own clock being a little fast or slow.
    now: datetime

    @classmethod
    def build(cls, session: FocusSession, now: datetime) -> SessionRead:
        task = session.task
        breaks = session.breaks
        current_break = timer.open_span(breaks)
        focus_ms = timer.focus_elapsed_ms(
            session.started_at,
            session.ended_at,
            session.paused_ms,
            session.paused_at,
            breaks,
            now,
        )
        return cls(
            id=session.id,
            task_id=task.id,
            task_title=task.title,
            estimate_min=task.estimate_min,
            started_at=session.started_at,
            ended_at=session.ended_at,
            paused_at=session.paused_at,
            state=timer.session_state(session.ended_at, session.paused_at, breaks),
            remaining_ms=timer.remaining_ms(task.estimate_min, focus_ms),
            breaks_total=timer.break_budget(task.estimate_min),
            breaks_used=len(breaks),
            breaks_left=timer.breaks_left(task.estimate_min, len(breaks)),
            current_break_started_at=current_break.started_at if current_break else None,
            break_remaining_ms=(
                timer.break_remaining_ms(current_break.started_at, now)
                if current_break
                else None
            ),
            now=now,
        )


class DayStats(BaseModel):
    """One day of "where did my time go?". Times are milliseconds."""

    date: date
    estimated_min: int
    focused_ms: int
    break_ms: int
    tasks_finished: int
