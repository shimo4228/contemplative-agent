#!/usr/bin/env python3
"""``skills/INDEX.md`` and ``pipeline/skills-index.json`` for the public data repo (P2-05.8).

stdlib only; run as ``python3 -I scripts/skills_index.py`` from the sync export
stage (``sync-research-data.sh``), after the rsync. ``skills/`` and ``pipeline/``
are rsync ``--delete`` mirrors of ``MOLTBOOK_HOME``, so the two files are
regenerated on every sync rather than placed by hand.

One row per live skill (``skills/*.md`` in the public copy) and one per retired
skill (``MOLTBOOK_HOME/skills/.archive/*.md``, private). Columns for a live row:
stem, ``name:``, origin (frontmatter), adopted_at and source (the earliest
adopting row of ``logs/audit.jsonl`` for that file name: ``direct`` or
``stage-adopted*``; null with ``adopted_at_reason: no_audit_row`` when there is
none), status ``live``. A retired row carries only the name, the date of the
archiving audit row (null when unknown) and ``superseded_by`` — the retired text
itself stays private (ADR-0097 D5). Audit rows are read for ``ts``, ``source``
and the file's basename only; ``reason`` and every other body-like field is never
read into a row.

``generated_by`` is the frontmatter field adopt stamps (the served generation
model, P3-05.8); skills adopted before the stamp carry null.

``selected_90d`` (live rows only; ``--log-dir``) is how many skill-selection
rows chose the skill in the 90 days that end on the newest UTC date among the
``logs/skill-selection-YYYY-MM-DD.jsonl`` file names -- that day and the 89
before it, by file-name date, the same day rule as
``skill_selection_weekly_projection.py``. The window ends on the log's newest
day, not on the day the script runs, so the same files give the same bytes.
Counted as that projection counts: selection rows only (``kind: selection`` or
no ``kind``; ``publish`` rows are not counted), and a chosen name counts only
where the row's own ``catalog_names`` holds it, so a name outside the catalog
is never counted. A skill row is matched by its ``name:`` (the stem when it
has none -- the name the selection catalog shows, ``skill_theme``). A live
skill no row chose is 0. Without ``--log-dir``, or with no such file, the
column is null and ``selected_90d_window`` is null; otherwise
``selected_90d_window`` in the JSON (and the Markdown's opening paragraph)
names the window's first and last day. A line of those files that is not a
JSON object is skipped and counted on stderr. Only the counts leave: no
selection row, comment / session id or rejected name is copied.

``--out-names`` writes ``pipeline/skill-names.json`` (P3-05.9): the stem <->
``name:`` map, one row per live and retired skill, plus ``by_name`` (``name:`` ->
stems) so a ``dormant`` name in ``pipeline/never-selected/*.json`` resolves to a
file under ``skills/``. Neither ``name:`` nor any file name is rewritten:
``name:`` is the enum the selection LLM reads.

Self-check: the row count must equal ``skills/*.md`` + retired files; a mismatch
prints ERROR and exits 1. The line printed on success is the one-line log of the
export stage.

Consumption plan (ADR-0101): (a) the public reader, and the owner drawing the
monthly ledger; (b) one judgement — can a skill's provenance and record be read
off one line; the 2027-Q1 review only adds or drops columns; (c) retire at the
final sync of P4-02, or when the store stops accepting entries (RFC-0042
review-when / D-P0-01-1 B).

Usage:
    skills_index.py --skills DIR --out-md INDEX.md --out-json skills-index.json
        [--archive DIR] [--audit audit.jsonl] [--out-names skill-names.json]
        [--log-dir logs/]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

_ADOPT_SOURCES_PREFIX = ("stage-adopted",)
_ADOPT_SOURCES_EXACT = ("direct",)
_RETIRE_SOURCES_PREFIX = ("direct-archive", "direct-remove", "direct-purge", "stage-archived")
SELECTED_WINDOW_DAYS = 90
_SELECTION_FILE = re.compile(r"^skill-selection-(\d{4}-\d{2}-\d{2})\.jsonl$")
_SELECTION_KIND = "selection"


@dataclass(frozen=True)
class SelectionCounts:
    """``selected_90d`` per skill name over one window, and the window itself."""

    counts: dict[str, int]
    first_day: date
    last_day: date
    malformed: int


def _names(raw: object) -> set[str]:
    return {name for name in raw if isinstance(name, str)} if isinstance(raw, list) else set()


def _selection_days(log_dir: Path) -> list[tuple[date, Path]]:
    days: list[tuple[date, Path]] = []
    for path in log_dir.glob("skill-selection-*.jsonl"):
        match = _SELECTION_FILE.match(path.name)
        if not match or not path.is_file():
            continue
        try:
            days.append((date.fromisoformat(match.group(1)), path))
        except ValueError:
            continue
    return sorted(days)


def _json_objects(path: Path) -> tuple[list[dict[str, Any]], int]:
    """The file's JSON-object lines, and how many non-blank lines were not one."""
    rows: list[dict[str, Any]] = []
    malformed = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            malformed += 1
            continue
        if isinstance(rec, dict):
            rows.append(rec)
        else:
            malformed += 1
    return rows, malformed


