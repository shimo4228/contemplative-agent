#!/usr/bin/env python3
"""``pipeline/instrument-logs/relevance-weekly.jsonl``: the relevance-gate log as one count row per week (P2-05.3).

stdlib only; run as ``python3 -I scripts/relevance_weekly_projection.py`` from
the sync export stage (``sync-research-data.sh``), after the rsync, beside
``skill_selection_weekly_projection.py``. ``logs/`` is never published
(ADR-0010), so ``logs/relevance-YYYY-MM-DD.jsonl`` (written by
``adapters/moltbook/relevance_gate.py::_write_row``, RFC-0046 / ADR-0113)
reaches the public data repo only through this projection, and only as weekly
counts -- no row, post id or body is copied.

Weeks: Saturday to Friday by the UTC date in the log file name (the writer's
clock), named by the Friday -- the same rule as
``skill_selection_weekly_projection.py``. The weekly chain works on JST dates,
so the two windows are offset by 9 hours. A week is written once the log has a
later date than its Friday; rows appended to that Friday's file after that can
still change the week's row.

Columns, one row per week, and only these:

* ``week_end`` -- the week's Friday, ``YYYY-MM-DD``.
* ``rows`` -- the number of rows (JSON objects) in the week's files.
* ``by_source`` -- rows per caller, from the row's ``source``: ``feed``,
  ``seed`` or ``reply`` (``relevance_gate.SOURCES``). A row without
  ``source`` is a ``feed`` row (written before seed selection moved to the
  gate on 2026-10-09; the writer's own reading of the absence). Any other
  value is ``other``.
* ``by_verdict`` -- rows per "was the question answered" x "did the gate let
  the post through", as ``<answered>_<gate>``. ``<answered>`` folds
  ``decision_reason``: ``answered`` stays ``answered``; every other value
  (``unconfigured``, ``backend_exception``, ``circuit_open``, ... -- reason
  codes, but the set is open) and a missing key fold to ``not_answered``, so
  no reason string reaches the output. ``<gate>`` folds ``enforce_gate``:
  ``true`` is ``pass``, ``false`` is ``block``, and null, a missing key or
  any other value is ``no_verdict`` -- the gate failed closed
  (``gate_source: fail_closed``) or the row predates enforcement (the shadow
  rows before 2026-10-07 carry ``gate_source: live`` with a null
  ``enforce_gate``, the earliest carry no ``enforce_gate`` at all). Only the
  combinations that occur in the week are keys.
* ``p_top_bands`` -- rows per band of ``decision_p_top`` (P(directly
  on-topic)). The five bands are ``relevance_label_set.P_TOP_STRATA``,
  copied here because ``python3 -I`` cannot import a sibling script (a test
  pins the copy): ``p0_lt0.05`` [-inf, 0.05), ``p1_0.05-0.2`` [0.05, 0.2),
  ``p2_0.2-0.3`` [0.2, 0.3), ``p3_0.3-0.7`` [0.3, 0.7), ``p4_ge0.7``
  [0.7, inf). Each band includes its lower edge and excludes its upper edge,
  so a P(top) of exactly 0.3 -- the gate's cut, ``p_top >= threshold`` --
  falls in ``p3_0.3-0.7`` beside the posts the gate passes. All five keys are
  always present. A row whose ``decision_p_top`` is missing, null, a boolean,
  not a number or not finite (the decision was not answered) is in no band:
  ``rows`` minus the sum of the bands is that count.

Never copied: ``post_id``, ``content_*`` (the b64 body and its sha256 /
bytes / encoding / truncated companions), ``session_id``, ``run_id``, ``ts``,
``decision_p`` / ``decision_p_top`` / ``decision_expected_level`` themselves,
``decision_reason`` and ``enforce_reason`` strings, ``decision_backend``,
``decision_model``, ``decision_latency_ms``, ``enforce_threshold``,
``gate_source``, ``domain_source``, the pre-2026-10-07 ``live_*`` /
``threshold_applied`` / ``author_known`` -- and every key not listed above,
so a field added to the log later stays private until it is listed here.

Output: one row per complete week, by ``week_end``, keys sorted, written
through a temp file. The same files give the same bytes, so a sync with no
completed week leaves no diff. A line that is not a JSON object is skipped and
counted on stderr (never silently); a file whose name is not
``relevance-YYYY-MM-DD.jsonl`` is not read. A directory with no such file is a
skip that writes nothing. The line printed on success is the export stage's
one-line log.

Consumption plan (ADR-0101): (a) the owner drawing the paper's figures
(monthly, at P2-05.5) and public readers of the data repo, who read how often
the gate passes and where P(top) sits beside the comment counts; (b)
exploratory -- the 2027-Q1 review decides whether to continue; (c) retire the
stage when the relevance gate is removed or D-P2-05-1 stops allowing the
projection route (what was published stays).

Usage:
    relevance_weekly_projection.py --log-dir logs/ --out relevance-weekly.jsonl
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

COLUMNS = ("week_end", "rows", "by_source", "by_verdict", "p_top_bands")
# Copy of relevance_label_set.P_TOP_STRATA (tests/test_instrument_log_weekly_counts.py pins it).
P_TOP_BANDS: tuple[tuple[str, float, float], ...] = (
    ("p0_lt0.05", -math.inf, 0.05),
    ("p1_0.05-0.2", 0.05, 0.2),
    ("p2_0.2-0.3", 0.2, 0.3),
    ("p3_0.3-0.7", 0.3, 0.7),
    ("p4_ge0.7", 0.7, math.inf),
)
SOURCES = ("feed", "seed", "reply")
_SOURCE_ABSENT = "feed"  # rows before the field existed (relevance_gate.py, SOURCES)
_ANSWERED = "answered"
_FRIDAY = 4  # date.weekday()
_FILE_NAME = re.compile(r"^relevance-(\d{4}-\d{2}-\d{2})\.jsonl$")


@dataclass
class _Week:
    """Module-private accumulator, folded into one output row by ``_row``."""

    rows: int = 0
    by_source: Counter[str] = field(default_factory=Counter)
    by_verdict: Counter[str] = field(default_factory=Counter)
    bands: Counter[str] = field(default_factory=Counter)


def week_end(day: date) -> date:
    """The Friday that closes ``day``'s Saturday-to-Friday week."""
    return day + timedelta(days=(_FRIDAY - day.weekday()) % 7)


