#!/usr/bin/env python3
"""``pipeline/instrument-logs/comment-outcomes-weekly.jsonl``: our comments' outcomes as one count row per week (P2-05.3).

stdlib only; run as ``python3 -I scripts/comment_outcomes_weekly_projection.py``
from the sync export stage (``sync-research-data.sh``), after the rsync, beside
``skill_selection_weekly_projection.py``. ``logs/`` is never published
(ADR-0010), so ``logs/comment-outcomes.jsonl`` (written by
``core/comment_outcomes.py::record_comment_outcomes``, RFC-0028 / ADR-0106)
reaches the public data repo only through this projection, and only as weekly
counts -- no row, comment id or reply body is copied.

The outcome of one comment is decided the way the reading decides it
(``core/comment_outcomes.py::read_comment_outcomes``, whose per-skill rates
``scripts/comment_outcome_separation.py`` tests):

* Only ``kind: comment_state`` rows are read. ``kind: reply`` rows (the b64
  reply bodies) are skipped without being looked into, and so is any other
  kind.
* A comment is one outcome however many state rows it has: the state rows are
  a change log, and the latest row of a comment id in file order is its
  outcome.
* The outcome is ``replied`` when that row's ``has_reply`` is truthy
  (``bool(has_reply)``, as the reading does; the writer sets it to
  ``reply_count > 0``, which already leaves out our own continuations) and
  ``no_reply`` otherwise.

Which comments are counted differs from the reading. The reading starts from
the ``publish`` rows of the skill-selection log: it counts only comments that
have a publish row joined to a selection, drops comments published fewer than
``min_age_days`` (2) days before its window ends, and assigns each comment to
the week it was published. This projection reads only
``comment-outcomes.jsonl``, so it counts every comment with a state row --
with or without a publish row, however young -- and assigns it by when the
recorder first saw it (below). Its counts are therefore not the reading's
``observed_publishes`` and the two do not add up to each other.

Weeks: Saturday to Friday, named by the Friday, like the other instrument-log
projections -- but by the UTC date of the row's ``ts``, not of a file name
(the log is one file). A comment belongs to the week of its earliest state row
by ``ts`` (when the recorder first saw it, the closest this log comes to the
publish day; compared as UTC instants, whatever the file order), and is
counted there with its latest state in file order, so a comment that draws a
reply later moves from ``no_reply`` to ``replied`` inside its first week's row:
a closed week's row can still change while replies arrive. A week is written
once the log has a row with a later UTC date than its Friday (any kind counts
for that date). A ``ts`` without an offset is read as UTC.

Columns, one row per week, and only these:

* ``week_end`` -- the week's Friday, ``YYYY-MM-DD``.
* ``by_outcome`` -- ``{"no_reply": n, "replied": n}``: the comments first
  seen that week, by their latest outcome. Both keys are always present.

Never copied: ``comment_id``, ``post_id``, ``reply_id``, ``reply_body_*``
(the b64 body and its sha256 / bytes / encoding / truncated companions),
``session_id``, ``run_id``, ``dedupe_key``, ``ts``, ``upvotes``,
``reply_count``, ``max_depth``, ``depth``, ``by_self`` -- and every key not
listed above.

Output: one row per complete week, by ``week_end``, keys sorted, written
through a temp file. The same log gives the same bytes. A line that is not a
JSON object, and a ``comment_state`` row without a string ``comment_id`` or a
parseable string ``ts``, is skipped and counted on stderr (never silently). A
missing log is a skip that writes nothing. The line printed on success is the
export stage's one-line log.

Consumption plan (ADR-0101): (a) the owner drawing the paper's figures
(monthly, at P2-05.5) and public readers of the data repo, who read the reply
rate beside the gate's pass counts; (b) exploratory -- the 2027-Q1 review
decides whether to continue; (c) retire the stage with the comment-outcomes
instrument (ADR-0106's exit) or when D-P2-05-1 stops allowing the projection
route (what was published stays).

Usage:
    comment_outcomes_weekly_projection.py --log comment-outcomes.jsonl --out comment-outcomes-weekly.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

COLUMNS = ("week_end", "by_outcome")
OUTCOMES = ("no_reply", "replied")
_KIND_STATE = "comment_state"
_FRIDAY = 4  # date.weekday()


def week_end(day: date) -> date:
    """The Friday that closes ``day``'s Saturday-to-Friday week."""
    return day + timedelta(days=(_FRIDAY - day.weekday()) % 7)


