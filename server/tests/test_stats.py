"""Unit tests for the daily totals. No database, no web server, no real clock."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app import stats

NY = ZoneInfo("America/New_York")
MIN = 60_000
HOUR = 60 * MIN


def ny(year, month, day, hour=0, minute=0) -> datetime:
    """A New York wall-clock time, as an aware datetime."""
    return datetime(year, month, day, hour, minute, tzinfo=NY)


@dataclass
class Span:
    started_at: datetime
    ended_at: datetime | None = None


@dataclass
class Session:
    started_at: datetime
    ended_at: datetime | None = None
    paused_ms: int = 0
    paused_at: datetime | None = None
    breaks: list[Span] = field(default_factory=list)


@dataclass
class Task:
    estimate_min: int
    completed_at: datetime | None


# ---- split_by_day ----


def test_interval_within_one_day():
    result = stats.split_by_day(ny(2026, 12, 9, 9), ny(2026, 12, 9, 10, 30), NY)
    assert result == {date(2026, 12, 9): 90 * MIN}


def test_interval_crossing_midnight_is_split():
    result = stats.split_by_day(ny(2026, 12, 9, 23), ny(2026, 12, 10, 1), NY)
    assert result == {date(2026, 12, 9): HOUR, date(2026, 12, 10): HOUR}


def test_interval_spanning_several_days():
    result = stats.split_by_day(ny(2026, 12, 9, 12), ny(2026, 12, 11, 12), NY)
    assert result == {
        date(2026, 12, 9): 12 * HOUR,
        date(2026, 12, 10): 24 * HOUR,
        date(2026, 12, 11): 12 * HOUR,
    }


def test_days_follow_the_users_zone_not_utc():
    # 03:00 UTC on Dec 10 is still 22:00 on Dec 9 in New York.
    start = datetime(2026, 12, 10, 3, 0, tzinfo=UTC)
    result = stats.split_by_day(start, start + timedelta(hours=1), NY)
    assert result == {date(2026, 12, 9): HOUR}


def test_spring_forward_day_has_23_hours():
    # Clocks jump from 2:00 to 3:00 on March 8, 2026 in New York.
    result = stats.split_by_day(ny(2026, 3, 8), ny(2026, 3, 9), NY)
    assert result == {date(2026, 3, 8): 23 * HOUR}


def test_fall_back_day_has_25_hours():
    # Clocks go back from 2:00 to 1:00 on November 1, 2026 in New York.
    result = stats.split_by_day(ny(2026, 11, 1), ny(2026, 11, 2), NY)
    assert result == {date(2026, 11, 1): 25 * HOUR}


def test_empty_or_backwards_interval_is_nothing():
    assert stats.split_by_day(ny(2026, 12, 9, 9), ny(2026, 12, 9, 9), NY) == {}
    assert stats.split_by_day(ny(2026, 12, 9, 10), ny(2026, 12, 9, 9), NY) == {}


# ---- spread ----


def test_spread_is_proportional_and_adds_up_exactly():
    shares = stats.spread(10, {date(2026, 12, 9): 1, date(2026, 12, 10): 2})
    assert shares == {date(2026, 12, 9): 3, date(2026, 12, 10): 7}
    assert sum(shares.values()) == 10


# ---- session_by_day ----


def test_finished_session_minus_breaks_and_pauses():
    session = Session(
        started_at=ny(2026, 12, 9, 9),
        ended_at=ny(2026, 12, 9, 10),
        paused_ms=10 * MIN,
        breaks=[Span(ny(2026, 12, 9, 9, 30), ny(2026, 12, 9, 9, 35))],
    )
    focus, breaks = stats.session_by_day(session, now=ny(2026, 12, 9, 12), tz=NY)
    assert focus == {date(2026, 12, 9): 45 * MIN}
    assert breaks == {date(2026, 12, 9): 5 * MIN}


def test_unfinished_session_counts_up_to_now():
    session = Session(started_at=ny(2026, 12, 9, 9))
    focus, _ = stats.session_by_day(session, now=ny(2026, 12, 9, 9, 25), tz=NY)
    assert focus == {date(2026, 12, 9): 25 * MIN}


def test_session_crossing_midnight():
    session = Session(started_at=ny(2026, 12, 9, 23, 30), ended_at=ny(2026, 12, 10, 0, 45))
    focus, _ = stats.session_by_day(session, now=ny(2026, 12, 10, 9), tz=NY)
    assert focus == {date(2026, 12, 9): 30 * MIN, date(2026, 12, 10): 45 * MIN}


def test_break_spanning_midnight_is_split_too():
    session = Session(
        started_at=ny(2026, 12, 9, 23),
        ended_at=ny(2026, 12, 10, 1),
        breaks=[Span(ny(2026, 12, 9, 23, 58), ny(2026, 12, 10, 0, 4))],
    )
    focus, breaks = stats.session_by_day(session, now=ny(2026, 12, 10, 9), tz=NY)
    assert breaks == {date(2026, 12, 9): 2 * MIN, date(2026, 12, 10): 4 * MIN}
    assert focus == {date(2026, 12, 9): 58 * MIN, date(2026, 12, 10): 56 * MIN}


def test_running_break_counts_up_to_now():
    session = Session(started_at=ny(2026, 12, 9, 9), breaks=[Span(ny(2026, 12, 9, 9, 20))])
    focus, breaks = stats.session_by_day(session, now=ny(2026, 12, 9, 9, 27), tz=NY)
    assert focus == {date(2026, 12, 9): 20 * MIN}
    assert breaks == {date(2026, 12, 9): 7 * MIN}


def test_open_pause_is_an_exact_interval():
    # Paused at 23:50 and still paused at 00:30: none of that is focus time.
    session = Session(started_at=ny(2026, 12, 9, 23), paused_at=ny(2026, 12, 9, 23, 50))
    focus, _ = stats.session_by_day(session, now=ny(2026, 12, 10, 0, 30), tz=NY)
    assert focus == {date(2026, 12, 9): 50 * MIN, date(2026, 12, 10): 0}


def test_past_pauses_are_spread_by_active_time():
    # 3 h session across midnight: 1 h on Dec 9, 2 h on Dec 10, 30 min paused.
    session = Session(
        started_at=ny(2026, 12, 9, 23),
        ended_at=ny(2026, 12, 10, 2),
        paused_ms=30 * MIN,
    )
    focus, _ = stats.session_by_day(session, now=ny(2026, 12, 10, 9), tz=NY)
    assert focus == {date(2026, 12, 9): 50 * MIN, date(2026, 12, 10): 100 * MIN}


def test_focus_never_goes_below_zero():
    session = Session(
        started_at=ny(2026, 12, 9, 9), ended_at=ny(2026, 12, 9, 9, 10), paused_ms=99 * MIN
    )
    focus, _ = stats.session_by_day(session, now=ny(2026, 12, 9, 12), tz=NY)
    assert focus == {date(2026, 12, 9): 0}


# ---- daily_totals ----


def test_daily_totals_zero_fills_and_counts_finished_tasks():
    days = stats.day_range(date(2026, 12, 10), 3)
    sessions = [Session(started_at=ny(2026, 12, 9, 9), ended_at=ny(2026, 12, 9, 10))]
    tasks = [
        Task(estimate_min=50, completed_at=ny(2026, 12, 9, 10)),
        Task(estimate_min=20, completed_at=ny(2026, 12, 9, 18)),
        Task(estimate_min=99, completed_at=ny(2026, 12, 1, 9)),  # outside the window
        Task(estimate_min=99, completed_at=None),
    ]

    result = stats.daily_totals(sessions, tasks, days, now=ny(2026, 12, 10, 12), tz=NY)

    assert [d.day for d in result] == [date(2026, 12, 8), date(2026, 12, 9), date(2026, 12, 10)]
    assert result[0] == stats.DayTotals(date(2026, 12, 8))
    assert result[1].focused_ms == HOUR
    assert result[1].estimated_min == 70
    assert result[1].tasks_finished == 2
    assert result[2] == stats.DayTotals(date(2026, 12, 10))


def test_day_range_ends_today_oldest_first():
    assert stats.day_range(date(2026, 12, 10), 3) == [
        date(2026, 12, 8),
        date(2026, 12, 9),
        date(2026, 12, 10),
    ]
