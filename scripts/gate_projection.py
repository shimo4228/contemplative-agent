#!/usr/bin/env python3
"""``pipeline/gate/gate.jsonl``: the Saturday gate's record without its free text (P2-05.2).

stdlib only; run as ``python3 -I scripts/gate_projection.py`` from the sync
export stage (``sync-research-data.sh``), after the rsync, beside
``decisions_projection.py``. ``logs/`` is never published (ADR-0010), so
``logs/pipeline-metrics.jsonl`` reaches the public data repo only through this
projection, and only its four gate events.

Rows kept: ``event`` is exactly ``gate_start``, ``gate_record``,
``gate_record_amend`` or ``gate_item`` (written by ``scripts/pipeline_audit.py``
from the weekly-gate skill, Steps 0 and 7). Every other event of the log
(chain stages, roadmap start / end, ...) is not copied.

Columns kept, per event, and only these (a key the row lacks is null; a value
that is not a JSON scalar is null):

* every event: ``ts``, ``run_id`` (``gate-<end-date>``), ``event`` -- when and
  which week's gate.
* ``gate_start``: ``git_head``, ``gate_sha12`` -- the framework commit and the
  gate skill's digest the session ran on (P2-02.7), so a week whose
  instructions changed can be split.
* ``gate_record``: the per-week counts ``insight_adopted`` /
  ``insight_rejected`` / ``insight_held``, ``revision_offered`` /
  ``revision_adopted`` / ``revision_rejected`` (the rewrites among them),
  ``identity_adopted``,
  ``deadcode_deleted`` / ``deadcode_whitelisted`` / ``deadcode_held``,
  ``skills_archived`` / ``skills_archive_candidates`` / ``skills_total``,
  ``docs_fixed``, ``census_changed``, ``baseline_declared`` /
  ``baseline_rejected`` / ``baseline_held``, ``rfc_filed``,
  ``reports_promoted``, ``t4_run`` -- the store's entry and exit per week;
  ``report_created_at``, ``approval_at`` -- with ``gate_start.ts`` and this
  row's ``ts`` they give the gate's minutes (Step 7); ``approver`` -- the
  signing name, public in ``docs/GOVERNANCE.md``.
* ``gate_record_amend``: the same count columns as ``gate_record`` -- a
  correction the gate wrote after its record; an amend row supersedes the
  same ``run_id``'s counts (kept as its own row, never merged in here).
* ``gate_item``: ``item`` -- the gate's short label for the item (a file name,
  an ID or a short label; never the reason); ``category``, ``recommendation``,
  ``decision``, ``choice`` (``preset``: the recommendation the page opened with,
  left untouched; ``chosen``: picked by hand), ``recommender``, ``decided_at``, ``approver`` -- the
  recommendation-vs-ruling record (RFC-0010 Q7); ``rec_original`` -- the
  recommendation before a revision: only the ``<from>`` of a leading
  ``<from>-><to>`` in the log's ``rec_revised`` (null without that prefix), so
  the agreement read from public files is not inflated by revised
  recommendations; ``content_hash`` (joins the row to
  ``pipeline/decisions/decisions.jsonl``) and ``sha256`` (the bytes a
  ``category=report`` row approved).

Never copied: ``gate_item.reason``, ``.note``, the prose of ``.rec_revised``
after its prefix, ``gate_record``'s ``*_verdict``, ``constitution_amendment``,
``approval_channel``, ``note`` and ``gate_record_amend.note`` -- free text the
gate writes in prose -- and every key not listed above, so a field added to the
log later stays private until it is listed here. Non-finite numbers are null,
and the output is strict JSON (``allow_nan=False``).

Output: one row per kept input row, sorted by ``ts`` (ISO 8601 strings from
one writer, so the string order is the time order; equal ``ts`` keep file
order), keys sorted, written through a temp file. The same log gives the same
bytes, so a sync with no new gate row leaves no diff. A line that is not a JSON
object, or a gate row without a string ``ts``, is skipped and counted on
stderr (never silently). The line printed on success is the export stage's
one-line log.

Consumption plan (ADR-0101): (a) the public reader recomputing per-week
adoption counts and the recommendation / ruling agreement from public files;
(b) one judgement -- can a value-layer change be tied to the gate that ruled
it without ``logs/``; (c) retire at the final sync of P4-02.

Usage:
    gate_projection.py --metrics pipeline-metrics.jsonl --out gate.jsonl
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

_COMMON = ("ts", "run_id", "event")
_COUNTS = (
    "insight_adopted",
    "insight_rejected",
    "insight_held",
    "revision_offered",
    "revision_adopted",
    "revision_rejected",
    "identity_adopted",
    "deadcode_deleted",
    "deadcode_whitelisted",
    "deadcode_held",
    "skills_archived",
    "skills_archive_candidates",
    "skills_total",
    "docs_fixed",
    "census_changed",
    "baseline_declared",
    "baseline_rejected",
    "baseline_held",
    "rfc_filed",
    "reports_promoted",
    "t4_run",
)
_KEPT: dict[str, tuple[str, ...]] = {
    "gate_start": ("git_head", "gate_sha12"),
    "gate_record": (*_COUNTS, "report_created_at", "approval_at", "approver"),
    "gate_record_amend": _COUNTS,
    "gate_item": (
        "item",
        "category",
        "recommendation",
        "decision",
        "choice",
        "recommender",
        "decided_at",
        "approver",
        "content_hash",
        "sha256",
    ),
}
_REVISION_PREFIX = re.compile(r"^([a-z_]+)->([a-z_]+)")


def _scalar(value: object) -> object:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value if value is None or isinstance(value, (str, int, float, bool)) else None


def _rec_original(raw: object) -> str | None:
    """The ``<from>`` of a leading ``<from>-><to>``; the prose after it never leaves."""
    match = _REVISION_PREFIX.match(raw) if isinstance(raw, str) else None
    return match.group(1) if match else None


def project(rec: dict[str, Any]) -> dict[str, Any]:
    """The allowlisted columns of one gate row (``rec["event"]`` is in ``_KEPT``)."""
    keys = _COMMON + _KEPT[rec["event"]]
    row = {key: _scalar(rec.get(key)) for key in keys}
    if rec["event"] == "gate_item":
        row["rec_original"] = _rec_original(rec.get("rec_revised"))
    return row


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--metrics", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    if not args.metrics.is_file():
        print(f"gate-projection: skipped (no {args.metrics.name})")
        return 0
    kept: list[tuple[str, int, dict[str, Any]]] = []
    malformed = 0
    text = args.metrics.read_text(encoding="utf-8", errors="replace")
    for index, line in enumerate(text.splitlines()):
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
        if rec.get("event") not in _KEPT:
            continue
        ts = rec.get("ts")
        if not isinstance(ts, str):
            malformed += 1
            continue
        kept.append((ts, index, project(rec)))
    if malformed:
        print(
            f"gate-projection: skipped {malformed} malformed line(s) in {args.metrics.name}",
            file=sys.stderr,
        )
    kept.sort(key=lambda row: (row[0], row[1]))
    out = [
        json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False)
        for _ts, _i, row in kept
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_name(args.out.name + ".tmp")
    tmp.write_text("".join(r + "\n" for r in out), encoding="utf-8")
    tmp.replace(args.out)
    print(f"gate-projection: rows={len(out)} malformed={malformed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
