"""Tests for scripts/skills_index.py (P2-05.8): row count, columns, privacy."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import skills_index as si  # noqa: E402  # pyright: ignore[reportMissingImports]


def _skill(d: Path, stem: str, name: str, extra: str = "") -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{stem}.md").write_text(
        f'---\nname: {name}\ndescription: "secret body words"\norigin: auto-extracted\n{extra}---\n\n# T\nbody\n'
    )


def _audit(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def _fixture(tmp: Path) -> tuple[Path, Path, Path]:
    skills, archive, audit = tmp / "skills", tmp / "archive", tmp / "audit.jsonl"
    _skill(skills, "alpha-20260701", "alpha")
    _skill(skills, "beta", "beta-renamed")
    _skill(archive, "old-one", "old-one", "superseded_by: alpha\n")
    _audit(
        audit,
        [
            {
                "ts": "2026-07-01T00:00:00Z",
                "path": "/Users/x/skills/alpha-20260701.md",
                "decision": "approved",
                "source": "stage-adopted-names",
                "reason": "PRIVATE REASON",
            },
            {
                "ts": "2026-07-09T00:00:00Z",
                "path": "skills/alpha-20260701.md",
                "decision": "approved",
                "source": "direct",
            },
            {
                "ts": "2026-08-01T00:00:00Z",
                "path": "skills/old-one.md",
                "decision": "approved",
                "source": "direct-archive",
            },
            {
                "ts": "2026-08-02T00:00:00Z",
                "path": "skills/beta.md",
                "decision": "rejected",
                "source": "stage-rejected-names",
            },
        ],
    )
    return skills, archive, audit


def test_row_count_is_live_plus_retired(tmp_path: Path) -> None:
    skills, archive, audit = _fixture(tmp_path)
    live, retired = si.build(skills, archive, audit)
    assert len(live) + len(retired) == len(list(skills.glob("*.md"))) + len(
        list(archive.glob("*.md"))
    )
    assert [r["stem"] for r in live] == ["alpha-20260701", "beta"]
    assert [r["name"] for r in live] == ["alpha", "beta-renamed"]  # name != stem is kept visible


def test_adoption_columns_from_audit(tmp_path: Path) -> None:
    skills, archive, audit = _fixture(tmp_path)
    live, retired = si.build(skills, archive, audit)
    alpha, beta = live
    assert alpha["adopted_at"] == "2026-07-01T00:00:00Z"  # earliest adopting row
    assert alpha["source"] == "stage-adopted-names"
    assert beta["adopted_at"] is None and beta["adopted_at_reason"] == "no_audit_row"
    assert retired == [
        {
            "stem": "old-one",
            "name": "old-one",
            "status": "archived",
            "retired_at": "2026-08-01T00:00:00Z",
            "superseded_by": "alpha",
        }
    ]


def test_outputs_carry_no_body_or_reason(tmp_path: Path) -> None:
    skills, archive, audit = _fixture(tmp_path)
    res = subprocess.run(
        [
            sys.executable,
            "-I",
            str(SCRIPTS / "skills_index.py"),
            "--skills",
            str(skills),
            "--archive",
            str(archive),
            "--audit",
            str(audit),
            "--out-md",
            str(skills / "INDEX.md"),
            "--out-json",
            str(tmp_path / "p" / "idx.json"),
        ],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr
    assert "live=2 retired=1 rows=3 skills/*.md=2" in res.stdout
    blob = (skills / "INDEX.md").read_text() + (tmp_path / "p" / "idx.json").read_text()
    assert "secret body words" not in blob and "PRIVATE REASON" not in blob
    assert "/Users/" not in blob
    # a second run does not count its own INDEX.md as a skill
    again = subprocess.run(
        [
            sys.executable,
            "-I",
            str(SCRIPTS / "skills_index.py"),
            "--skills",
            str(skills),
            "--out-md",
            str(skills / "INDEX.md"),
            "--out-json",
            str(tmp_path / "p" / "idx.json"),
        ],
        capture_output=True,
        text=True,
    )
    assert again.returncode == 0 and "skills/*.md=2" in again.stdout


def test_no_archive_no_audit_still_works(tmp_path: Path) -> None:
    skills = tmp_path / "skills"
    _skill(skills, "a", "a")
    live, retired = si.build(skills, None, None)
    assert len(live) == 1 and retired == []


def test_names_map_rows_equal_live_plus_retired(tmp_path: Path) -> None:
    """P3-05.9: skill-names.json has one row per skills/*.md and per retired file."""
    skills, archive, audit = _fixture(tmp_path)
    out_names = tmp_path / "p" / "skill-names.json"
    res = subprocess.run(
        [
            sys.executable,
            "-I",
            str(SCRIPTS / "skills_index.py"),
            "--skills",
            str(skills),
            "--archive",
            str(archive),
            "--audit",
            str(audit),
            "--out-md",
            str(skills / "INDEX.md"),
            "--out-json",
            str(tmp_path / "p" / "idx.json"),
            "--out-names",
            str(out_names),
        ],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr
    names = json.loads(out_names.read_text())
    n_md = len([f for f in skills.glob("*.md") if f.name != "INDEX.md"])
    assert len(names["rows"]) == n_md + len(list(archive.glob("*.md")))
    # a dormant name: from pipeline/never-selected resolves to a file under skills/
    assert names["by_name"]["beta-renamed"] == ["beta"]
    assert (skills / f"{names['by_name']['beta-renamed'][0]}.md").is_file()
    assert names["by_name"]["old-one"] == ["old-one"]
    assert "secret body words" not in out_names.read_text()


def test_generated_by_comes_from_frontmatter(tmp_path: Path) -> None:
    skills = tmp_path / "skills"
    _skill(skills, "a", "a", "generated_by: some-model:tag\n")
    _skill(skills, "b", "b")
    live, _ = si.build(skills, None, None)
    assert [r["generated_by"] for r in live] == ["some-model:tag", None]


# --- selected_90d (P2-05.8, from the skill-selection log) ---------------------

_MARK = "PRIVATE-MARKER-S67"


def _sel(selected: list[str], catalog: list[str], kind: str | None = "selection") -> dict:
    row: dict = {
        "kind": kind,
        "selected": selected,
        "catalog_names": catalog,
        "rejected_names": [_MARK],
        "comment_id": _MARK,
        "session_id": _MARK,
        "run_id": _MARK,
        "prompt_b64": _MARK,
        "output_b64": _MARK,
    }
    if kind is None:
        del row["kind"]  # the format before RFC-0028
    return row


def _sel_days(log_dir: Path, days: dict[str, list[dict]], extra: str = "") -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    for day, rows in days.items():
        (log_dir / f"skill-selection-{day}.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in rows) + extra
        )
    return log_dir


def _sel_fixture(tmp: Path) -> tuple[Path, Path]:
    """Newest log day 2026-12-12, so the window is 2026-09-14 .. 2026-12-12."""
    skills = tmp / "skills"
    _skill(skills, "alpha-20260701", "alpha")
    _skill(skills, "beta", "beta-renamed")
    _skill(skills, "gamma", "gamma")
    catalog = ["alpha", "beta-renamed", "gamma"]
    logs = _sel_days(
        tmp / "logs",
        {
            "2026-09-13": [_sel(["alpha"], catalog)],  # day 91 back: outside
            "2026-09-14": [_sel(["alpha"], catalog)],  # day 90 back: inside
            "2026-11-01": [
                _sel(["alpha", "beta-renamed"], catalog, kind=None),
                _sel(["beta-renamed"], ["alpha"]),  # not in this row's catalog: not counted
                _sel([f"hallucinated-{_MARK}"], catalog),
                {"kind": "publish", "selected": ["gamma"], "catalog_names": catalog},
            ],
            "2026-12-12": [_sel(["alpha"], catalog)],
        },
    )
    return skills, logs


def test_selected_90d_counts_selection_rows_inside_the_window(tmp_path: Path) -> None:
    skills, logs = _sel_fixture(tmp_path)
    sel = si.selection_counts(logs)
    assert sel is not None
    assert (sel.first_day.isoformat(), sel.last_day.isoformat()) == ("2026-09-14", "2026-12-12")
    assert sel.counts == {"alpha": 3, "beta-renamed": 1}
    live, retired = si.build(skills, None, None, sel)
    by_stem = {r["stem"]: r["selected_90d"] for r in live}
    # matched by name:, not stem; a live skill no row chose is 0
    assert by_stem == {"alpha-20260701": 3, "beta": 1, "gamma": 0}
    assert retired == []


def test_selected_90d_window_ends_on_the_newest_log_day(tmp_path: Path) -> None:
    skills, logs = _sel_fixture(tmp_path)
    _sel_days(logs, {"2026-12-13": []})  # one more (empty) day moves the window by one
    sel = si.selection_counts(logs)
    assert sel is not None and sel.first_day.isoformat() == "2026-09-15"
    assert sel.counts == {"alpha": 2, "beta-renamed": 1}


def test_selected_90d_is_null_without_a_selection_log(tmp_path: Path) -> None:
    skills, _ = _sel_fixture(tmp_path)
    assert si.selection_counts(None) is None
    assert si.selection_counts(tmp_path / "missing") is None
    (tmp_path / "empty").mkdir()
    assert si.selection_counts(tmp_path / "empty") is None
    live, _ = si.build(skills, None, None, None)
    assert {r["selected_90d"] for r in live} == {None}


def _index_run(skills: Path, logs: Path, out_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-I",
            str(SCRIPTS / "skills_index.py"),
            "--skills",
            str(skills),
            "--out-md",
            str(out_dir / "INDEX.md"),
            "--out-json",
            str(out_dir / "idx.json"),
            "--log-dir",
            str(logs),
        ],
        capture_output=True,
        text=True,
    )


def test_selected_90d_outputs_carry_counts_only_and_repeat_byte_for_byte(tmp_path: Path) -> None:
    skills, logs = _sel_fixture(tmp_path)
    (logs / "skill-selection-2026-12-12.jsonl").write_text(
        (logs / "skill-selection-2026-12-12.jsonl").read_text() + 'not json\n["a list"]\n'
    )
    sel = si.selection_counts(logs)
    assert sel is not None and (sel.malformed, sel.unreadable) == (2, 0)
    first, second = tmp_path / "a", tmp_path / "b"
    res = _index_run(skills, logs, first)
    assert res.returncode == 0, res.stderr
    assert _index_run(skills, logs, second).returncode == 0
    for name in ("INDEX.md", "idx.json"):
        assert (first / name).read_bytes() == (second / name).read_bytes(), name
        assert _MARK not in (first / name).read_text(), name
    data = json.loads((first / "idx.json").read_text())
    assert data["selected_90d_window"] == {"first_day": "2026-09-14", "last_day": "2026-12-12"}
    assert [r["selected_90d"] for r in data["live"]] == [3, 1, 0]
    md = (first / "INDEX.md").read_text()
    assert "| stem | name | origin | adopted_at | source | selected_90d | status |" in md
    assert "2026-09-14 to 2026-12-12" in md


def test_selected_90d_key_mirrors_the_selector_name_derivation(tmp_path: Path) -> None:
    from contemplative_agent.core._io import strip_to_printable
    from contemplative_agent.core.selection_window import _NAME_MAX_CHARS
    from contemplative_agent.core.text_utils import skill_theme

    texts = {
        "quoted": '---\nname: "quoted-name"\ndescription: d\n---\n\n# T\n',
        "single": "---\nname: 'single-quoted'\n---\nbody\n",
        "non-ascii": "---\nname: café-思考-skill\n---\nbody\n",
        "long": "---\nname: " + "x" * 70 + "-é-" + "y" * 30 + "\n---\nbody\n",
        "no-name": "---\ndescription: d\n---\nbody\n",
        "no-frontmatter": "# Title\nbody\n",
        "unclosed": "---\nname: never-closed\nbody\n",
    }
    for stem, text in texts.items():
        expected = strip_to_printable(skill_theme(text, fallback_name=stem)[0], _NAME_MAX_CHARS)
        assert si.catalog_name(text, stem) == expected, stem
    assert si.catalog_name(texts["quoted"], "quoted") == '"quoted-name"'
    assert len(si.catalog_name(texts["long"], "long")) == 79  # cut at 80, then é dropped


def test_selected_90d_counts_a_quoted_and_a_non_ascii_name(tmp_path: Path) -> None:
    skills = tmp_path / "skills"
    skills.mkdir()
    (skills / "q.md").write_text('---\nname: "quoted-name"\n---\nbody\n')
    (skills / "u.md").write_text("---\nname: café\n---\nbody\n")
    # what the selector put in the log for those two files
    catalog = ['"quoted-name"', "caf"]
    logs = _sel_days(
        tmp_path / "logs",
        {"2026-12-12": [_sel(catalog, catalog), _sel(['"quoted-name"'], catalog)]},
    )
    live, _ = si.build(skills, None, None, si.selection_counts(logs))
    assert {r["stem"]: r["selected_90d"] for r in live} == {"q": 2, "u": 1}
    assert {r["stem"]: r["name"] for r in live} == {"q": "quoted-name", "u": "café"}


def test_selected_90d_an_unreadable_log_file_is_counted_and_the_index_still_written(
    tmp_path: Path,
) -> None:
    skills, logs = _sel_fixture(tmp_path)
    (logs / "skill-selection-2026-11-01.jsonl").unlink()
    (logs / "skill-selection-2026-11-01.jsonl").mkdir()  # matches the glob, is_file() is False
    unreadable = logs / "skill-selection-2026-11-02.jsonl"
    unreadable.write_text(json.dumps(_sel(["alpha"], ["alpha"])) + "\n")
    unreadable.chmod(0)
    try:
        if os.access(unreadable, os.R_OK):
            pytest.skip("running with permissions that read a mode-000 file")
        sel = si.selection_counts(logs)
        assert sel is not None and sel.unreadable == 1
        assert sel.counts == {"alpha": 2}  # 09-14 and 12-12; the unreadable day is skipped
        out = tmp_path / "out"
        res = _index_run(skills, logs, out)
        assert res.returncode == 0, res.stderr
        data = json.loads((out / "idx.json").read_text())
        assert [r["selected_90d"] for r in data["live"]] == [2, 0, 0]
        assert (out / "INDEX.md").is_file()
    finally:
        unreadable.chmod(0o644)