def selection_counts(log_dir: Path | None) -> SelectionCounts | None:
    """Rows choosing each name in the 90 days ending on the log's newest day; None without files."""
    days = _selection_days(log_dir) if log_dir is not None and log_dir.is_dir() else []
    if not days:
        return None
    last_day = days[-1][0]
    first_day = last_day - timedelta(days=SELECTED_WINDOW_DAYS - 1)
    chosen: Counter[str] = Counter()
    malformed = 0
    for day, path in days:
        if day < first_day:
            continue
        rows, bad = _json_objects(path)
        malformed += bad
        for rec in rows:
            if rec.get("kind", _SELECTION_KIND) != _SELECTION_KIND:
                continue
            catalog = _names(rec.get("catalog_names"))
            for name in _names(rec.get("selected")) & catalog:
                chosen[name] += 1
    return SelectionCounts(dict(chosen), first_day, last_day, malformed)


def frontmatter(text: str) -> dict[str, str]:
    """Top-level ``key: value`` lines of a leading ``---`` block; values unquoted."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if ":" not in line or line[:1] in (" ", "\t", "-"):
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        out[key.strip()] = value
    return out


def _skill_files(skills: Path) -> list[Path]:
    """``*.md`` of the live dir, minus the index this script writes into it."""
    return [f for f in sorted(skills.glob("*.md")) if f.name != "INDEX.md"]


def _audit_rows(path: Path | None) -> list[dict[str, str]]:
    """``{base, ts, source}`` for approved rows — nothing else is kept."""
    if path is None or not path.is_file():
        return []
    rows: list[dict[str, str]] = []
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if not isinstance(rec, dict) or rec.get("decision") != "approved":
                continue
            p, ts, src = rec.get("path"), rec.get("ts"), rec.get("source")
            if isinstance(p, str) and isinstance(ts, str) and isinstance(src, str):
                rows.append(
                    {"base": p.replace("\\", "/").rsplit("/", 1)[-1], "ts": ts, "source": src}
                )
    return rows


def _is_adoption(source: str) -> bool:
    return source in _ADOPT_SOURCES_EXACT or source.startswith(_ADOPT_SOURCES_PREFIX)


def _is_retirement(source: str) -> bool:
    return source.startswith(_RETIRE_SOURCES_PREFIX)


def build(
    skills: Path,
    archive: Path | None,
    audit: Path | None,
    selections: SelectionCounts | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    audit_rows = _audit_rows(audit)
    live: list[dict[str, Any]] = []
    for f in _skill_files(skills):
        fm = frontmatter(f.read_text(encoding="utf-8", errors="replace"))
        mine = sorted(
            (r for r in audit_rows if r["base"] == f.name and _is_adoption(r["source"])),
            key=lambda r: r["ts"],
        )
        row: dict[str, Any] = {
            "stem": f.stem,
            "name": fm.get("name"),
            "origin": fm.get("origin"),
            "adopted_at": mine[0]["ts"] if mine else None,
            "source": mine[0]["source"] if mine else None,
            "generated_by": fm.get("generated_by") or None,
            "selected_90d": (
                selections.counts.get(fm.get("name") or f.stem, 0)
                if selections is not None
                else None
            ),
            "status": "live",
        }
        if not mine:
            row["adopted_at_reason"] = "no_audit_row"
        live.append(row)
    retired: list[dict[str, Any]] = []
    if archive is not None and archive.is_dir():
        for f in sorted(archive.glob("*.md")):
            fm = frontmatter(f.read_text(encoding="utf-8", errors="replace"))
            mine = sorted(
                (r for r in audit_rows if r["base"] == f.name and _is_retirement(r["source"])),
                key=lambda r: r["ts"],
            )
            retired.append(
                {
                    "stem": f.stem,
                    "name": fm.get("name"),
                    "status": "archived",
                    "retired_at": mine[-1]["ts"] if mine else None,
                    "superseded_by": fm.get("superseded_by"),
                }
            )
    return live, retired


def _cell(value: object) -> str:
    if value is None:
        return ""
    return str(value).replace("|", "\\|").replace("\n", " ")


def _window_sentence(selections: SelectionCounts | None) -> str:
    if selections is None:
        return " `selected_90d` is not recorded (no skill-selection log)."
    return (
        f" `selected_90d` = skill-selection rows that chose the skill, "
        f"{selections.first_day.isoformat()} to {selections.last_day.isoformat()} "
        f"(UTC log dates, the {SELECTED_WINDOW_DAYS} days ending on the log's newest day)."
    )


def render_markdown(
    live: list[dict[str, Any]],
    retired: list[dict[str, Any]],
    selections: SelectionCounts | None = None,
) -> str:
    live_cols = ("stem", "name", "origin", "adopted_at", "source", "selected_90d", "status")
    out = [
        "# Skills index",
        "",
        "Generated by `scripts/skills_index.py` on every sync; do not edit. "
        "One row per live skill, then one per retired skill (name and date only; "
        "the retired text is not published). Empty cell = not recorded."
        + _window_sentence(selections),
        "",
        f"## Live ({len(live)})",
        "",
        "| " + " | ".join(live_cols) + " |",
        "|" + "---|" * len(live_cols),
    ]
    for r in live:
        out.append("| " + " | ".join(_cell(r[k]) for k in live_cols) + " |")
    out += [
        "",
        f"## Retired ({len(retired)})",
        "",
        "| stem | name | retired_at | superseded_by |",
        "|---|---|---|---|",
    ]
    for r in retired:
        out.append(
            "| "
            + " | ".join(_cell(r[k]) for k in ("stem", "name", "retired_at", "superseded_by"))
            + " |"
        )
    return "\n".join(out) + "\n"


def names_map(live: list[dict[str, Any]], retired: list[dict[str, Any]]) -> dict[str, Any]:
    """stem <-> ``name:`` rows (live then retired) and the ``name:`` -> stems lookup."""
    rows = [{"stem": r["stem"], "name": r["name"], "status": r["status"]} for r in live + retired]
    by_name: dict[str, list[str]] = {}
    for r in rows:
        by_name.setdefault(r["name"] or r["stem"], []).append(r["stem"])
    return {"rows": rows, "by_name": by_name}


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--skills", type=Path, required=True)
    ap.add_argument("--archive", type=Path)
    ap.add_argument("--audit", type=Path)
    ap.add_argument("--out-md", type=Path, required=True)
    ap.add_argument("--out-json", type=Path, required=True)
    ap.add_argument("--out-names", type=Path)
    ap.add_argument("--log-dir", type=Path)
    args = ap.parse_args(argv)
    if not args.skills.is_dir():
        print(f"ERROR: skills dir not found: {args.skills}", file=sys.stderr)
        return 1
    selections = selection_counts(args.log_dir)
    if selections is not None and selections.malformed:
        print(
            f"skills-index: skipped {selections.malformed} malformed skill-selection line(s)",
            file=sys.stderr,
        )
    live, retired = build(args.skills, args.archive, args.audit, selections)
    n_files = len(_skill_files(args.skills))
    n_retired = (
        len(list(args.archive.glob("*.md"))) if args.archive and args.archive.is_dir() else 0
    )
    rows = len(live) + len(retired)
    if rows != n_files + n_retired:
        print(
            f"ERROR: skills-index rows {rows} != skills/*.md {n_files} + retired {n_retired}",
            file=sys.stderr,
        )
        return 1
    window = (
        {"first_day": selections.first_day.isoformat(), "last_day": selections.last_day.isoformat()}
        if selections is not None
        else None
    )
    _write(args.out_md, render_markdown(live, retired, selections))
    _write(
        args.out_json,
        json.dumps(
            {"live": live, "retired": retired, "selected_90d_window": window},
            ensure_ascii=False,
            indent=1,
        )
        + "\n",
    )
    if args.out_names is not None:
        _write(
            args.out_names,
            json.dumps(names_map(live, retired), ensure_ascii=False, indent=1) + "\n",
        )
    print(
        f"skills-index: live={len(live)} retired={len(retired)} rows={rows} skills/*.md={n_files}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
