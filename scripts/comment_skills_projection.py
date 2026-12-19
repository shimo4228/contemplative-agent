#!/usr/bin/env python3
"""``pipeline/instrument-logs/comment-skills.jsonl``: which skills each published comment was written with (P2-05.9).

stdlib only; run as ``python3 -I scripts/comment_skills_projection.py`` from the
sync export stage (``sync-research-data.sh``), after the rsync, beside
``skill_selection_weekly_projection.py``. ``logs/`` is never published
(ADR-0010), so ``logs/skill-selection-YYYY-MM-DD.jsonl`` (written by
``core/skill_selection.py``) reaches the public data repo only through
projections; this one is per comment.

The comment reports name the skills themselves (``**Skills:**``) from RFC-0067
on. Reports already published are not rewritten: for older rows this table is
the record. It starts at 2026-09-09, when the log began to carry ``kind:
publish`` rows (RFC-0028); before that nothing links a selection to a comment.

Rows: one per ``kind: publish`` row whose ``publish_status`` is ``published``
(live and verified) and whose ``selection_id`` names a selection row of the log
(``kind: selection``, or no ``kind``) -- comments and replies alike. Self-posts
have no publish row, so they are not here; their reports carry the names from
RFC-0067 on.

Columns, and only these:

* ``ts`` -- the publish row's time. Equal to the second to the time in the
  comment report's heading, which is how a report row is looked up here (the
  report shows the post id, not the comment id).
* ``comment_id`` -- our own comment's platform id.
* ``selection_id`` -- the selection's id.
* ``skills`` -- the names selected; ``[]`` when the selector judged that none
  applies, ``null`` when it did not judge (a failed call: nothing was selected,
  which is a different fact).
* ``skill_count`` -- ``len(skills)``, ``null`` with it.

A name is kept only where the selection row's own ``catalog_names`` holds it, so
a name the model made up never reaches the output. Catalog names are the live
store's at the time (``skills/*.md``, neither ``.staged`` nor ``.archive``); a
skill archived since is still named, as ``skills-index.json`` (``retired``) and
``skill-selection-weekly.jsonl`` already do.

Never copied: ``parent_comment_id``, ``reply_key_sha256`` (they point at other
agents' comments), ``verdict``, ``rejected_names``, ``catalog_names``,
``session_id``, ``run_id``, ``prompt_*``, ``output_*`` and every other key.

Output: sorted by ``ts`` then ``comment_id``, keys sorted, written through a
temp file; the same files give the same bytes. A line that is not a JSON object,
a published row without a usable id or ``ts``, and a published row whose
selection is not in the log are skipped and counted on stderr. A directory with
no such file is a skip that writes nothing.

Consumption plan (ADR-0101): (a) the public reader asking why one comment reads
as it does, and the owner drawing the paper's figures (monthly); (b) one
judgement -- can the skills behind one published comment be looked up; the
2027-Q1 review decides whether to continue; (c) retire the stage when sessions
stop or D-P2-05-1 stops allowing the projection route (what was published stays).

Usage:
    comment_skills_projection.py --log-dir logs/ --out comment-skills.jsonl
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

COLUMNS = ("ts", "comment_id", "selection_id", "skills", "skill_count")
_FILE_NAME = re.compile(r"^skill-selection-\d{4}-\d{2}-\d{2}\.jsonl$")
_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")  # core.config.is_valid_id


@dataclass
class _Scan:
    """Module-private accumulator over the log files."""

    skills: dict[str, list[str] | None] = field(default_factory=dict)
    published: list[tuple[str, str, str]] = field(default_factory=list)
    malformed: int = 0


def _is_id(value: object) -> bool:
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def _is_ts(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def _selected(rec: dict[str, Any]) -> list[str] | None:
    """The judged selection's names; None when the selector did not judge."""
    selected, catalog = rec.get("selected"), rec.get("catalog_names")
    if rec.get("verdict") != "judged" or not isinstance(selected, list):
        return None
    known = {n for n in catalog if isinstance(n, str)} if isinstance(catalog, list) else set()
    return [n for n in selected if isinstance(n, str) and n in known]


def _records(path: Path, scan: _Scan) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                rec = None
            if isinstance(rec, dict):
                yield rec
            else:
                scan.malformed += 1


def _add(rec: dict[str, Any], scan: _Scan) -> None:
    kind = rec.get("kind", "selection")
    selection_id = rec.get("selection_id")
    if kind == "selection" and isinstance(selection_id, str):
        scan.skills[selection_id] = _selected(rec)
    elif kind == "publish" and rec.get("publish_status") == "published":
        ts, comment_id = rec.get("ts"), rec.get("comment_id")
        if _is_ts(ts) and _is_id(comment_id) and _is_id(selection_id):
            scan.published.append((str(ts), str(comment_id), str(selection_id)))
        else:
            scan.malformed += 1


def _row(ts: str, comment_id: str, selection_id: str, skills: list[str] | None) -> dict[str, Any]:
    return {
        "ts": ts,
        "comment_id": comment_id,
        "selection_id": selection_id,
        "skills": skills,
        "skill_count": None if skills is None else len(skills),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--log-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    files = sorted(
        p
        for p in args.log_dir.glob("skill-selection-*.jsonl")
        if _FILE_NAME.match(p.name) and p.is_file()
    )
    if not files:
        print(
            f"comment-skills-projection: skipped (no skill-selection-*.jsonl in {args.log_dir.name})"
        )
        return 0
    scan = _Scan()
    for path in files:
        for rec in _records(path, scan):
            _add(rec, scan)
    linked = sorted(p for p in scan.published if p[2] in scan.skills)
    unlinked = len(scan.published) - len(linked)
    if scan.malformed or unlinked:
        print(
            f"comment-skills-projection: skipped {scan.malformed} malformed line(s), "
            f"{unlinked} published row(s) without their selection",
            file=sys.stderr,
        )
    out = [
        json.dumps(_row(ts, cid, sid, scan.skills[sid]), ensure_ascii=False, sort_keys=True)
        for ts, cid, sid in linked
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_name(args.out.name + ".tmp")
    tmp.write_text("".join(r + "\n" for r in out), encoding="utf-8")
    tmp.replace(args.out)
    print(
        f"comment-skills-projection: rows={len(out)} unlinked={unlinked} malformed={scan.malformed}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
