"""Daily totals for the "Where did my time go?" view.

The route only loads the rows that could touch the requested days; all of the
adding up happens in app/stats.py.
"""

from datetime import timedelta
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import selectinload

from app import stats, timer
from app.models import FocusSession, Task
from app.routers.tasks import DbSession
from app.schemas import DayStats

router = APIRouter(prefix="/stats", tags=["stats"])


def parse_zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unknown time zone: {name!r}",
        ) from None


@router.get("/daily", response_model=list[DayStats])
def daily_stats(
    db: DbSession,
    days: Annotated[int, Query(ge=1, le=31)] = 7,
    tz: Annotated[str, Query(description="IANA time zone, e.g. America/New_York")] = "UTC",
) -> list[DayStats]:
    zone = parse_zone(tz)
    now = timer.utcnow()
    day_list = stats.day_range(stats.local_date(now, zone), days)
    window_start = stats.local_midnight(day_list[0], zone)
    window_end = stats.local_midnight(day_list[-1] + timedelta(days=1), zone)

    # Sessions that overlap the window: started before it ends, and either
    # still running or ended after it starts. Breaks come in one extra query
    # (selectinload) instead of one query per session.
    sessions = db.scalars(
        select(FocusSession)
        .where(
            FocusSession.started_at < window_end,
            or_(FocusSession.ended_at.is_(None), FocusSession.ended_at >= window_start),
        )
        .options(selectinload(FocusSession.breaks))
    ).all()
    finished_tasks = db.scalars(
        select(Task).where(Task.completed_at >= window_start, Task.completed_at < window_end)
    ).all()

    totals = stats.daily_totals(sessions, finished_tasks, day_list, now, zone)
    return [
        DayStats(
            date=t.day,
            estimated_min=t.estimated_min,
            focused_ms=t.focused_ms,
            break_ms=t.break_ms,
            tasks_finished=t.tasks_finished,
        )
        for t in totals
    ]
