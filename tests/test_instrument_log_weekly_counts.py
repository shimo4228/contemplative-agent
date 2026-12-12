"""P2-05.3: the relevance and comment-outcomes projections publish only weekly counts."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import comment_outcomes_weekly_projection as cop  # noqa: E402  # pyright: ignore[reportMissingImports]
import relevance_label_set as rls  # noqa: E402  # pyright: ignore[reportMissingImports]
import relevance_weekly_projection as rwp  # noqa: E402  # pyright: ignore[reportMissingImports]

MARK = "PRIVATE-MARKER-S67"
# Keys that must never reach a public row (the packet's list plus the rest of each log).
PRIVATE_KEYS = (
    "post_id",
    "comment_id",
    "reply_id",
    "session_id",
    "run_id",
    "content_b64",
    "content_sha256",
    "reply_body_b64",
    "reply_body_sha256",
    "decision_reason",
    "enforce_reason",
    "decision_p",
    "decision_p_top",
    "dedupe_key",
    "ts",
)


def _run(script: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPTS / script), *args],
        capture_output=True,
        text=True,
    )


def _log_counts(stdout: str) -> dict[str, int]:
    """The integer ``key=value`` fields of the one-line log a projection prints on success."""
    (line,) = [ln for ln in stdout.splitlines() if ln.strip()]
    pairs = (token.split("=", 1) for token in line.split() if "=" in token)
    return {key: int(value) for key, value in pairs}


def _read(out: Path) -> list[dict]:
    return [json.loads(ln) for ln in out.read_text(encoding="utf-8").splitlines()]


def _all_keys(value: object) -> set[str]:
    """Every key at any depth of a decoded JSON value."""
    if isinstance(value, dict):
        keys = set(value)
        for child in value.values():
            keys |= _all_keys(child)
        return keys
    if isinstance(value, list):
        return set().union(*(_all_keys(child) for child in value)) if value else set()
    return set()


def _b64_bundle(name: str) -> dict:
    return {
        f"{name}_b64": MARK,
        f"{name}_sha256": MARK,
        f"{name}_bytes": MARK,
        f"{name}_encoding": MARK,
        f"{name}_truncated": MARK,
    }


# --- relevance, weekly -------------------------------------------------------


def _relevance_row(p_top: object = 0.5, **over: object) -> dict:
    """A row with every key the production writer emits (relevance_gate.py::_write_row)."""
    row: dict = {
        "ts": "2026-11-27T03:00:00+00:00",
        "post_id": MARK,
        "domain_source": MARK,
        "source": "feed",
        "decision_backend": MARK,
        "decision_model": MARK,
        "decision_reason": "answered",
        "decision_p": [0.1, 0.2, 0.3, 0.4],
        "decision_p_top": p_top,
        "decision_expected_level": 2.0,
        "decision_latency_ms": 12,
        "gate_source": "score4",
        "enforce_gate": True,
        "enforce_reason": "enforced",
        "enforce_threshold": 0.3,
        "session_id": MARK,
        "run_id": MARK,
        **_b64_bundle("content"),
    }
    row.update(over)
    return row


def _write_days(log_dir: Path, days: dict[str, list[dict]], extra: str = "") -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    for day, rows in days.items():
        (log_dir / f"relevance-{day}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows) + extra,
            encoding="utf-8",
        )
    return log_dir


def _relevance(log_dir: Path, out: Path) -> subprocess.CompletedProcess[str]:
    return _run("relevance_weekly_projection.py", "--log-dir", str(log_dir), "--out", str(out))


def _relevance_days() -> dict[str, list[dict]]:
    """Sat 11-21 and Fri 11-27 form the week ending 11-27; Sat 11-28 opens the next week."""
    row = _relevance_row
    return {
        "2026-11-21": [
            row(0.01),
            row(0.05, enforce_gate=False),  # a lower edge belongs to its band
            row(0.3, source="seed"),  # the gate's cut: p3, beside the passed posts
            row(0.95, source="reply"),
            # shadow era: no source key, live gate, no enforcement
            {
                k: v
                for k, v in row(0.29, gate_source="live", enforce_gate=None).items()
                if k != "source"
            },
        ],
        "2026-11-27": [
            row(
                None,
                decision_reason=f"backend_exception {MARK}",
                enforce_gate=None,
                gate_source="fail_closed",
                enforce_reason="enforce_backend_null",
            ),
            row(True, source=f"elsewhere-{MARK}"),  # a boolean P(top) is in no band
            row(0.7, enforce_gate=f"{MARK}"),
            {k: v for k, v in row(0.5).items() if k not in ("decision_reason", "enforce_gate")},
        ],
        "2026-11-28": [row(0.5)],
    }


def test_relevance_no_column_outside_the_allowlist_reaches_the_output(tmp_path: Path) -> None:
    out = tmp_path / "pipeline" / "instrument-logs" / "relevance-weekly.jsonl"
    res = _relevance(_write_days(tmp_path / "logs", _relevance_days()), out)
    assert res.returncode == 0, res.stderr
    assert MARK not in out.read_text(encoding="utf-8")
    (row,) = _read(out)
    assert set(row) == set(rwp.COLUMNS)
    assert _all_keys(row).isdisjoint(PRIVATE_KEYS)
    assert row["week_end"] == "2026-11-27"
    assert row["rows"] == 9
    assert row["by_source"] == {"feed": 6, "seed": 1, "reply": 1, "other": 1}
    assert row["by_verdict"] == {
        "answered_pass": 4,
        "answered_block": 1,
        "answered_no_verdict": 2,
        "not_answered_no_verdict": 2,
    }
    assert row["p_top_bands"] == {
        "p0_lt0.05": 1,
        "p1_0.05-0.2": 1,
        "p2_0.2-0.3": 1,
        "p3_0.3-0.7": 2,
        "p4_ge0.7": 2,
    }
    assert row["rows"] - sum(row["p_top_bands"].values()) == 2  # the null and the boolean


def test_relevance_bands_are_the_label_set_strata() -> None:
    assert rwp.P_TOP_BANDS == rls.P_TOP_STRATA
    assert rwp.band_of(0.3) == "p3_0.3-0.7"
    assert rwp.band_of(0.2999) == "p2_0.2-0.3"
    for value in (None, True, "0.5", math.nan, math.inf, [0.5]):
        assert rwp.band_of(value) is None, value


def test_relevance_non_finite_p_top_is_in_no_band_and_output_is_strict(tmp_path: Path) -> None:
    log_dir = _write_days(
        tmp_path / "logs", {"2026-11-27": [_relevance_row(0.5)], "2026-11-28": []}
    )
    day = log_dir / "relevance-2026-11-27.jsonl"
    day.write_text(
        day.read_text(encoding="utf-8").replace('"decision_p_top": 0.5', '"decision_p_top": NaN'),
        encoding="utf-8",
    )
    out = tmp_path / "o.jsonl"
    assert _relevance(log_dir, out).returncode == 0
    (row,) = _read(out)
    assert row["rows"] == 1 and sum(row["p_top_bands"].values()) == 0
    assert "NaN" not in out.read_text(encoding="utf-8")


def test_relevance_weeks_run_saturday_to_friday_and_the_open_week_is_withheld(
    tmp_path: Path,
) -> None:
    assert rwp.week_end(date(2026, 11, 21)) == date(2026, 11, 27)  # Saturday
    assert rwp.week_end(date(2026, 11, 27)) == date(2026, 11, 27)  # Friday
    assert rwp.week_end(date(2026, 11, 28)) == date(2026, 12, 4)
    days = {
        "2026-11-20": [_relevance_row(0.5)],
        "2026-11-21": [_relevance_row(0.5)],
        "2026-11-27": [_relevance_row(0.5)],
    }
    out = tmp_path / "o.jsonl"
    assert _relevance(_write_days(tmp_path / "logs", days), out).returncode == 0
    # the log ends on Friday 11-27, so that week may still grow: only 11-20's week goes out
    assert [(r["week_end"], r["rows"]) for r in _read(out)] == [("2026-11-20", 1)]


def test_relevance_broken_lines_and_foreign_files_are_not_read_silently(tmp_path: Path) -> None:
    log_dir = _write_days(tmp_path / "logs", _relevance_days(), extra='not json\n["a list"]\n')
    (log_dir / f"relevance-{MARK}.jsonl").write_text(
        json.dumps(_relevance_row(0.5, source=MARK)) + "\n", encoding="utf-8"
    )
    (log_dir / "relevance-cache.json").write_text("{}", encoding="utf-8")
    out = tmp_path / "o.jsonl"
    res = _relevance(log_dir, out)
    assert res.returncode == 0, res.stderr
    assert _log_counts(res.stdout) == {"weeks": 1, "malformed": 4}  # 2 per closed-week file
    assert res.stderr.strip()  # the skip is said on stderr too
    assert _read(out)[0]["rows"] == 9
    assert MARK not in out.read_text(encoding="utf-8")


def test_relevance_the_same_files_give_the_same_bytes(tmp_path: Path) -> None:
    log_dir = _write_days(tmp_path / "logs", _relevance_days())
    first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    assert _relevance(log_dir, first).returncode == 0
    assert _relevance(log_dir, second).returncode == 0
    assert first.read_bytes() == second.read_bytes()
    assert _relevance(log_dir, first).returncode == 0  # rewriting in place changes nothing
    assert first.read_bytes() == second.read_bytes()


def test_relevance_no_log_files_is_a_skip(tmp_path: Path) -> None:
    out = tmp_path / "o"
    assert rwp.main(["--log-dir", str(tmp_path / "none"), "--out", str(out)]) == 0
    (tmp_path / "empty").mkdir()
    assert rwp.main(["--log-dir", str(tmp_path / "empty"), "--out", str(out)]) == 0
    assert not out.exists()


# --- comment outcomes, weekly ------------------------------------------------


def _state(comment_id: str, ts: str, has_reply: object, **over: object) -> dict:
    """A comment_state row with every key the writer emits (comment_outcomes.py)."""
    row: dict = {
        "kind": "comment_state",
        "ts": ts,
        "post_id": MARK,
        "comment_id": comment_id,
        "upvotes": 3,
        "reply_count": 1 if has_reply else 0,
        "has_reply": has_reply,
        "max_depth": 1,
        "dedupe_key": MARK,
        "session_id": MARK,
        "run_id": MARK,
    }
    row.update(over)
    return row


def _reply(comment_id: str, ts: str) -> dict:
    return {
        "kind": "reply",
        "ts": ts,
        "post_id": MARK,
        "comment_id": comment_id,
        "reply_id": MARK,
        "depth": 1,
        "by_self": False,
        "dedupe_key": MARK,
        "session_id": MARK,
        "run_id": MARK,
        **_b64_bundle("reply_body"),
    }


def _write_outcomes(tmp_path: Path, rows: list[dict], extra: str = "") -> Path:
    log = tmp_path / "comment-outcomes.jsonl"
    log.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows) + extra,
        encoding="utf-8",
    )
    return log


def _outcomes(log: Path, out: Path) -> subprocess.CompletedProcess[str]:
    return _run("comment_outcomes_weekly_projection.py", "--log", str(log), "--out", str(out))


def _outcome_rows() -> list[dict]:
    """Week ending Fri 11-27 (Sat 11-21 .. Fri 11-27, UTC), then the open week from 11-28."""
    return [
        _state(f"c1-{MARK}", "2026-11-21T00:10:00+00:00", False),
        _reply(f"c1-{MARK}", "2026-11-22T00:00:00+00:00"),
        # c1's later state: replied; it stays in its first week, with the latest outcome
        _state(f"c1-{MARK}", "2026-11-29T00:00:00+00:00", True),
        _state(f"c2-{MARK}", "2026-11-27T23:59:59+00:00", False),
        # 11-28 01:00 at +09:00 is 11-27 16:00 UTC: the closed week
        _state(f"c3-{MARK}", "2026-11-28T01:00:00+09:00", True),
        # 11-28 UTC: the open week, withheld
        _state(f"c4-{MARK}", "2026-11-28T00:00:01+00:00", True),
        # in the week before: one comment, two rows, counted once
        _state(f"c5-{MARK}", "2026-11-14T00:00:00", True),
        _state(f"c5-{MARK}", "2026-11-15T00:00:00", True),
    ]


def test_outcomes_no_column_outside_the_allowlist_reaches_the_output(tmp_path: Path) -> None:
    out = tmp_path / "pipeline" / "instrument-logs" / "comment-outcomes-weekly.jsonl"
    res = _outcomes(_write_outcomes(tmp_path, _outcome_rows()), out)
    assert res.returncode == 0, res.stderr
    assert MARK not in out.read_text(encoding="utf-8")
    rows = _read(out)
    for row in rows:
        assert set(row) == set(cop.COLUMNS)
        assert _all_keys(row).isdisjoint(PRIVATE_KEYS)
        assert set(row["by_outcome"]) == set(cop.OUTCOMES)
    assert rows == [
        {"week_end": "2026-11-20", "by_outcome": {"no_reply": 0, "replied": 1}},
        {"week_end": "2026-11-27", "by_outcome": {"no_reply": 1, "replied": 2}},
    ]


def test_outcomes_the_latest_state_in_file_order_decides(tmp_path: Path) -> None:
    rows = [
        _state("a", "2026-11-21T00:00:00+00:00", True),
        _state("a", "2026-11-22T00:00:00+00:00", False),  # later row wins, as the reading
        _state("b", "2026-11-21T00:00:00+00:00", 1),  # truthy, as bool(has_reply)
        _state("c", "2026-11-21T00:00:00+00:00", None),
        _reply("z", "2026-12-01T00:00:00+00:00"),  # any kind closes the week by its date
    ]
    out = tmp_path / "o.jsonl"
    assert _outcomes(_write_outcomes(tmp_path, rows), out).returncode == 0
    assert _read(out) == [{"week_end": "2026-11-27", "by_outcome": {"no_reply": 2, "replied": 1}}]


def test_outcomes_a_comment_belongs_to_the_week_of_its_earliest_ts(tmp_path: Path) -> None:
    rows = [
        # file order is not time order: the later observation is written first
        _state("late-first", "2026-11-28T00:00:00+00:00", True),
        _state("late-first", "2026-11-27T12:00:00+00:00", True),
        # +09:00 makes this line the earlier instant though its text sorts later
        _state("offset", "2026-11-28T08:00:00+00:00", False),
        _state("offset", "2026-11-28T08:59:00+09:00", False),
        _reply("z", "2026-12-05T00:00:00+00:00"),  # closes both weeks
    ]
    out = tmp_path / "o.jsonl"
    assert _outcomes(_write_outcomes(tmp_path, rows), out).returncode == 0
    assert _read(out) == [
        {"week_end": "2026-11-27", "by_outcome": {"no_reply": 1, "replied": 1}},
    ]


def test_outcomes_week_boundaries_follow_the_utc_ts() -> None:
    assert cop.utc_day("2026-11-28T01:00:00+09:00") == date(2026, 11, 27)
    assert cop.utc_day("2026-11-28T00:00:00") == date(2026, 11, 28)  # naive is UTC
    assert cop.utc_day("2026-11-28T00:00:00Z") == date(2026, 11, 28)
    assert cop.utc_day("yesterday") is None and cop.utc_day(17) is None
    assert cop.week_end(date(2026, 11, 21)) == date(2026, 11, 27)
    assert cop.week_end(date(2026, 11, 28)) == date(2026, 12, 4)


def test_outcomes_broken_lines_are_counted(tmp_path: Path) -> None:
    rows = [
        *_outcome_rows(),
        _state("", "2026-11-21T00:00:00+00:00", True),
        _state(f"no-ts-{MARK}", f"not a time {MARK}", True),
        {k: v for k, v in _state("x", "2026-11-21T00:00:00+00:00", True).items() if k != "ts"},
    ]
    out = tmp_path / "o.jsonl"
    res = _outcomes(_write_outcomes(tmp_path, rows, 'not json\n["a list"]\n'), out)
    assert res.returncode == 0, res.stderr
    assert _log_counts(res.stdout) == {"weeks": 2, "malformed": 5}
    assert res.stderr.strip()  # the skip is said on stderr too
    assert MARK not in out.read_text(encoding="utf-8")


def test_outcomes_the_same_log_gives_the_same_bytes(tmp_path: Path) -> None:
    log = _write_outcomes(tmp_path, _outcome_rows())
    first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    assert _outcomes(log, first).returncode == 0
    assert _outcomes(log, second).returncode == 0
    assert first.read_bytes() == second.read_bytes()
    assert _outcomes(log, first).returncode == 0
    assert first.read_bytes() == second.read_bytes()


def test_outcomes_no_log_is_a_skip(tmp_path: Path) -> None:
    out = tmp_path / "o"
    assert cop.main(["--log", str(tmp_path / "none"), "--out", str(out)]) == 0
    assert not out.exists()


# --- wiring ------------------------------------------------------------------


def test_the_sync_runs_the_weekly_count_projections_after_the_gate_projection() -> None:
    sync = (SCRIPTS / "sync-research-data.sh").read_text(encoding="utf-8")
    gate = sync.index('"$SCRIPT_DIR/gate_projection.py"')
    for script, out in (
        ("relevance_weekly_projection.py", "relevance-weekly.jsonl"),
        ("comment_outcomes_weekly_projection.py", "comment-outcomes-weekly.jsonl"),
    ):
        call = sync.index(f'python3 -I "$SCRIPT_DIR/{script}"')
        assert call > gate, script
        block = sync[call : call + 400]
        assert f'"$DATA_REPO/pipeline/instrument-logs/{out}"' in block, script
        assert "WARNING:" in block, script
