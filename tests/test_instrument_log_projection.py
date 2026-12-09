"""P2-05.3: the shadow-constitution and skill-selection projections publish only their allowlisted columns."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import constitution_shadow_projection as csp  # noqa: E402  # pyright: ignore[reportMissingImports]
import skill_selection_weekly_projection as ssp  # noqa: E402  # pyright: ignore[reportMissingImports]

MARK = "PRIVATE-MARKER-S64"


def _run(script: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPTS / script), *args],
        capture_output=True,
        text=True,
    )


def _read(out: Path) -> list[dict]:
    return [json.loads(ln) for ln in out.read_text(encoding="utf-8").splitlines()]


def _b64_bundle(name: str) -> dict:
    """Every companion key ``_io.b64_audit_fields`` writes, each carrying the marker."""
    return {
        f"{name}_b64": MARK,
        f"{name}_sha256": MARK,
        f"{name}_bytes": MARK,
        f"{name}_encoding": MARK,
        f"{name}_truncated": MARK,
    }


# --- shadow constitution -----------------------------------------------------


def _shadow_row(ts: str, **over: object) -> dict:
    """A row with every key the production writer emits (constitution_shadow.py)."""
    row = {
        "ts": ts,
        "event": MARK,
        "run_id": MARK,
        "verdict": "ok",
        "pattern_count": 7,
        "pattern_ids": [MARK, MARK],
        "epistemic_counts": {MARK: 3},
        "current_sha256": "c" * 64,
        "constitution_files": ["contemplative-axioms.md"],
        "cosine_vs_current": 0.81,
        "cosine_reason": MARK,
        "embedding_model": MARK,
        "calibration_drift": MARK,
        "shadow_chars": 1234,
        "current_chars": 2345,
        "overlap_vs_paper_view": 0.43,
        "paper_view_reason": MARK,
        "paper_view_pattern_ids": [MARK],
        **_b64_bundle("prompt"),
        **_b64_bundle("output"),
        **_b64_bundle("thinking"),
    }
    row.update(over)
    return row


def _write_shadow(tmp_path: Path, rows: list[dict], extra: str = "") -> Path:
    log = tmp_path / "constitution-shadow.jsonl"
    log.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows) + extra,
        encoding="utf-8",
    )
    return log


def _shadow(log: Path, out: Path) -> subprocess.CompletedProcess[str]:
    return _run("constitution_shadow_projection.py", "--log", str(log), "--out", str(out))


def test_shadow_no_column_outside_the_allowlist_reaches_the_output(tmp_path: Path) -> None:
    log = _write_shadow(tmp_path, [_shadow_row("2026-11-25T10:05:33+00:00")])
    out = tmp_path / "pipeline" / "instrument-logs" / "constitution-shadow.jsonl"
    res = _shadow(log, out)
    assert res.returncode == 0, res.stderr
    assert MARK not in out.read_text(encoding="utf-8")
    (row,) = _read(out)
    assert set(row) == set(csp.KEPT)
    assert row == {
        "ts": "2026-11-25T10:05:33+00:00",
        "verdict": "ok",
        "cosine_vs_current": 0.81,
        "overlap_vs_paper_view": 0.43,
        "current_sha256": "c" * 64,
        "constitution_files": ["contemplative-axioms.md"],
    }


def test_shadow_constitution_files_keep_only_file_names(tmp_path: Path) -> None:
    files = [
        "a.md",
        f"../{MARK}.md",
        f"dir/{MARK}.md",
        f"c\\{MARK}.md",
        "..",
        ".",
        "",
        3,
        {"x": MARK},
    ]
    log = _write_shadow(tmp_path, [_shadow_row("t1", constitution_files=files)])
    out = tmp_path / "o.jsonl"
    assert _shadow(log, out).returncode == 0
    assert _read(out)[0]["constitution_files"] == ["a.md"]
    assert MARK not in out.read_text(encoding="utf-8")


def test_shadow_missing_non_scalar_and_non_finite_values_are_null(tmp_path: Path) -> None:
    row = _shadow_row("t1", verdict={"text": MARK}, constitution_files=MARK)
    del row["overlap_vs_paper_view"]  # older rows predate P3-06.12
    log = _write_shadow(tmp_path, [row])
    log.write_text(
        log.read_text(encoding="utf-8").replace(
            '"cosine_vs_current": 0.81', '"cosine_vs_current": NaN'
        ),
        encoding="utf-8",
    )
    out = tmp_path / "o.jsonl"
    res = _shadow(log, out)
    assert res.returncode == 0, res.stderr
    blob = out.read_text(encoding="utf-8")
    assert "NaN" not in blob and MARK not in blob
    (got,) = [json.loads(blob, parse_constant=lambda c: pytest.fail(f"non-strict {c}"))]
    assert got["verdict"] is None and got["constitution_files"] is None
    assert got["cosine_vs_current"] is None and got["overlap_vs_paper_view"] is None


def test_shadow_rows_are_sorted_by_ts_and_broken_lines_are_counted(tmp_path: Path) -> None:
    rows = [_shadow_row("2026-11-25T10:00:00+00:00"), _shadow_row("2026-08-10T23:11:23+00:00")]
    broken = f'not json\n["a list"]\n{{"verdict": "{MARK}"}}\n'
    out = tmp_path / "o.jsonl"
    res = _shadow(_write_shadow(tmp_path, rows, broken), out)
    assert res.returncode == 0, res.stderr
    assert "skipped 3 malformed line(s)" in res.stderr
    assert "constitution-shadow-projection: rows=2 malformed=3" in res.stdout
    assert [r["ts"] for r in _read(out)] == [
        "2026-08-10T23:11:23+00:00",
        "2026-11-25T10:00:00+00:00",
    ]


def test_shadow_the_same_log_gives_the_same_bytes(tmp_path: Path) -> None:
    log = _write_shadow(tmp_path, [_shadow_row("t2"), _shadow_row("t1")])
    first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    assert _shadow(log, first).returncode == 0
    assert _shadow(log, second).returncode == 0
    assert first.read_bytes() == second.read_bytes()
    assert _shadow(log, first).returncode == 0  # rewriting in place changes nothing
    assert first.read_bytes() == second.read_bytes()


def test_shadow_no_log_is_a_skip(tmp_path: Path) -> None:
    out = tmp_path / "o"
    assert csp.main(["--log", str(tmp_path / "none"), "--out", str(out)]) == 0
    assert not out.exists()


# --- skill selection, weekly -------------------------------------------------

CATALOG = [f"skill-{i:02d}" for i in range(12)] + [f"catalog-only-{MARK}"]


def _selection_row(selected: list[str], *, kind: str | None = "selection", **over: object) -> dict:
    """A row with every key the production writer emits (skill_selection.py)."""
    row: dict = {
        "kind": kind,
        "selection_id": MARK,
        "ts": "2026-11-27T03:00:00+00:00",
        "generation_caller": MARK,
        "catalog_count": len(CATALOG),
        "catalog_names": list(CATALOG),
        "comment_id": MARK,
        "publish_status": MARK,
        "session_id": MARK,
        "run_id": MARK,
        "verdict": "judged",
        "enforced": True,
        "temperature": 0.0,
        "selected": selected,
        "selected_count": len(selected),
        "rejected_names": [MARK],
        "full_skill_tokens": 1000,
        "would_be_skill_tokens": 100,
        "decision_answered_count": 3,
        "decision_backend": MARK,
        "decision_latency_ms": 12,
        "decision_model": MARK,
        "decision_p": [0.5],
        "decision_reason": MARK,
        "decision_topk": [MARK],
        **_b64_bundle("prompt"),
        **_b64_bundle("output"),
    }
    if kind is None:
        del row["kind"]  # the format before RFC-0028
    row.update(over)
    return row


def _publish_row(**over: object) -> dict:
    row = {
        "kind": "publish",
        "ts": "2026-11-27T03:01:00+00:00",
        "selection_id": MARK,
        "comment_id": MARK,
        "publish_status": MARK,
        "http_status": 200,
        "failure_reason": MARK,
        "reply_key_sha256": MARK,
        "parent_comment_id": MARK,
        "session_id": MARK,
        "run_id": MARK,
        # not a field of publish rows; here to show they are not counted
        "selected": ["skill-00"],
        "catalog_names": ["skill-00"],
    }
    row.update(over)
    return row


def _write_days(log_dir: Path, days: dict[str, list[dict]], extra: str = "") -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    for day, rows in days.items():
        (log_dir / f"skill-selection-{day}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows) + extra,
            encoding="utf-8",
        )
    return log_dir


def _weekly(log_dir: Path, out: Path) -> subprocess.CompletedProcess[str]:
    return _run(
        "skill_selection_weekly_projection.py", "--log-dir", str(log_dir), "--out", str(out)
    )


def _days() -> dict[str, list[dict]]:
    """Sat 11-21 and Fri 11-27 form the week ending 11-27; Sat 11-28 opens the next week."""
    return {
        "2026-11-21": [
            _selection_row(["skill-00", "skill-01"]),
            _selection_row(["skill-00", f"hallucinated-{MARK}"], kind=None),
            _publish_row(),
        ],
        "2026-11-27": [
            _selection_row(["skill-00"]),
            # in the catalog of other rows, not this row's: unknown here
            _selection_row(["skill-02"], catalog_names=["skill-00"]),
            _selection_row([], verdict="fail_open_llm"),
            _publish_row(),
        ],
        "2026-11-28": [_selection_row(["skill-05"])],
    }


def test_selection_no_column_outside_the_allowlist_reaches_the_output(tmp_path: Path) -> None:
    out = tmp_path / "pipeline" / "instrument-logs" / "skill-selection-weekly.jsonl"
    res = _weekly(_write_days(tmp_path / "logs", _days()), out)
    assert res.returncode == 0, res.stderr
    assert MARK not in out.read_text(encoding="utf-8")
    (row,) = _read(out)
    columns = {
        "week_end",
        "selection_rows",
        "top_selected",
        "catalog_count",
        "never_selected_count",
    }
    assert set(row) == columns == set(ssp.COLUMNS)
    assert row["week_end"] == "2026-11-27"
    assert row["selection_rows"] == 5  # 4 kind=selection + 1 without kind; publish rows not counted
    assert row["top_selected"] == [
        {"skill": "skill-00", "count": 3},
        {"skill": "skill-01", "count": 1},
    ]
    assert row["catalog_count"] == len(CATALOG)
    assert row["never_selected_count"] == len(CATALOG) - 2


def test_selection_a_name_outside_the_rows_catalog_never_enters_top_selected(
    tmp_path: Path,
) -> None:
    out = tmp_path / "o.jsonl"
    assert _weekly(_write_days(tmp_path / "logs", _days()), out).returncode == 0
    (row,) = _read(out)
    names = [entry["skill"] for entry in row["top_selected"]]
    assert "skill-02" not in names and not any("hallucinated" in n for n in names)
    assert "unknown_selected" not in row


def test_selection_top_ten_is_cut_by_count_then_name(tmp_path: Path) -> None:
    rows = [_selection_row(CATALOG[:12]), _selection_row(["skill-11"])]
    days = {"2026-11-27": rows, "2026-11-28": []}
    out = tmp_path / "o.jsonl"
    assert _weekly(_write_days(tmp_path / "logs", days), out).returncode == 0
    (row,) = _read(out)
    assert [e["skill"] for e in row["top_selected"]] == ["skill-11"] + [
        f"skill-{i:02d}" for i in range(9)
    ]
    assert row["never_selected_count"] == 1  # the catalog-only name


def test_selection_weeks_run_saturday_to_friday_and_the_open_week_is_withheld(
    tmp_path: Path,
) -> None:
    assert ssp.week_end(date(2026, 11, 21)) == date(2026, 11, 27)  # Saturday
    assert ssp.week_end(date(2026, 11, 27)) == date(2026, 11, 27)  # Friday
    assert ssp.week_end(date(2026, 11, 28)) == date(2026, 12, 4)
    days = {
        "2026-11-20": [_selection_row(["skill-03"])],
        "2026-11-21": [_selection_row(["skill-04"])],
        "2026-11-27": [_selection_row(["skill-04"])],
    }
    out = tmp_path / "o.jsonl"
    assert _weekly(_write_days(tmp_path / "logs", days), out).returncode == 0
    # the log ends on Friday 11-27, so that week may still grow: only 11-20's week goes out
    assert [r["week_end"] for r in _read(out)] == ["2026-11-20"]


def test_selection_broken_lines_and_foreign_files_are_not_read_silently(tmp_path: Path) -> None:
    log_dir = _write_days(tmp_path / "logs", _days(), extra='not json\n["a list"]\n')
    (log_dir / f"skill-selection-{MARK}.jsonl").write_text(
        json.dumps(_selection_row([f"catalog-only-{MARK}"])) + "\n", encoding="utf-8"
    )
    out = tmp_path / "o.jsonl"
    res = _weekly(log_dir, out)
    assert res.returncode == 0, res.stderr
    assert "skipped 4 malformed line(s)" in res.stderr  # 2 per file of the closed week
    assert "skill-selection-projection: weeks=1 malformed=4" in res.stdout
    assert MARK not in out.read_text(encoding="utf-8")


def test_selection_the_same_files_give_the_same_bytes(tmp_path: Path) -> None:
    log_dir = _write_days(tmp_path / "logs", _days())
    first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    assert _weekly(log_dir, first).returncode == 0
    assert _weekly(log_dir, second).returncode == 0
    assert first.read_bytes() == second.read_bytes()
    assert _weekly(log_dir, first).returncode == 0
    assert first.read_bytes() == second.read_bytes()


def test_selection_no_log_files_is_a_skip(tmp_path: Path) -> None:
    out = tmp_path / "o"
    assert ssp.main(["--log-dir", str(tmp_path / "none"), "--out", str(out)]) == 0
    (tmp_path / "empty").mkdir()
    assert ssp.main(["--log-dir", str(tmp_path / "empty"), "--out", str(out)]) == 0
    assert not out.exists()


# --- wiring ------------------------------------------------------------------


def test_the_sync_runs_both_projections_after_the_gate_projection() -> None:
    sync = (SCRIPTS / "sync-research-data.sh").read_text(encoding="utf-8")
    gate = sync.index('"$SCRIPT_DIR/gate_projection.py"')
    for script, out in (
        ("constitution_shadow_projection.py", "constitution-shadow.jsonl"),
        ("skill_selection_weekly_projection.py", "skill-selection-weekly.jsonl"),
    ):
        call = sync.index(f'python3 -I "$SCRIPT_DIR/{script}"')
        assert call > gate, script
        assert f'"$DATA_REPO/pipeline/instrument-logs/{out}"' in sync[call : call + 400], script
