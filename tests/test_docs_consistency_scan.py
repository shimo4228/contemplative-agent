"""Tests for scripts/docs_consistency_scan.py — the weekly docs-consistency intake.

The sixth deterministic intake (ADR-0093) runs over the repo checkout's own
documentation corpus (docs/ + CLAUDE.md + READMEs — all self-authored) and
emits a JSON findings list for the Saturday decision packet. Detection and
repair are separated by construction: the scan is read-only, its output
bypasses the diagnosis→fix LLM stages, and any doc edit stays a human commit
at the Saturday gate.

Checks:
- enja_drift    — an ADR's English canonical committed after its .ja.md pair
- broken_link   — a relative Markdown link whose target does not exist
- notes_ref     — an ADR referencing `.notes/` (gitignored; broken in clones)
- review_when_missing — an in-force English ADR with no `## Review-when`
- freshness     — readings only (age of the block-form FRESHNESS header on
                  docs/CYCLES.md), never findings, no threshold

Fault column (chaos-TDD, ADR-0077 — desired guard behavior asserted first;
the seams are the injectable git-timestamp / commits-behind / git-run
callables):

- F-DOC-1  git lookup fails (no git, not a repo) → errors carry GIT_FAIL,
           the link/notes checks still run, exit stays 0 (partial scan is
           surfaced, not swallowed)
- F-DOC-2  a doc file is unreadable → errors carry FILE_UNREADABLE, the scan
           continues over the remaining files
- F-DOC-3  repo root unusable → abstain (nonzero exit, DOCSCAN_FAIL reason on
           stderr), never an empty "all clean" JSON
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

# scripts/ is not a package; import the module by path.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import docs_consistency_scan as dcs  # noqa: E402  # pyright: ignore[reportMissingImports]


class TestExtractLinks:
    def test_basic_relative_link(self):
        assert dcs.extract_links("see [x](docs/decision-history/0001-a.md) here") == [
            (1, "docs/decision-history/0001-a.md")
        ]

    def test_skips_external_and_anchor_links(self):
        text = "[a](https://example.com) [b](http://x) [c](mailto:x@y) [d](#section)"
        assert dcs.extract_links(text) == []

    def test_strips_fragment_and_title(self):
        text = '[a](README.md#usage) [b](guide.md "the guide")'
        assert dcs.extract_links(text) == [(1, "README.md"), (1, "guide.md")]

    def test_skips_fenced_code_blocks(self):
        text = "```\n[a](missing.md)\n```\n[b](real.md)"
        assert dcs.extract_links(text) == [(4, "real.md")]

    def test_skips_inline_code_spans(self):
        text = "use `[a](fake.md)` but [b](real.md)"
        assert dcs.extract_links(text) == [(1, "real.md")]

    def test_image_links_are_checked(self):
        assert dcs.extract_links("![alt](img/x.png)") == [(1, "img/x.png")]


class TestCheckLinks:
    def test_broken_link_flagged_existing_ok(self, tmp_path: Path):
        (tmp_path / "docs").mkdir()
        (tmp_path / "docs" / "a.md").write_text("[ok](b.md) [bad](missing.md)", encoding="utf-8")
        (tmp_path / "docs" / "b.md").write_text("x", encoding="utf-8")
        findings, errors = dcs.check_links(tmp_path, [Path("docs/a.md")])
        assert errors == []
        assert len(findings) == 1
        assert findings[0]["check"] == "broken_link"
        assert findings[0]["file"] == "docs/a.md"
        assert "missing.md" in findings[0]["detail"]

    def test_directory_target_resolves(self, tmp_path: Path):
        (tmp_path / "docs" / "decision-history").mkdir(parents=True)
        (tmp_path / "docs" / "a.md").write_text("[adr](decision-history/)", encoding="utf-8")
        findings, errors = dcs.check_links(tmp_path, [Path("docs/a.md")])
        assert findings == [] and errors == []

    def test_target_escaping_the_repo_root_is_broken(self, tmp_path: Path):
        # An ../-escape that happens to exist on the host is still broken in
        # every clone — existence outside the checkout must not pass
        # (2026-08-14 codex review P2).
        (tmp_path / "outside.md").write_text("host-only", encoding="utf-8")
        repo = tmp_path / "repo"
        (repo / "docs").mkdir(parents=True)
        (repo / "docs" / "a.md").write_text("[esc](../../outside.md)", encoding="utf-8")
        findings, errors = dcs.check_links(repo, [Path("docs/a.md")])
        assert errors == []
        assert len(findings) == 1
        assert "outside the repository" in findings[0]["detail"]

    def test_f_doc_2_unreadable_file_surfaces_and_continues(self, tmp_path: Path):
        (tmp_path / "docs").mkdir()
        (tmp_path / "docs" / "b.md").write_text("[bad](gone.md)", encoding="utf-8")
        findings, errors = dcs.check_links(
            tmp_path, [Path("docs/does-not-exist.md"), Path("docs/b.md")]
        )
        assert [e["reason"] for e in errors] == ["FILE_UNREADABLE"]
        assert len(findings) == 1  # the readable file was still scanned


class TestPairDrift:
    def _pair(self):
        return [
            (Path("docs/decision-history/0001-a.md"), Path("docs/decision-history/0001-a.ja.md"))
        ]

    def test_en_newer_than_ja_is_a_finding(self):
        ts = {"docs/decision-history/0001-a.md": 200, "docs/decision-history/0001-a.ja.md": 100}
        findings, errors = dcs.check_pair_drift(self._pair(), lambda p: ts[str(p)])
        assert errors == []
        assert len(findings) == 1
        assert findings[0]["check"] == "enja_drift"

    def test_equal_or_ja_newer_is_clean(self):
        for ja_ts in (200, 300):
            ts = {
                "docs/decision-history/0001-a.md": 200,
                "docs/decision-history/0001-a.ja.md": ja_ts,
            }
            findings, errors = dcs.check_pair_drift(self._pair(), lambda p, ts=ts: ts[str(p)])
            assert findings == [] and errors == []

    def test_f_doc_1_git_fail_surfaces_not_swallowed(self):
        findings, errors = dcs.check_pair_drift(self._pair(), lambda p: None)
        assert findings == []
        assert [e["reason"] for e in errors] == ["GIT_FAIL"]

    def test_f_doc_1_failed_walk_is_not_retried_per_pair(self, tmp_path: Path, monkeypatch):
        # A degraded git environment must cost ONE walk, not one timed-out
        # subprocess per ADR pair — the retry storm would eat the stage
        # timeout and turn a partial GIT_FAIL reading into DOCSCAN_FAIL
        # (2026-08-14 codex review P2).
        calls = {"n": 0}

        def failing_git(root, *args):
            calls["n"] += 1
            return None

        monkeypatch.setattr(dcs, "_git", failing_git)
        ts = dcs.git_last_commit_ts(tmp_path)
        assert ts(Path("docs/decision-history/a.md")) is None
        assert ts(Path("docs/decision-history/b.md")) is None
        assert calls["n"] == 1

    def test_walk_miss_falls_back_to_a_per_file_lookup_once(self, tmp_path: Path, monkeypatch):
        # P1-05.5: the walk succeeded but did not list a path (the production
        # `no timestamp: docs/decision-history/0103-...` self-fault) -> one `git log -1` for
        # that path, cached; paths the walk did list never trigger it.
        calls: list[tuple[str, ...]] = []

        def fake_git(root, *args):
            calls.append(args)
            if "--name-only" in args:
                return "COMMIT:1700000000\ndocs/decision-history/a.md"
            return "1699999999"

        monkeypatch.setattr(dcs, "_git", fake_git)
        ts = dcs.git_last_commit_ts(tmp_path)
        assert ts(Path("docs/decision-history/a.md")) == 1700000000
        assert ts(Path("docs/decision-history/0103-x.md")) == 1699999999
        assert ts(Path("docs/decision-history/0103-x.md")) == 1699999999
        assert len(calls) == 2  # one walk + one fallback, the repeat is cached

    def test_walk_miss_with_failing_fallback_is_cached_as_failure(
        self, tmp_path: Path, monkeypatch
    ):
        calls = {"n": 0}

        def fake_git(root, *args):
            calls["n"] += 1
            return "COMMIT:1\ndocs/decision-history/a.md" if "--name-only" in args else None

        monkeypatch.setattr(dcs, "_git", fake_git)
        ts = dcs.git_last_commit_ts(tmp_path)
        assert ts(Path("docs/decision-history/zzz.md")) is None
        assert ts(Path("docs/decision-history/zzz.md")) is None
        assert calls["n"] == 2


class TestNotesRefs:
    def test_adr_referencing_notes_is_flagged(self, tmp_path: Path):
        adr = tmp_path / "docs" / "decision-history"
        adr.mkdir(parents=True)
        (adr / "0001-a.md").write_text("Evidence in [ledger](../../.notes/x.md).", encoding="utf-8")
        (adr / "0002-b.md").write_text("clean", encoding="utf-8")
        findings, errors = dcs.check_notes_refs(
            tmp_path,
            [Path("docs/decision-history/0001-a.md"), Path("docs/decision-history/0002-b.md")],
        )
        assert errors == []
        assert [f["file"] for f in findings] == ["docs/decision-history/0001-a.md"]
        assert findings[0]["check"] == "notes_ref"

    def test_scan_covers_rfcs(self, tmp_path: Path):
        (tmp_path / "docs").mkdir()
        rfcs = tmp_path / "rfcs"
        rfcs.mkdir()
        (rfcs / "0001-a.md").write_text("see `.notes/x.md`", encoding="utf-8")
        (rfcs / "0002-b.md").write_text("see `非公開ノート/x.md`", encoding="utf-8")
        report = dcs.scan(tmp_path, ts=lambda _p: None, behind=lambda _s: None)
        flagged = [f["file"] for f in report["findings"] if f["check"] == "notes_ref"]
        assert flagged == ["rfcs/0001-a.md"]

    def test_repo_rfcs_and_adrs_have_no_notes_refs(self):
        root = Path(__file__).resolve().parent.parent
        files = [
            p.relative_to(root)
            for p in [
                *(root / "docs" / "decision-history").glob("*.md"),
                *(root / "rfcs").glob("*.md"),
            ]
        ]
        findings, _ = dcs.check_notes_refs(root, files)
        assert findings == []


class TestReviewWhen:
    def _adr(self, tmp_path: Path, name: str, body: str) -> Path:
        adr = tmp_path / "docs" / "decision-history"
        adr.mkdir(parents=True, exist_ok=True)
        (adr / name).write_text(body, encoding="utf-8")
        return Path("docs/decision-history") / name

    def test_in_force_adr_without_review_when_is_flagged(self, tmp_path: Path):
        rel = self._adr(
            tmp_path, "0100-a.md", "# ADR-0100: a\n\n## Status\n\naccepted\n\n## Decision\nx\n"
        )
        findings, errors = dcs.check_review_when(tmp_path, [rel])
        assert errors == []
        assert [f["check"] for f in findings] == ["review_when_missing"]
        assert findings[0]["file"] == "docs/decision-history/0100-a.md"

    def test_no_expiry_declaration_counts(self, tmp_path: Path):
        body = "## Status\n\naccepted\n\n## Review-when\n\nNo expiry (record).\n"
        rel = self._adr(tmp_path, "0100-a.md", body)
        assert dcs.check_review_when(tmp_path, [rel]) == ([], [])

    def test_partially_superseded_is_still_in_force(self, tmp_path: Path):
        body = "## Status\n\npartially-superseded-by ADR-0101 (x)\n\n## Decision\nx\n"
        rel = self._adr(tmp_path, "0100-a.md", body)
        findings, _ = dcs.check_review_when(tmp_path, [rel])
        assert len(findings) == 1

    def test_withdrawn_and_superseded_are_exempt(self, tmp_path: Path):
        rels = [
            self._adr(tmp_path, "0100-a.md", "## Status\n\n**withdrawn (2026-01-01)** — x\n"),
            self._adr(tmp_path, "0101-b.md", "## Status\n\nsuperseded-by 0102\n"),
            self._adr(tmp_path, "0103-c.md", "## Status\n\nsuperseded by ADR-0102\n"),
        ]
        assert dcs.check_review_when(tmp_path, rels) == ([], [])

    def test_ja_twin_and_non_adr_files_are_skipped(self, tmp_path: Path):
        rels = [
            self._adr(tmp_path, "0100-a.ja.md", "## Status\n\naccepted\n"),
            self._adr(tmp_path, "README.md", "## Status\n\naccepted\n"),
        ]
        assert dcs.check_review_when(tmp_path, rels) == ([], [])

    def test_the_repo_s_own_adrs_have_no_gap(self):
        """P1-03.4 completion: every in-force ADR states an expiry or a no-expiry reason."""
        root = Path(__file__).resolve().parent.parent
        adr_files = [
            f for f in dcs.find_md_files(root) if f.parts[:2] == ("docs", "decision-history")
        ]
        findings, errors = dcs.check_review_when(root, adr_files)
        assert errors == []
        assert findings == []


class TestRfcReconcileForm:
    """照合 sections dated on/after the cutover carry ``(by: judge|owner)`` and a
    ``verdict:`` line from the closed vocabulary (rfcs/README.md, P1-13.2)."""

    def _rfc(self, tmp_path: Path, body: str) -> Path:
        rfcs = tmp_path / "rfcs"
        rfcs.mkdir(exist_ok=True)
        (rfcs / "0001-a.md").write_text(body, encoding="utf-8")
        return tmp_path

    def test_well_formed_section_is_clean(self, tmp_path: Path):
        root = self._rfc(
            tmp_path,
            "## 2026-11-04 triage 照合 (by: judge)\n\nverdict: dead-band\n\n次の読みは 11-07。\n",
        )
        findings, errors = dcs.check_rfc_reconcile(root)
        assert findings == [] and errors == []

    def test_missing_by_is_flagged(self, tmp_path: Path):
        root = self._rfc(tmp_path, "## 2026-11-04 triage 照合（無人 cycle）\n\nverdict: hold\n")
        findings, _ = dcs.check_rfc_reconcile(root)
        assert [f["reason"] for f in findings] == ["BY_MISSING"]

    def test_unknown_by_is_flagged(self, tmp_path: Path):
        root = self._rfc(tmp_path, "## 2026-11-04 triage 照合 (by: robot)\n\nverdict: hold\n")
        findings, _ = dcs.check_rfc_reconcile(root)
        assert [f["reason"] for f in findings] == ["BY_MISSING"]

    def test_missing_and_unknown_verdict_are_flagged(self, tmp_path: Path):
        root = self._rfc(
            tmp_path,
            "## 2026-11-04 triage 照合 (by: judge)\n\ntext only\n\n"
            "## 2026-11-07 triage 照合 (by: owner)\n\nverdict: maybe\n",
        )
        findings, _ = dcs.check_rfc_reconcile(root)
        assert [(f["line"], f["reason"]) for f in findings] == [
            (1, "VERDICT_MISSING"),
            (5, "VERDICT_UNKNOWN"),
        ]

    def test_sections_before_the_cutover_are_left_alone(self, tmp_path: Path):
        root = self._rfc(tmp_path, "## 2026-10-24 triage 照合（無人 cycle）\n\ndead-band。\n")
        findings, errors = dcs.check_rfc_reconcile(root)
        assert findings == [] and errors == []

    def test_verdict_belongs_to_its_own_section_only(self, tmp_path: Path):
        root = self._rfc(
            tmp_path,
            "## 2026-11-04 triage 照合 (by: judge)\n\ntext only\n\n"
            "## 2026-11-05 著者回答 (by: owner)\n\nverdict: hold\n",
        )
        findings, _ = dcs.check_rfc_reconcile(root)
        assert [f["reason"] for f in findings] == ["VERDICT_MISSING"]

    def test_scan_includes_the_check(self, tmp_path: Path):
        (tmp_path / "docs").mkdir()
        self._rfc(tmp_path, "## 2026-11-04 triage 照合 (by: judge)\n\nno verdict\n")
        result = dcs.scan(tmp_path, ts=lambda _p: None, behind=lambda _s: None)
        assert [f["check"] for f in result["findings"]] == ["rfc_reconcile"]


class TestFreshness:
    HEADER = (
        "<!--\nFRESHNESS\n  generated: 2026-07-20\n  source-commit: abc1234\n"
        "  method: hand\n-->\n# Title\n"
    )

    def test_parses_generated_and_source_commit(self):
        parsed = dcs.parse_freshness(self.HEADER)
        assert parsed == {"generated": "2026-07-20", "source_commit": "abc1234"}

    def test_missing_header_is_none(self):
        assert dcs.parse_freshness("# no header\n") is None

    def test_readings_carry_age(self, tmp_path: Path):
        (tmp_path / "docs").mkdir()
        (tmp_path / "docs" / "CYCLES.md").write_text(self.HEADER, encoding="utf-8")
        readings, errors = dcs.freshness_readings(
            tmp_path, behind=lambda sha: 7, today=date(2026, 8, 14)
        )
        assert errors == []
        assert readings == [
            {
                "file": "docs/CYCLES.md",
                "generated": "2026-07-20",
                "source_commit": "abc1234",
                "commits_behind": 7,
                "days_old": 25,
            }
        ]

    def test_f_doc_2_missing_sole_target_is_an_error_not_empty(self, tmp_path: Path):
        (tmp_path / "docs").mkdir()
        readings, errors = dcs.freshness_readings(
            tmp_path, behind=lambda sha: 0, today=date(2026, 8, 14)
        )
        assert readings == []
        assert [e["reason"] for e in errors] == ["FILE_MISSING"]

    def test_f_doc_1_behind_fail_reads_none(self, tmp_path: Path):
        (tmp_path / "docs").mkdir()
        (tmp_path / "docs" / "CYCLES.md").write_text(self.HEADER, encoding="utf-8")
        readings, errors = dcs.freshness_readings(
            tmp_path, behind=lambda sha: None, today=date(2026, 8, 14)
        )
        assert readings[0]["commits_behind"] is None
        assert [e["reason"] for e in errors] == ["GIT_FAIL"]


class TestScanIntegration:
    def _git(self, root: Path, *args: str) -> None:
        subprocess.run(
            ["git", "-C", str(root), *args],
            check=True,
            capture_output=True,
            env={
                "GIT_AUTHOR_NAME": "t",
                "GIT_AUTHOR_EMAIL": "t@t",
                "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@t",
                "GIT_AUTHOR_DATE": self._date,
                "GIT_COMMITTER_DATE": self._date,
                "PATH": "/usr/bin:/bin",
                "HOME": str(root),
            },
        )

    def test_scan_over_a_real_git_repo(self, tmp_path: Path):
        adr = tmp_path / "docs" / "decision-history"
        adr.mkdir(parents=True)
        (adr / "0001-a.md").write_text("v1 [bad](nope.md)", encoding="utf-8")
        (adr / "0001-a.ja.md").write_text("v1", encoding="utf-8")
        (tmp_path / "docs" / "CYCLES.md").write_text(
            "<!--\nFRESHNESS\n  generated: 2026-07-20\n-->\n# Cycles\n", encoding="utf-8"
        )
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "x.py").write_text("x = 1\n", encoding="utf-8")
        self._date = "2026-08-01T00:00:00 +0000"
        self._git(tmp_path, "init", "-q")
        self._git(tmp_path, "add", "-A")
        self._git(tmp_path, "commit", "-qm", "both")
        (adr / "0001-a.md").write_text("v2 [bad](nope.md)", encoding="utf-8")
        (tmp_path / "src" / "x.py").write_text("x = 2\n", encoding="utf-8")
        self._date = "2026-08-02T00:00:00 +0000"
        self._git(tmp_path, "add", "-A")
        self._git(tmp_path, "commit", "-qm", "en only")

        result = dcs.scan(tmp_path)
        checks = sorted(f["check"] for f in result["findings"])
        assert checks == ["broken_link", "enja_drift"]
        assert result["count"] == 2
        assert result["errors"] == []
        assert result["abstain_count"] == 0 and result["readings_count"] == 1

    def test_abstain_count_mirrors_errors(self, tmp_path: Path):
        # P1-05.5: a findings-0 scan that skipped a check must say so in a count.
        adr = tmp_path / "docs" / "decision-history"
        adr.mkdir(parents=True)
        (adr / "0001-a.md").write_text("x", encoding="utf-8")
        (adr / "0001-a.ja.md").write_text("x", encoding="utf-8")
        result = dcs.scan(tmp_path, ts=lambda p: None, behind=lambda s: None)
        assert result["count"] == 0
        assert result["abstain_count"] == len(result["errors"]) >= 1
        assert {e["reason"] for e in result["errors"]} >= {"GIT_FAIL"}

    def test_f_doc_3_unusable_root_abstains(self, tmp_path: Path, capsys):
        rc = dcs.main(["--repo", str(tmp_path / "missing")])
        assert rc != 0
        assert "DOCSCAN_FAIL" in capsys.readouterr().err

    def test_main_emits_json_contract(self, tmp_path: Path, capsys):
        (tmp_path / "docs").mkdir()
        self._date = "2026-08-01T00:00:00 +0000"
        self._git(tmp_path, "init", "-q")
        rc = dcs.main(["--repo", str(tmp_path)])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)
        assert set(data) >= {
            "findings",
            "count",
            "readings",
            "errors",
            "readings_count",
            "abstain_count",
        }


class TestThresholdTable:
    """P1-04.8: the Threshold Registry in docs/CONFIGURATION.md matches the code."""

    def test_the_real_repo_table_matches_the_code(self):
        findings, errors = dcs.check_threshold_table(Path(__file__).resolve().parent.parent)
        assert findings == [] and errors == []

    def test_a_changed_value_is_a_finding(self, tmp_path: Path):
        (tmp_path / "docs").mkdir()
        (tmp_path / "scripts").mkdir()
        (tmp_path / "scripts" / "_census_series.py").write_text(
            "Z_THRESHOLD = 3.5\n", encoding="utf-8"
        )
        (tmp_path / "docs" / "CONFIGURATION.md").write_text(
            "| `Z_THRESHOLD` | 4.0 | x | y | z | no | r |\n", encoding="utf-8"
        )
        findings, _ = dcs.check_threshold_table(tmp_path)
        details = [f["detail"] for f in findings]
        assert any("Z_THRESHOLD: table says 4.0" in d for d in details)
        # every other registered name has no row in this fixture
        assert any("no row in the Threshold Registry" in d for d in details)

    def test_no_configuration_doc_means_not_applicable(self, tmp_path: Path):
        assert dcs.check_threshold_table(tmp_path) == ([], [])


class TestDataGovernance:
    """P3-05.1: the hand-kept files of the public data repo, behind --data-repo."""

    @staticmethod
    def _data_repo(tmp_path: Path) -> Path:
        d = tmp_path / "data"
        (d / "views").mkdir(parents=True)
        (d / "views" / "a.md").write_text("# a\n", encoding="utf-8")
        for name in ("DATACARD.md", "NOTICE", "CITATION.cff", ".zenodo.json", "llms.txt"):
            (d / name).write_text("clean\n", encoding="utf-8")
        (d / "README.md").write_text("clean\n", encoding="utf-8")
        (d / "README.ja.md").write_text("clean\n", encoding="utf-8")
        graph = {"@graph": [{"@id": "v1", "@type": "RetrievalView"}]}
        (d / "graph.jsonld").write_text(json.dumps(graph), encoding="utf-8")
        return d

    def test_clean_repo_has_no_findings(self, tmp_path: Path):
        findings, errors = dcs.check_data_governance(self._data_repo(tmp_path))
        assert findings == [] and errors == []

    def test_banned_phrase_is_flagged_but_a_retirement_note_passes(self, tmp_path: Path):
        d = self._data_repo(tmp_path)
        (d / "llms.txt").write_text(
            "seven views\n768-dim embeddings are dropped at export\nrules-distill (retired)\n"
            "licence: no restriction\nhf: Shimo4228/x\n",
            encoding="utf-8",
        )
        findings, _ = dcs.check_data_governance(d)
        details = sorted(f["detail"] for f in findings)
        assert details == [
            "stale or banned phrase: 'Shimo4228/'",
            "stale or banned phrase: 'no restriction'",
            "stale or banned phrase: 'seven'",
        ]
        assert {f["line"] for f in findings} == {1, 4, 5}

    def test_unfilled_owner_placeholder_is_flagged_even_on_a_retirement_line(self, tmp_path: Path):
        d = self._data_repo(tmp_path)
        (d / "NOTICE").write_text(
            "contact <OWNER-ALIAS>\nrules-distill (retired) <OWNER-CONFIRM: ToS clause>\n"
            "reached on <date>\nfine\n",
            encoding="utf-8",
        )
        findings, _ = dcs.check_data_governance(d)
        assert [f["check"] for f in findings] == ["data_placeholder"] * 3
        assert [f["line"] for f in findings] == [1, 2, 3]
        assert findings[0]["detail"] == "unfilled placeholder: '<OWNER-ALIAS>'"

    def test_graph_view_count_must_equal_views_dir(self, tmp_path: Path):
        d = self._data_repo(tmp_path)
        graph = {"@graph": [{"@id": f"v{i}", "@type": "RetrievalView"} for i in range(5)]}
        (d / "graph.jsonld").write_text(json.dumps(graph), encoding="utf-8")
        findings, _ = dcs.check_data_governance(d)
        assert [f["check"] for f in findings] == ["data_graph_drift"]
        assert "5 live RetrievalView nodes vs 1" in findings[0]["detail"]

    def test_retired_graph_node_is_skipped(self, tmp_path: Path):
        d = self._data_repo(tmp_path)
        graph = {
            "@graph": [
                {"@id": "v1", "@type": "RetrievalView"},
                {"@id": "c", "name": "rules-distill", "retired": "ADR-0097"},
            ]
        }
        (d / "graph.jsonld").write_text(json.dumps(graph), encoding="utf-8")
        assert dcs.check_data_governance(d) == ([], [])

    def test_missing_file_is_an_error_not_a_clean_pass(self, tmp_path: Path):
        d = self._data_repo(tmp_path)
        (d / "NOTICE").unlink()
        findings, errors = dcs.check_data_governance(d)
        assert findings == [] and errors[0]["reason"] == "FILE_MISSING"

    @pytest.mark.parametrize(
        "graph",
        [
            "[]",
            '{"@graph": null}',
            '{"@graph": ["x"]}',
            "[" * 200_000,
            '{"@graph": [{"@id": "\\ud800", "name": "Qwen"}]}',
        ],
        ids=["top_level_list", "null_graph", "string_node", "too_deep", "lone_surrogate"],
    )
    def test_an_unusable_graph_is_an_error_and_never_costs_the_other_findings(
        self, tmp_path: Path, graph: str
    ):
        """Through the CLI: a crash here exits 1 and stage 6b deletes the week's JSON."""
        d = self._data_repo(tmp_path)
        (d / "graph.jsonld").write_text(graph, encoding="utf-8")
        (d / "DATACARD.md").write_text("no restriction\n", encoding="utf-8")
        root = tmp_path / "root"
        (root / "docs").mkdir(parents=True)
        (root / "docs" / "a.md").write_text("[x](gone.md)\n", encoding="utf-8")
        argv = [sys.executable, str(dcs.__file__), "--repo", str(root), "--data-repo", str(d)]
        proc = subprocess.run(argv, capture_output=True, encoding="utf-8", timeout=60)
        assert proc.returncode == 0, proc.stderr
        out = json.loads(proc.stdout)
        assert [(f["check"], f["file"]) for f in out["findings"]] == [
            ("broken_link", "docs/a.md"),
            ("data_stale_claim", "DATACARD.md"),
        ]
        assert [
            (e["check"], e["reason"]) for e in out["errors"] if e["check"].startswith("data_")
        ] == [("data_graph_drift", "GRAPH_UNREADABLE")]


