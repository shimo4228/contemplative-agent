"""P2-05.9: the comment -> skills table publishes ids, times, skill names and counts only."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import comment_skills_projection as cskp  # noqa: E402  # pyright: ignore[reportMissingImports]

from tests.test_instrument_log_projection import (  # noqa: E402
    MARK,
    _publish_row,
    _read,
    _selection_row,
    _write_days,
)

CATALOG = ["skill-a", "skill-b", "skill-c"]


def _selection(sid: str, selected: list[str], **over: Any) -> dict:
    return _selection_row(selected, selection_id=sid, catalog_names=CATALOG, **over)


def _published(sid: str, cid: str, ts: str, **over: object) -> dict:
    row = _publish_row(selection_id=sid, comment_id=cid, ts=ts, publish_status="published")
    return {**row, **over}


def _project(log_dir: Path, out: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-I",
            str(SCRIPTS / "comment_skills_projection.py"),
            "--log-dir",
            str(log_dir),
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
    )


def _days() -> dict[str, list[dict]]:
    return {
        "2026-11-27": [
            _selection("s1", ["skill-c", "skill-a"]),
            _published("s1", "c1", "2026-11-27T03:01:00+00:00"),
            _selection("s2", []),
            _selection("s3", [], verdict="fail_open_llm", enforced=False),
            _selection("s4", ["skill-b"]),
            _published("s4", "c4", "2026-11-27T05:00:00+00:00", publish_status="unverified"),
            _selection("s5", ["skill-b"]),  # never published
            # the selection crosses midnight, so its publish row is in the next file
            _selection("s6", ["skill-b", f"outside-the-catalog-{MARK}"]),
        ],
        "2026-11-28": [
            _published("s6", "c6", "2026-11-28T00:00:10+00:00"),
            _published("s3", "c3", "2026-11-27T04:00:00+00:00"),
            _published("s2", "c2", "2026-11-27T03:30:00+00:00"),
        ],
    }


def test_the_table_holds_only_its_columns(tmp_path: Path) -> None:
    out = tmp_path / "pipeline" / "instrument-logs" / "comment-skills.jsonl"
    res = _project(_write_days(tmp_path / "logs", _days()), out)
    assert res.returncode == 0, res.stderr
    assert MARK not in out.read_text(encoding="utf-8")
    rows = _read(out)
    columns = {"ts", "comment_id", "selection_id", "skills", "skill_count"}
    assert all(set(r) == columns == set(cskp.COLUMNS) for r in rows)
    assert [(r["comment_id"], r["selection_id"], r["skills"], r["skill_count"]) for r in rows] == [
        ("c1", "s1", ["skill-c", "skill-a"], 2),
        ("c2", "s2", [], 0),
        ("c3", "s3", None, None),  # did not judge: not the same fact as judged-empty
        ("c6", "s6", ["skill-b"], 1),
    ]
    assert res.stderr == ""


def test_what_is_skipped_is_counted(tmp_path: Path) -> None:
    days = {
        "2026-11-27": [
            _selection("s1", ["skill-a"]),
            _published("gone", "c1", "2026-11-27T03:01:00+00:00"),
            _published("s1", "an id with spaces", "2026-11-27T03:01:00+00:00"),
            _published("s1", "c2", MARK),
        ]
    }
    log_dir = _write_days(tmp_path / "logs", days, extra='not json\n["a list"]\n')
    (log_dir / f"skill-selection-{MARK}.jsonl").write_text(
        json.dumps(_published("s1", "c9", "2026-11-27T03:01:00+00:00")) + "\n", encoding="utf-8"
    )
    out = tmp_path / "o.jsonl"
    res = _project(log_dir, out)
    assert res.returncode == 0, res.stderr
    assert "rows=0 unlinked=1 malformed=4" in res.stdout
    assert "4 malformed line(s), 1 published row(s)" in res.stderr
    assert out.read_text(encoding="utf-8") == ""


def test_the_same_files_give_the_same_bytes(tmp_path: Path) -> None:
    log_dir = _write_days(tmp_path / "logs", _days())
    first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    assert _project(log_dir, first).returncode == 0
    assert _project(log_dir, second).returncode == 0
    assert first.read_bytes() == second.read_bytes() != b""


def test_no_log_files_is_a_skip(tmp_path: Path) -> None:
    out = tmp_path / "o"
    assert cskp.main(["--log-dir", str(tmp_path / "none"), "--out", str(out)]) == 0
    assert not out.exists()


def test_the_sync_runs_it_after_the_gate_projection() -> None:
    sync = (SCRIPTS / "sync-research-data.sh").read_text(encoding="utf-8")
    call = sync.index('python3 -I "$SCRIPT_DIR/comment_skills_projection.py"')
    assert call > sync.index('"$SCRIPT_DIR/gate_projection.py"')
    block = sync[call : call + 400]
    assert '"$DATA_REPO/pipeline/instrument-logs/comment-skills.jsonl"' in block
    assert "WARNING:" in block