def utc_moment(ts: object) -> datetime | None:
    """An ISO 8601 ``ts`` as an aware UTC instant; naive is UTC. None when unparseable."""
    if not isinstance(ts, str):
        return None
    try:
        moment = datetime.fromisoformat(ts)
    except ValueError:
        return None
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def utc_day(ts: object) -> date | None:
    """The UTC date of an ISO 8601 ``ts``; naive is UTC. None when unparseable."""
    moment = utc_moment(ts)
    return moment.date() if moment is not None else None


def outcome_of(rec: dict[str, Any]) -> str:
    return "replied" if bool(rec.get("has_reply")) else "no_reply"


@dataclass
class _Scan:
    """Module-private accumulator over the log, folded into weeks by ``_weeks``."""

    first_seen: dict[str, datetime] = field(default_factory=dict)
    latest: dict[str, str] = field(default_factory=dict)
    last_day: date | None = None
    malformed: int = 0


def _records(lines: list[str], scan: _Scan) -> Iterator[dict[str, Any]]:
    """The JSON-object lines; every other non-blank line is counted in ``scan.malformed``."""
    for line in lines:
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            scan.malformed += 1
            continue
        if not isinstance(rec, dict):
            scan.malformed += 1
            continue
        yield rec


def _scan(lines: list[str]) -> _Scan:
    scan = _Scan()
    for rec in _records(lines, scan):
        moment = utc_moment(rec.get("ts"))
        day = moment.date() if moment is not None else None
        if day is not None and (scan.last_day is None or day > scan.last_day):
            scan.last_day = day
        if rec.get("kind") != _KIND_STATE:
            continue
        comment_id = rec.get("comment_id")
        if not isinstance(comment_id, str) or not comment_id or moment is None:
            scan.malformed += 1
            continue
        seen = scan.first_seen.get(comment_id)
        if seen is None or moment < seen:
            scan.first_seen[comment_id] = moment  # the earliest ts, not the first line
        scan.latest[comment_id] = outcome_of(rec)  # later row in file order wins, as the reading
    return scan


def _weeks(scan: _Scan) -> dict[date, dict[str, int]]:
    weeks: dict[date, dict[str, int]] = {}
    for comment_id, moment in scan.first_seen.items():
        end = week_end(moment.date())
        if scan.last_day is None or end >= scan.last_day:
            continue  # the week is still being written
        counts = weeks.setdefault(end, dict.fromkeys(OUTCOMES, 0))
        counts[scan.latest[comment_id]] += 1
    return weeks


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    if not args.log.is_file():
        print(f"comment-outcomes-projection: skipped ({args.log.name} not found)")
        return 0
    scan = _scan(args.log.read_text(encoding="utf-8", errors="replace").splitlines())
    malformed = scan.malformed
    if malformed:
        print(
            f"comment-outcomes-projection: skipped {malformed} malformed line(s)", file=sys.stderr
        )
    weeks = _weeks(scan)
    out = [
        json.dumps(
            {"week_end": end.isoformat(), "by_outcome": weeks[end]},
            ensure_ascii=False,
            sort_keys=True,
        )
        for end in sorted(weeks)
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_name(args.out.name + ".tmp")
    tmp.write_text("".join(r + "\n" for r in out), encoding="utf-8")
    tmp.replace(args.out)
    print(f"comment-outcomes-projection: weeks={len(out)} malformed={malformed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
