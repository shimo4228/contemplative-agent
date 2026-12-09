#!/usr/bin/env python3
"""``pipeline/instrument-logs/skill-selection-weekly.jsonl``: the skill-selection log as one count row per week (P2-05.3).

stdlib only; run as ``python3 -I scripts/skill_selection_weekly_projection.py``
from the sync export stage (``sync-research-data.sh``), after the rsync, beside
``gate_projection.py``. ``logs/`` is never published (ADR-0010), so
``logs/skill-selection-YYYY-MM-DD.jsonl`` (written by
``core/skill_selection.py``, ADR-0076 / ADR-0081) reaches the public data repo
only through this projection, and only as weekly counts -- no selection row is
copied.

Rows counted: selection rows only -- ``kind`` is ``selection``, or the row has
no ``kind`` (the format before RFC-0028; ``core/selection_window.py`` reads it
the same way). ``kind: publish`` rows and any other kind are not counted.

Weeks: Saturday to Friday by the UTC date in the log file name (the writer's
clock; the same rule as ``core/selection_window.py``), named by the Friday --
the same Saturday-to-Friday shape and Friday name as the weekly chain
(``scripts/weekly-pipeline.sh``) and its per-week file names
(``pipeline/<instrument>/<name>-<Friday>.json``). The weekly chain works on JST
dates, so the two windows are offset by 9 hours. A week is written once the log
has a later date than its Friday; rows appended to that Friday's file after
that can still change the week's row.

Columns, one row per week, and only these:

* ``week_end`` -- the week's Friday, ``YYYY-MM-DD``.
* ``selection_rows`` -- the number of selection rows in the week (every
  verdict, fail-open ones included).
* ``top_selected`` -- the 10 skills chosen in the most rows, as
  ``{"skill": name, "count": rows}``, by count then name. A name counts only
  where the row's own ``catalog_names`` holds it, so a name outside the
  catalog never reaches the output.
* ``catalog_count`` -- the number of distinct names across the week's
  ``catalog_names`` (the catalog can change within a week, at the Saturday
  gate).
* ``never_selected_count`` -- how many of those names were chosen in no row of
  the week.

Never copied: ``rejected_names``, the ``catalog_names`` lists themselves,
``comment_id``, ``session_id``, ``selection_id``, ``run_id``, ``prompt_*``,
``output_*`` and every other key of the log. The skill names in
``top_selected`` are catalog names, which the public ``skills/`` and
``snapshots/`` already carry.

Output: one row per complete week, by ``week_end``, keys sorted, written
through a temp file. The same files give the same bytes, so a sync with no
completed week leaves no diff. A line that is not a JSON object is skipped and
counted on stderr (never silently); a file whose name is not
``skill-selection-YYYY-MM-DD.jsonl`` is not read. A directory with no such file
is a skip that writes nothing. The line printed on success is the export
stage's one-line log.

Consumption plan (ADR-0101): (a) the owner drawing the paper's figures
(monthly, at P2-05.5) and the data repo README's reader, who reads the store
size beside the selection distribution; (b) exploratory -- the 2027-Q1 review
decides whether to continue (can the store size and the selection distribution
be read on one page); (c) retire the stage when the insight / skill store's
entrance stops (RFC-0042 review-when, D-P0-01-1 B) or D-P2-05-1 stops allowing
the projection route (what was published stays).

Usage:
    skill_selection_weekly_projection.py --log-dir logs/ --out skill-selection-weekly.jsonl
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

TOP_N = 10
COLUMNS = ("week_end", "selection_rows", "top_selected", "catalog_count", "never_selected_count")
_FRIDAY = 4  # date.weekday()
_FILE_NAME = re.compile(r"^skill-selection-(\d{4}-\d{2}-\d{2})\.jsonl$")
_SELECTION_KIND = "selection"


@dataclass
class _Week:
    """Module-private accumulator, folded into one output row by ``_row``."""

    rows: int = 0
    chosen: Counter[str] = field(default_factory=Counter)
    catalog: set[str] = field(default_factory=set)


def week_end(day: date) -> date:
    """The Friday that closes ``day``'s Saturday-to-Friday week."""
    return day + timedelta(days=(_FRIDAY - day.weekday()) % 7)


def _names(raw: object) -> set[str]:
    return {name for name in raw if isinstance(name, str)} if isinstance(raw, list) else set()


def _is_selection(rec: dict[str, Any]) -> bool:
    return rec.get("kind", _SELECTION_KIND) == _SELECTION_KIND


def _add(week: _Week, rec: dict[str, Any]) -> None:
    catalog = _names(rec.get("catalog_names"))
    week.rows += 1
    week.catalog |= catalog
    for name in _names(rec.get("selected")):
        if name in catalog:  # the guard that keeps names outside the catalog out of the top 10
            week.chosen[name] += 1


def _row(end: date, week: _Week) -> dict[str, Any]:
    ranked = sorted(week.chosen.items(), key=lambda item: (-item[1], item[0]))
    row: dict[str, Any] = {
        "week_end": end.isoformat(),
        "selection_rows": week.rows,
        "top_selected": [{"skill": name, "count": n} for name, n in ranked[:TOP_N]],
        "catalog_count": len(week.catalog),
        "never_selected_count": len(week.catalog - set(week.chosen)),
    }
    return row


def _day_files(log_dir: Path) -> list[tuple[date, Path]]:
    found: list[tuple[date, Path]] = []
    for path in log_dir.glob("skill-selection-*.jsonl"):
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
        print(
            f"skill-selection-projection: skipped (no skill-selection-*.jsonl in {args.log_dir.name})"
        )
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
            if _is_selection(rec):
                _add(week, rec)
    if malformed:
        print(
            f"skill-selection-projection: skipped {malformed} malformed line(s)",
            file=sys.stderr,
        )
    out = [
        json.dumps(_row(end, weeks[end]), ensure_ascii=False, sort_keys=True, allow_nan=False)
        for end in sorted(weeks)
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_name(args.out.name + ".tmp")
    tmp.write_text("".join(r + "\n" for r in out), encoding="utf-8")
    tmp.replace(args.out)
    print(f"skill-selection-projection: weeks={len(out)} malformed={malformed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
