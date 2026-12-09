"""Unit tests for the pure timer rules. No database, no web server, no real clock."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest

from app import timer

START = datetime(2026, 12, 9, 9, 0, tzinfo=UTC)


def at(minutes: float) -> datetime:
    """A time `minutes` after START."""
    return START + timedelta(minutes=minutes)


@dataclass
class Span:
    started_at: datetime
    ended_at: datetime | None = None


@pytest.mark.parametrize(
    ("estimate_min", "expected"),
    [(1, 0), (29, 0), (30, 1), (59, 1), (60, 2), (90, 3), (600, 20)],
)
def test_break_budget(estimate_min, expected):
    assert timer.break_budget(estimate_min) == expected


def test_breaks_left_never_goes_negative():
    assert timer.breaks_left(60, 0) == 2
    assert timer.breaks_left(60, 2) == 0
    assert timer.breaks_left(60, 3) == 0


def test_remaining_counts_down_with_the_clock():
    elapsed = timer.focus_elapsed_ms(START, None, 0, None, [], now=at(10))
    assert elapsed == 10 * 60_000
    assert timer.remaining_ms(50, elapsed) == 40 * 60_000


def test_finished_pause_is_subtracted():
    # Started at 9:00, paused for 4 minutes in total, now 9:10 -> 6 min of focus.
    elapsed = timer.focus_elapsed_ms(START, None, 4 * 60_000, None, [], now=at(10))
    assert elapsed == 6 * 60_000


def test_current_pause_freezes_the_clock():
    # Paused at 9:10. At 9:30 focus time is still 10 minutes.
    elapsed = timer.focus_elapsed_ms(START, None, 0, at(10), [], now=at(30))
    assert elapsed == 10 * 60_000


def test_breaks_are_subtracted_including_a_running_one():
    breaks = [Span(at(10), at(15)), Span(at(20))]  # one done, one still going
    elapsed = timer.focus_elapsed_ms(START, None, 0, None, breaks, now=at(22))
    # 22 min wall clock - 5 min first break - 2 min of the running break.
    assert elapsed == 15 * 60_000


def test_finished_session_uses_its_end_time():
    elapsed = timer.focus_elapsed_ms(START, at(25), 0, None, [], now=at(500))
    assert elapsed == 25 * 60_000


def test_overtime_is_negative():
    elapsed = timer.focus_elapsed_ms(START, None, 0, None, [], now=at(35))
    assert timer.remaining_ms(30, elapsed) == -5 * 60_000


def test_break_countdown_and_overrun():
    assert timer.break_remaining_ms(at(0), now=at(2)) == 3 * 60_000
    # A break that runs 7 minutes is 2 minutes over.
    assert timer.break_remaining_ms(at(0), now=at(7)) == -2 * 60_000


def test_long_break_still_stops_the_focus_clock():
    # The extra 2 minutes of an overrun break are not counted as focus time.
    breaks = [Span(at(10), at(17))]
    elapsed = timer.focus_elapsed_ms(START, None, 0, None, breaks, now=at(20))
    assert elapsed == 13 * 60_000


def test_session_state():
    assert timer.session_state(None, None, []) == "running"
    assert timer.session_state(None, at(1), []) == "paused"
    assert timer.session_state(None, None, [Span(at(1))]) == "on_break"
    assert timer.session_state(None, None, [Span(at(1), at(6))]) == "running"
    assert timer.session_state(at(9), None, []) == "finished"
