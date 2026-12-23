"""Instruments-only mode of weekly-pipeline.sh (P2-02.2).

With the report stage not requested and no canonical report for the week, the
deterministic stages still complete: `claude` is not required, the chain ends
`ok`, and `REPORT_ABSENT` says why there is no report. Promote / ledger /
spawn stages (which only exist around a report) do not fire. A run that DID
ask for the session keeps the hard requirement (covered by the sibling suites).

D-1..D-3 pin stage 6b's data-repo half (RFC-0067 P3-05.1) in the same mode: with
a checkout the scan reads it, without one the output is the plain scan's and the
audit row says ``data_repo=absent``. The checkout is always a synthetic one.

macOS-only marker matches the other weekly-pipeline shell suites (BSD date).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_weekly_pipeline_valuelayer_shell as vl  # noqa: E402

pytestmark = pytest.mark.skipif(
    sys.platform != "darwin", reason="weekly-pipeline.sh uses BSD stat/date"
)


def _env_without_claude(tmp_path: Path, stages: str) -> dict:
    env = vl._make_env(tmp_path, approval_audit_lines=[vl._identity_line(3)])
    home = Path(env["MOLTBOOK_HOME"])
    (home / "reports" / "analysis" / f"weekly-{vl.LIVE_END_DATE}.md").unlink()
    (tmp_path / "bin" / "claude").unlink()
    # Drop every PATH entry that provides a real `claude`: the point is that
    # the chain does not need one.
    kept = [d for d in env["PATH"].split(os.pathsep) if d and not (Path(d) / "claude").exists()]
    env["PATH"] = os.pathsep.join(kept)
    env["MOLTBOOK_PIPELINE_STAGES"] = stages
    return env


def _stage_rows(env: dict) -> list[tuple[str, str, str | None]]:
    return [
        (e["stage"], e["result"], e.get("reason"))
        for e in vl._audit_events(env)
        if e.get("event") == "stage_result"
    ]


def test_i1_no_report_stage_and_no_claude_still_ends_ok(tmp_path: Path):
    env = _env_without_claude(tmp_path, "valuelayer,deadcode,docsscan")
    proc = subprocess.run(
        ["bash", str(vl.SCRIPT), "--end-date", vl.LIVE_END_DATE],
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert proc.returncode == 0, proc.stderr
    ends = [e for e in vl._audit_events(env) if e.get("event") == "chain_end"]
    assert ends and ends[-1]["result"] == "ok" and ends[-1]["report"] == "none"
    assert "REPORT_ABSENT" in vl._chain_reasons(env)
    rows = _stage_rows(env)
    assert ("report", "skipped", "REPORT_ABSENT") in rows
    assert not [r for r in rows if r[2] in ("REPORT_MISSING", "PREFLIGHT_MISSING_BIN")]
    # Nothing that exists only around a report ran.
    assert not [r for r in rows if r[0] in ("promote", "ledger", "sample_splice", "diagnosis")]
    assert not (
        Path(env["MOLTBOOK_HOME"]) / "reports" / "analysis" / f"weekly-{vl.LIVE_END_DATE}.md"
    ).exists()


def test_i2_skip_report_with_no_existing_report_is_the_same_shape(tmp_path: Path):
    env = _env_without_claude(tmp_path, "valuelayer")
    proc = vl._run(env, vl.LIVE_END_DATE)  # passes --skip-report
    assert proc.returncode == 0, proc.stderr
    assert "REPORT_ABSENT" in vl._chain_reasons(env)
    assert ("report", "skipped", "REPORT_ABSENT") in _stage_rows(env)


def test_i3_an_existing_report_is_an_ordinary_skip_not_absent(tmp_path: Path):
    env = _env_without_claude(tmp_path, "valuelayer")
    report = Path(env["MOLTBOOK_HOME"]) / "reports" / "analysis" / f"weekly-{vl.LIVE_END_DATE}.md"
    report.write_text("# report\n\nbody\n", encoding="utf-8")
    proc = vl._run(env, vl.LIVE_END_DATE)
    assert proc.returncode == 0, proc.stderr
    assert "REPORT_ABSENT" not in vl._chain_reasons(env)
    assert ("report", "skipped", None) in _stage_rows(env)


def _make_data_repo(tmp_path: Path, *, git: bool) -> Path:
    """A synthetic data repo whose only defect is one banned phrase in DATACARD.md."""
    repo = tmp_path / "data-repo"
    (repo / "views").mkdir(parents=True)
    if git:
        (repo / ".git").mkdir()
    for name in ("NOTICE", "CITATION.cff", ".zenodo.json", "llms.txt", "README.md", "README.ja.md"):
        (repo / name).write_text("clean\n", encoding="utf-8")
    (repo / "DATACARD.md").write_text("clean\nno restriction\n", encoding="utf-8")
    (repo / "graph.jsonld").write_text(json.dumps({"@graph": []}), encoding="utf-8")
    return repo


def _docsscan(env: dict) -> tuple[dict, dict]:
    """Run stage 6b alone; return (output JSON, its stage_result audit row)."""
    proc = vl._run(env, vl.LIVE_END_DATE)
    assert proc.returncode == 0, proc.stderr
    out = (
        Path(env["MOLTBOOK_HOME"])
        / "pipeline"
        / "docs-consistency"
        / f"docs-consistency-{vl.LIVE_END_DATE}.json"
    )
    (row,) = vl._stage_events(env, "docsscan")
    return json.loads(out.read_text(encoding="utf-8")), row


def _plain_scan() -> dict:
    """What the scan prints with no --data-repo flag at all."""
    root = vl.SCRIPT.parent.parent
    proc = subprocess.run(
        [sys.executable, str(root / "scripts" / "docs_consistency_scan.py"), "--repo", str(root)],
        capture_output=True,
        text=True,
        timeout=300,
        check=True,
    )
    return json.loads(proc.stdout)


def test_d1_a_data_repo_checkout_is_scanned_and_its_finding_lands_in_the_json(tmp_path: Path):
    env = _env_without_claude(tmp_path, "docsscan")
    env["MOLTBOOK_DATA_REPO"] = str(_make_data_repo(tmp_path, git=True))
    data, row = _docsscan(env)
    from_data = [f for f in data["findings"] if f["check"].startswith("data_")]
    assert [(f["check"], f["file"], f["line"]) for f in from_data] == [
        ("data_stale_claim", "DATACARD.md", 2)
    ]
    assert not [e for e in data["errors"] if e["check"].startswith("data_")]
    # The repo's own half is untouched: only the data finding was added.
    plain = _plain_scan()
    assert [f for f in data["findings"] if f not in from_data] == plain["findings"]
    assert data["count"] == plain["count"] + 1
    assert (row["result"], row["data_repo"]) == ("ok", "checked")
    assert row["findings"] == str(data["count"])


@pytest.mark.parametrize("exists", [False, True], ids=["no_dir", "dir_without_git"])
def test_d2_without_a_checkout_the_output_is_the_plain_scan_and_the_audit_says_absent(
    tmp_path: Path, exists: bool
):
    env = _env_without_claude(tmp_path, "docsscan")
    if exists:
        env["MOLTBOOK_DATA_REPO"] = str(_make_data_repo(tmp_path, git=False))
    data, row = _docsscan(env)
    assert data == _plain_scan()
    assert (row["result"], row["data_repo"]) == ("ok", "absent")
    assert "DOCSCAN_FAIL" not in vl._chain_reasons(env)


def test_d3_unset_variable_falls_back_to_the_default_under_home(tmp_path: Path):
    """The same default as weekly-analysis.sh: $HOME/MyAI_Lab/contemplative-agent-data."""
    env = _env_without_claude(tmp_path, "docsscan")
    del env["MOLTBOOK_DATA_REPO"]
    fake_home = tmp_path / "fakehome"
    (fake_home / "MyAI_Lab").mkdir(parents=True)
    _make_data_repo(tmp_path, git=True).rename(fake_home / "MyAI_Lab" / "contemplative-agent-data")
    env["HOME"] = str(fake_home)
    data, row = _docsscan(env)
    assert row["data_repo"] == "checked"
    assert [f["file"] for f in data["findings"] if f["check"].startswith("data_")] == [
        "DATACARD.md"
    ]