class TestEgressDocs:
    """P2-02.4: the public egress statements name every verb of the shell inventory."""

    REPO = Path(__file__).resolve().parent.parent
    INVENTORY = (
        "EGRESS: dict[str, set[str]] = {\n"
        '    "scripts/s.sh": {"git fetch", "git push", "hf upload"},\n'
        '    "scripts/b.sh": {"git push", "gh repo view"},\n'
        '    "scripts/r.sh": {"git clone"},\n'
        '    "scripts/w.sh": {"claude -p"},\n'
        '    "config/launchd/o.plist": {"curl"},\n'
        '    "scripts/x.sh": set(),\n'
        "}\n"
    )
    BODY = (
        "moltbook.com and localhost; GitHub, `gh repo view`, Hugging Face,"
        " restore-drill-check.sh; the `claude` CLI\n"
    )

    def _root(self, tmp_path: Path, inventory: str | None = None) -> Path:
        (tmp_path / "tests").mkdir()
        (tmp_path / dcs.EGRESS_INVENTORY).write_text(inventory or self.INVENTORY, encoding="utf-8")
        for name, heading in dcs.EGRESS_STATEMENTS:
            text = f"# x\n\n{heading}\n\n{self.BODY}\n## next\n\nother\n"
            (tmp_path / name).write_text(text, encoding="utf-8")
        for name, phrase in dcs.EGRESS_SCOPE_PHRASES:
            (tmp_path / name).write_text(f"x {phrase} y\n", encoding="utf-8")
        (tmp_path / "llms.txt").write_text("# x\n", encoding="utf-8")
        return tmp_path

    @staticmethod
    def _reasons(findings: list[dict]) -> set[tuple[str, str, str | None]]:
        return {(f["file"], f["reason"], f.get("verb")) for f in findings}

    def test_the_real_repo_names_every_inventoried_verb(self):
        assert dcs.check_egress_docs(self.REPO) == ([], [])

    def test_the_ast_read_is_the_inventory_the_allowlist_test_runs(self):
        from tests.test_shell_egress_allowlist import EGRESS

        assert dcs.read_egress_inventory(self.REPO / dcs.EGRESS_INVENTORY) == EGRESS

    def test_a_clean_fixture_has_no_findings(self, tmp_path: Path):
        assert dcs.check_egress_docs(self._root(tmp_path)) == ([], [])

    def test_a_verb_a_statement_does_not_name_is_a_finding(self, tmp_path: Path):
        root = self._root(tmp_path)
        readme = root / "README.md"
        readme.write_text(readme.read_text(encoding="utf-8").replace("Hugging Face,", ""))
        findings, errors = dcs.check_egress_docs(root)
        assert errors == []
        assert self._reasons(findings) == {("README.md", "NEEDLE_MISSING", "hf upload")}
        assert findings[0]["line"] == 3  # the heading line of the statement

    def test_a_needle_outside_the_section_does_not_count(self, tmp_path: Path):
        root = self._root(tmp_path)
        readme = root / "README.ja.md"
        text = readme.read_text(encoding="utf-8").replace(" restore-drill-check.sh;", "")
        readme.write_text(text + "\nrestore-drill-check.sh\n", encoding="utf-8")
        findings, _ = dcs.check_egress_docs(root)
        assert self._reasons(findings) == {("README.ja.md", "NEEDLE_MISSING", "git clone")}

    def test_a_new_verb_and_a_retired_verb_disagree_with_the_needle_table(self, tmp_path: Path):
        inventory = self.INVENTORY.replace('{"git clone"}', '{"wget"}')
        findings, _ = dcs.check_egress_docs(self._root(tmp_path, inventory))
        assert self._reasons(findings) == {
            (dcs.EGRESS_INVENTORY, "VERB_UNMAPPED", "wget"),
            ("scripts/docs_consistency_scan.py", "NEEDLE_STALE", "git clone"),
        }

    def test_lost_scope_and_a_refuted_phrase_are_findings(self, tmp_path: Path):
        root = self._root(tmp_path)
        (root / "CLAUDE.md").write_text("cloud 推論は無い\n", encoding="utf-8")
        (root / "llms.txt").write_text("# x\nno cloud inference anywhere in the pipeline\n")
        findings, _ = dcs.check_egress_docs(root)
        assert self._reasons(findings) == {
            ("CLAUDE.md", "SCOPE_MISSING", None),
            ("llms.txt", "OVERCLAIM", None),
        }
        assert [f["line"] for f in findings if f["reason"] == "OVERCLAIM"] == [2]

    def test_a_missing_section_is_a_finding_and_a_missing_file_an_error(self, tmp_path: Path):
        root = self._root(tmp_path)
        (root / "README.md").write_text("# x\n\nno such heading\n", encoding="utf-8")
        (root / "llms-full.txt").unlink()
        findings, errors = dcs.check_egress_docs(root)
        assert self._reasons(findings) == {("README.md", "SECTION_MISSING", None)}
        assert [(e["reason"], e["detail"]) for e in errors] == [("FILE_MISSING", "llms-full.txt")]

    def test_no_inventory_means_not_applicable(self, tmp_path: Path):
        assert dcs.check_egress_docs(tmp_path) == ([], [])

    def test_an_inventory_without_the_table_is_an_error_not_a_clean_pass(self, tmp_path: Path):
        findings, errors = dcs.check_egress_docs(self._root(tmp_path, "X = 1\n"))
        assert findings == [] and [e["reason"] for e in errors] == ["INVENTORY_UNREADABLE"]

    def test_scan_includes_the_check(self, tmp_path: Path):
        root = self._root(tmp_path)
        (root / "docs").mkdir()
        (root / "README.md").write_text("# x\n", encoding="utf-8")
        result = dcs.scan(root, ts=lambda p: None, behind=lambda s: None)
        egress = [f for f in result["findings"] if f["check"] == "egress_docs"]
        assert ("README.md", "SECTION_MISSING", None) in self._reasons(egress)