def source_of(rec: dict[str, Any]) -> str:
    if "source" not in rec:
        return _SOURCE_ABSENT
    value = rec["source"]
    return value if isinstance(value, str) and value in SOURCES else "other"


def verdict_of(rec: dict[str, Any]) -> str:
    answered = "answered" if rec.get("decision_reason") == _ANSWERED else "not_answered"
    gate = rec.get("enforce_gate")
    if gate is True:
        verdict = "pass"
    elif gate is False:
        verdict = "block"
    else:
        verdict = "no_verdict"
    return f"{answered}_{verdict}"


def band_of(value: object) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    for name, low, high in P_TOP_BANDS:
        if low <= value < high:
            return name
    return None  # unreachable: the bands cover the finite line


def _add(week: _Week, rec: dict[str, Any]) -> None:
    week.rows += 1
    week.by_source[source_of(rec)] += 1
    week.by_verdict[verdict_of(rec)] += 1
    band = band_of(rec.get("decision_p_top"))
    if band is not None:
        week.bands[band] += 1


def _row(end: date, week: _Week) -> dict[str, Any]:
    return {
        "week_end": end.isoformat(),
        "rows": week.rows,
        "by_source": dict(week.by_source),
        "by_verdict": dict(week.by_verdict),
        "p_top_bands": {name: week.bands[name] for name, _lo, _hi in P_TOP_BANDS},
    }


def _day_files(log_dir: Path) -> list[tuple[date, Path]]:
    found: list[tuple[date, Path]] = []
    for path in log_dir.glob("relevance-*.jsonl"):
        match = _FILE_NAME.match(path.name)
        if not match or not path.is_file():
            continue
        try:
            day = date.fromisoformat(match.group(1))
        except ValueError:
            continue
        found.append((day, path))
    return sorted(found)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--log-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    days = _day_files(args.log_dir) if args.log_dir.is_dir() else []
    if not days:
        print(f"relevance-projection: skipped (no relevance-*.jsonl in {args.log_dir.name})")
        return 0
    last_day = days[-1][0]
    weeks: dict[date, _Week] = {}
    malformed = 0
    for day, path in days:
        end = week_end(day)
        if end >= last_day:
            continue  # the week is still being written
        week = weeks.setdefault(end, _Week())
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                malformed += 1
                continue
            if not isinstance(rec, dict):
                malformed += 1
                continue
            _add(week, rec)
    if malformed:
        print(f"relevance-projection: skipped {malformed} malformed line(s)", file=sys.stderr)
    out = [
        json.dumps(_row(end, weeks[end]), ensure_ascii=False, sort_keys=True, allow_nan=False)
        for end in sorted(weeks)
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_name(args.out.name + ".tmp")
    tmp.write_text("".join(r + "\n" for r in out), encoding="utf-8")
    tmp.replace(args.out)
    print(f"relevance-projection: weeks={len(out)} malformed={malformed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
