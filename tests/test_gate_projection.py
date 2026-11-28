"""P2-05.2: the gate projection keeps the allowlisted gate columns and drops every free text."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import gate_projection as gp  # noqa: E402  # pyright: ignore[reportMissingImports]

PRIVATE = "PRIVATE FREE TEXT"


def _rows() -> list[dict]:
    """Written out of ts order on purpose: the projection sorts by ts."""
    return [
        {
            "ts": "2026-11-28T03:00:00+00:00",
            "run_id": "gate-2026-11-27",
            "event": "gate_item",
            "item": "alpha-20261127.md",
            "category": "insight",
            "recommendation": "adopt",
            "decision": "adopt",
            "content_hash": "h1",
            "approver": "Owner Name",
            "reason": PRIVATE,
            "note": PRIVATE,
            "rec_revised": f"hold->adopt ({PRIVATE})",
            "unlisted_future_key": PRIVATE,
        },
        {
            "ts": "2026-11-28T01:00:00+00:00",
            "run_id": "gate-2026-11-27",
            "event": "gate_start",
            "git_head": "git-head-fixture",
            "gate_sha12": "gate-sha12-fixture",
        },
        {
            "ts": "2026-11-28T00:30:00+00:00",
            "run_id": "chain-2026-11-27",
            "event": "chain_start",
            "note": PRIVATE,
        },
        {
            "ts": "2026-11-28T04:00:00+00:00",
            "run_id": "gate-2026-11-27",
            "event": "gate_record",
            "insight_adopted": "1",
            "insight_rejected": "2",
            "insight_held": "0",
            "skills_total": "53",
            "approver": "Owner Name",
            "self_regulation_verdict": PRIVATE,
            "constitution_amendment": PRIVATE,
            "approval_channel": PRIVATE,
        },
        {
            "ts": "2026-11-28T04:05:00+00:00",
            "run_id": "gate-2026-11-27",
            "event": "gate_record_amend",
            "insight_adopted": "9",
            "insight_held": "0",
            "note": PRIVATE,
            "unlisted_future_key": PRIVATE,
        },
        {
            "ts": "2026-11-28T03:30:00+00:00",
            "run_id": "gate-2026-11-27",
            "event": "roadmap_start",
        },
    ]


def _write_metrics(tmp_path: Path, extra: str = "") -> Path:
    metrics = tmp_path / "pipeline-metrics.jsonl"
    metrics.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in _rows()) + extra,
        encoding="utf-8",
    )
    return metrics


def _run(metrics: Path, out: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-I",
            str(SCRIPTS / "gate_projection.py"),
            "--metrics",
            str(metrics),
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
    )


def _read(out: Path) -> list[dict]:
    return [json.loads(ln) for ln in out.read_text(encoding="utf-8").splitlines()]


def test_no_reason_or_other_free_text_reaches_the_output(tmp_path: Path) -> None:
    out = tmp_path / "pipeline" / "gate" / "gate.jsonl"
    res = _run(_write_metrics(tmp_path), out)
    assert res.returncode == 0, res.stderr
    blob = out.read_text(encoding="utf-8")
    assert PRIVATE not in blob
    for row in _read(out):
        assert "reason" not in row and "note" not in row and "rec_revised" not in row


def test_only_allowlisted_columns_are_written(tmp_path: Path) -> None:
    out = tmp_path / "gate.jsonl"
    assert _run(_write_metrics(tmp_path), out).returncode == 0
    for row in _read(out):
        allowed = set(gp._COMMON) | set(gp._KEPT[row["event"]])
        if row["event"] == "gate_item":
            allowed.add("rec_original")
        assert set(row) == allowed
    start, item, record, amend = _read(out)
    assert start["git_head"] == "git-head-fixture" and start["gate_sha12"] == "gate-sha12-fixture"
    assert item["item"] == "alpha-20261127.md" and item["decision"] == "adopt"
    assert item["content_hash"] == "h1" and item["approver"] == "Owner Name"
    assert item["recommender"] is None  # a key the row lacks is null
    assert record["insight_rejected"] == "2" and record["skills_total"] == "53"
    assert "self_regulation_verdict" not in record and "approval_channel" not in record
    # the amend row is its own row, with the count columns only and no note
    assert set(amend) == set(gp._COMMON) | set(gp._COUNTS)
    assert amend["insight_adopted"] == "9" and amend["run_id"] == record["run_id"]
    assert "note" not in amend and "approver" not in amend


def test_rec_original_keeps_the_prefix_and_drops_the_prose(tmp_path: Path) -> None:
    out = tmp_path / "gate.jsonl"
    assert _run(_write_metrics(tmp_path), out).returncode == 0
    (item,) = [r for r in _read(out) if r["event"] == "gate_item"]
    assert item["rec_original"] == "hold"
    assert PRIVATE not in out.read_text(encoding="utf-8")


def test_rec_revised_without_the_prefix_gives_null(tmp_path: Path) -> None:
    metrics = tmp_path / "m.jsonl"
    rows = [
        {"ts": "t1", "run_id": "g", "event": "gate_item", "rec_revised": f"Hold: {PRIVATE}"},
        {"ts": "t2", "run_id": "g", "event": "gate_item", "rec_revised": f"{PRIVATE} hold->adopt"},
        {"ts": "t3", "run_id": "g", "event": "gate_item"},
    ]
    metrics.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    out = tmp_path / "gate.jsonl"
    assert _run(metrics, out).returncode == 0
    assert [r["rec_original"] for r in _read(out)] == [None, None, None]
    assert PRIVATE not in out.read_text(encoding="utf-8")


def test_a_non_finite_number_is_null_and_the_output_is_strict_json(tmp_path: Path) -> None:
    metrics = tmp_path / "m.jsonl"
    metrics.write_text(
        '{"ts": "t", "run_id": "g", "event": "gate_record", "insight_adopted": NaN,'
        ' "insight_rejected": Infinity, "insight_held": 1.5}\n',
        encoding="utf-8",
    )
    out = tmp_path / "gate.jsonl"
    res = _run(metrics, out)
    assert res.returncode == 0, res.stderr
    blob = out.read_text(encoding="utf-8")
    assert "NaN" not in blob and "Infinity" not in blob
    (row,) = [json.loads(blob, parse_constant=lambda c: pytest.fail(f"non-strict {c}"))]
    assert row["insight_adopted"] is None and row["insight_rejected"] is None
    assert row["insight_held"] == 1.5


def test_only_the_four_gate_events_are_written_in_ts_order(tmp_path: Path) -> None:
    out = tmp_path / "gate.jsonl"
    assert _run(_write_metrics(tmp_path), out).returncode == 0
    rows = _read(out)
    events = [r["event"] for r in rows]
    assert events == ["gate_start", "gate_item", "gate_record", "gate_record_amend"]
    assert [r["ts"] for r in rows] == sorted(r["ts"] for r in rows)


def test_the_same_log_gives_the_same_bytes(tmp_path: Path) -> None:
    metrics = _write_metrics(tmp_path)
    first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    assert _run(metrics, first).returncode == 0
    assert _run(metrics, second).returncode == 0
    assert first.read_bytes() == second.read_bytes()
    assert _run(metrics, first).returncode == 0  # rewriting in place changes nothing
    assert first.read_bytes() == second.read_bytes()


def test_broken_lines_are_skipped_and_counted_on_stderr(tmp_path: Path) -> None:
    broken = 'not json\n["a list"]\n{"event": "gate_item", "item": "x"}\n'
    out = tmp_path / "gate.jsonl"
    res = _run(_write_metrics(tmp_path, broken), out)
    assert res.returncode == 0, res.stderr
    assert "skipped 3 malformed line(s)" in res.stderr
    assert "gate-projection: rows=4 malformed=3" in res.stdout
    assert len(_read(out)) == 4


def test_a_non_scalar_value_in_a_listed_column_is_null(tmp_path: Path) -> None:
    metrics = tmp_path / "m.jsonl"
    row = {"ts": "t", "run_id": "g", "event": "gate_item", "item": {"body": PRIVATE}}
    metrics.write_text(json.dumps(row) + "\n", encoding="utf-8")
    out = tmp_path / "gate.jsonl"
    assert _run(metrics, out).returncode == 0
    assert _read(out)[0]["item"] is None
    assert PRIVATE not in out.read_text(encoding="utf-8")


def test_no_metrics_file_is_a_skip(tmp_path: Path) -> None:
    out = tmp_path / "o"
    assert gp.main(["--metrics", str(tmp_path / "none"), "--out", str(out)]) == 0
    assert not out.exists()
