#!/usr/bin/env python3
"""``pipeline/instrument-logs/constitution-shadow.jsonl``: the shadow-constitution readings without their texts (P2-05.3).

stdlib only; run as ``python3 -I scripts/constitution_shadow_projection.py``
from the sync export stage (``sync-research-data.sh``), after the rsync, beside
``gate_projection.py``. ``logs/`` is never published (ADR-0010), so
``logs/constitution-shadow.jsonl`` (written by
``core/constitution_shadow.py::synthesize_shadow_constitution``, ADR-0092)
reaches the public data repo only through this projection.

One output row per input row. Columns kept, and only these:

* ``ts`` -- when the shadow synthesis ran.
* ``verdict`` -- the record's reason code (``ok``, ``validation_failed`` or an
  abstain such as ``insufficient_patterns`` / ``llm_failure``).
* ``cosine_vs_current`` -- the divergence reading: cosine between the shadow
  text and the current constitution.
* ``overlap_vs_paper_view`` -- lens drift: overlap between the live-seeded and
  the paper-seeded constitutional view's hits (P3-06.12; absent on older rows).
* ``current_sha256`` -- the digest of the constitution the reading compared
  against, so a reading can be tied to the published ``constitution/`` text.
* ``constitution_files`` -- the constitution's file names (the sections). The
  only list kept: each element must be a string shaped like a file name (not
  empty, not ``.`` / ``..``, no ``/`` or ``\\``); any other element is dropped.

A key the row lacks is null; a value that is not a JSON scalar (and, for
``constitution_files``, not a list) is null; a non-finite number is null, and
the output is strict JSON (``allow_nan=False``).

Never copied: ``prompt_*``, ``output_*`` and ``thinking_*`` (the b64 texts and
their sha256 / bytes / encoding / truncated companions), ``pattern_ids``,
``paper_view_pattern_ids``, ``epistemic_counts`` -- and every key not listed
above (``event``, ``run_id``, ``pattern_count``, ``cosine_reason``,
``embedding_model``, ``calibration_drift``, ``shadow_chars``,
``current_chars``, ``paper_view_reason``, ...), so a field added to the log
later stays private until it is listed here.

Output: sorted by ``ts`` (ISO 8601 strings from one writer, so string order is
time order; equal ``ts`` keep file order), keys sorted, written through a temp
file. The same log gives the same bytes, so a sync with no new reading leaves
no diff. A line that is not a JSON object, or a row without a string ``ts``,
is skipped and counted on stderr (never silently). A missing log is a skip
that writes nothing. The line printed on success is the export stage's
one-line log.

Consumption plan (ADR-0101): (a) the owner drawing the paper's figures
(monthly, at P2-05.5) and public readers of the data repo; (b) exploratory --
the 2027-Q1 review decides whether to continue; (c) retire the stage when the
insight / skill store's entrance stops (RFC-0042 review-when, D-P0-01-1 B) or
D-P2-05-1 stops allowing the projection route (what was published stays).

Usage:
    constitution_shadow_projection.py --log constitution-shadow.jsonl --out constitution-shadow.jsonl
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

_SCALARS = ("ts", "verdict", "cosine_vs_current", "overlap_vs_paper_view", "current_sha256")
_FILES = "constitution_files"
KEPT = (*_SCALARS, _FILES)


def _scalar(value: object) -> object:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value if value is None or isinstance(value, (str, int, float, bool)) else None


def _file_name(value: object) -> bool:
    return (
        isinstance(value, str)
        and value not in ("", ".", "..")
        and "/" not in value
        and "\\" not in value
    )


def _files(raw: object) -> list[str] | None:
    """The file-name-shaped strings of a list; null for anything but a list."""
    if not isinstance(raw, list):
        return None
    return [name for name in raw if _file_name(name)]


def project(rec: dict[str, Any]) -> dict[str, Any]:
    """The allowlisted columns of one shadow-constitution row."""
    row: dict[str, Any] = {key: _scalar(rec.get(key)) for key in _SCALARS}
    row[_FILES] = _files(rec.get(_FILES))
    return row


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    if not args.log.is_file():
        print(f"constitution-shadow-projection: skipped (no {args.log.name})")
        return 0
    kept: list[tuple[str, int, dict[str, Any]]] = []
    malformed = 0
    text = args.log.read_text(encoding="utf-8", errors="replace")
    for index, line in enumerate(text.splitlines()):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            malformed += 1
            continue
        if not isinstance(rec, dict) or not isinstance(rec.get("ts"), str):
            malformed += 1
            continue
        kept.append((rec["ts"], index, project(rec)))
    if malformed:
        print(
            f"constitution-shadow-projection: skipped {malformed} malformed line(s)"
            f" in {args.log.name}",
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
    print(f"constitution-shadow-projection: rows={len(out)} malformed={malformed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
