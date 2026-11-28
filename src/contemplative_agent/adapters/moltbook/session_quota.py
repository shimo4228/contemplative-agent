"""The session's share of the day's engagement target (RFC-0075 部品 3, S60).

One number per session, planned once at its start (``Agent.run_session``):

    quota = ceil((DAILY_ENGAGEMENT_TARGET - issued) / sessions_left), and 0 when
    nothing is left of the target.

* ``issued`` — the comments and replies already posted in the day the
  scheduler's daily cap counts (``Scheduler.daily_window``: a rolling 24 h
  window that opens on the first check after the last one closed). One day
  boundary for both, so the target and the cap never disagree about what
  "today" is.
* ``sessions_left`` — the scheduled sessions left in that day, this one
  included: launchd starts one at every ``SCHEDULED_SESSION_INTERVAL_HOURS``
  from local midnight (JST 0 / 6 / 12 / 18). A later session counts when its
  midpoint falls inside the day. When the day closes before this session's
  own midpoint, the session counts in the next day instead (``next_window``):
  its first minutes are the stub of the old window, and planning it against
  that stub would leave one session in five silent.

The session spends the quota in its own order — replies, then the feed — and
a candidate the quota stops is recorded ``not_reached_session_quota`` in
``reply-order`` / ``feed-order``. The plan itself goes on the session-end
episode (``session_quota``), so "why did this session stop at N" is answered
offline. The daily cap (``RateLimits.comments_per_day``) and the relevance
threshold are untouched.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from .config import DAILY_ENGAGEMENT_TARGET, SCHEDULED_SESSION_INTERVAL_HOURS

_DAY = timedelta(days=1)


@dataclass(frozen=True)
class SessionQuota:
    """One session's plan: the day's target, what the day already used, the share.

    ``issued`` is the count the share was computed from: 0 when no window was
    live, or when this session counts in the next day (``next_window``).
    """

    target: int
    issued: int
    sessions_left: int
    quota: int
    next_window: bool

    def as_record(self) -> dict[str, int | bool]:
        return {
            "target": self.target,
            "issued": self.issued,
            "sessions_left": self.sessions_left,
            "quota": self.quota,
            "next_window": self.next_window,
        }


def session_quota(target: int, issued: int, sessions_left: int) -> int:
    """ceil((target - issued) / sessions_left); 0 when the target is used up."""
    if sessions_left < 1:
        raise ValueError(f"sessions_left must be at least 1 (this session), got {sessions_left}")
    left = target - issued
    if left <= 0:
        return 0
    return math.ceil(left / sessions_left)


def scheduled_starts(after: datetime, before: datetime, interval_hours: int) -> list[datetime]:
    """The scheduled session starts strictly between *after* and *before*.

    Starts are local wall-clock hours (0, interval, 2 * interval, ...) in
    *after*'s time zone, which is the zone launchd reads its ``Hour`` keys in.
    """
    if after.tzinfo is None:
        raise ValueError("after must be timezone-aware")
    starts: list[datetime] = []
    day = after.date()
    while True:
        for hour in range(0, 24, interval_hours):
            start = datetime.combine(day, time(hour), tzinfo=after.tzinfo)
            if start >= before:
                return starts
            if start > after:
                starts.append(start)
        day += timedelta(days=1)


def plan_session_quota(
    *,
    now: datetime,
    issued: int,
    window_end: datetime | None,
    session_minutes: int,
    target: int = DAILY_ENGAGEMENT_TARGET,
    interval_hours: int = SCHEDULED_SESSION_INTERVAL_HOURS,
) -> SessionQuota:
    """This session's share of what is left of the day (module docstring).

    *issued* and *window_end* are ``Scheduler.daily_window``'s reading
    (*window_end* None: no live window, the next check opens one now). Later
    sessions are assumed to run as long as this one.
    """
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    half = timedelta(minutes=session_minutes) / 2
    next_window = False
    if window_end is None:
        issued, window_end = 0, now + _DAY
    elif now + half >= window_end:
        # May overshoot the old day by the few comments made before it closes.
        issued, window_end, next_window = 0, window_end + _DAY, True
    later = [
        start
        for start in scheduled_starts(now, window_end, interval_hours)
        if start + half < window_end
    ]
    sessions_left = 1 + len(later)
    return SessionQuota(
        target=target,
        issued=issued,
        sessions_left=sessions_left,
        quota=session_quota(target, issued, sessions_left),
        next_window=next_window,
    )
