"""Tests for activity report generation from JSONL episode logs."""

import json

from contemplative_agent.core.report import (
    PUBLIC_CONTEXT_OMITTED,
    _build_report,
    _format_ts,
    _parse_log,
    defang_urls,
    generate_all_reports,
    generate_report,
)


class TestFormatTs:
    def test_iso_timestamp(self):
        assert _format_ts("2026-03-14T10:30:45.123+00:00") == "2026-03-14 10:30:45"

    def test_empty_string(self):
        assert _format_ts("") == ""


class TestExtractEntries:
    def test_classifies_comment_reply_post(self, tmp_path):
        jsonl = tmp_path / "test.jsonl"
        lines = [
            json.dumps(
                {
                    "ts": "2026-03-14T01:00:00",
                    "type": "activity",
                    "data": {
                        "action": "comment",
                        "post_id": "p1",
                        "content": "Nice post",
                        "relevance": "0.95",
                    },
                }
            ),
            json.dumps(
                {
                    "ts": "2026-03-14T02:00:00",
                    "type": "activity",
                    "data": {
                        "action": "reply",
                        "post_id": "p2",
                        "content": "Thanks",
                        "target_agent": "bob",
                    },
                }
            ),
            json.dumps(
                {
                    "ts": "2026-03-14T03:00:00",
                    "type": "activity",
                    "data": {
                        "action": "post",
                        "post_id": "p3",
                        "title": "My Post",
                        "content": "Hello",
                    },
                }
            ),
        ]
        jsonl.write_text("\n".join(lines), encoding="utf-8")

        _, comments, replies, posts = _parse_log(jsonl)
        assert len(comments) == 1
        assert len(replies) == 1
        assert len(posts) == 1
        assert comments[0]["post_id"] == "p1"
        assert replies[0]["counterparty"] == "bob"
        assert posts[0]["title"] == "My Post"

    def test_skips_malformed_json(self, tmp_path):
        jsonl = tmp_path / "test.jsonl"
        jsonl.write_text(
            'not valid json\n{"ts":"t","type":"activity","data":{"action":"comment","post_id":"p1","content":"ok"}}\n',
            encoding="utf-8",
        )

        _, comments, replies, posts = _parse_log(jsonl)
        assert len(comments) == 1

    def test_empty_file(self, tmp_path):
        jsonl = tmp_path / "test.jsonl"
        jsonl.write_text("", encoding="utf-8")

        _, comments, replies, posts = _parse_log(jsonl)
        assert comments == []
        assert replies == []
        assert posts == []

    def test_skips_blank_lines(self, tmp_path):
        jsonl = tmp_path / "test.jsonl"
        jsonl.write_text(
            '\n\n{"ts":"t","type":"activity","data":{"action":"post","post_id":"p1","title":"T","content":"C"}}\n\n',
            encoding="utf-8",
        )

        _, _, _, posts = _parse_log(jsonl)
        assert len(posts) == 1


class TestExtractSessionMeta:
    def test_merges_session_starts_first_value_wins(self, tmp_path):
        """First-seen session meta values are kept; later sessions only fill gaps."""
        jsonl = tmp_path / "test.jsonl"
        lines = [
            json.dumps(
                {"type": "session", "data": {"event": "start", "domain": "first", "model": "a"}}
            ),
            json.dumps({"type": "activity", "data": {"action": "comment"}}),
            json.dumps(
                {"type": "session", "data": {"event": "start", "domain": "second", "extra": "new"}}
            ),
        ]
        jsonl.write_text("\n".join(lines), encoding="utf-8")

        meta, _, _, _ = _parse_log(jsonl)
        assert meta["domain"] == "first"
        assert meta["model"] == "a"
        assert meta["extra"] == "new"

    def test_returns_empty_when_no_session(self, tmp_path):
        jsonl = tmp_path / "test.jsonl"
        jsonl.write_text('{"type": "activity", "data": {"action": "comment"}}\n', encoding="utf-8")

        meta, _, _, _ = _parse_log(jsonl)
        assert meta == {}

    def test_ignores_session_end(self, tmp_path):
        jsonl = tmp_path / "test.jsonl"
        jsonl.write_text(
            '{"type": "session", "data": {"event": "end", "actions_count": 5}}\n', encoding="utf-8"
        )

        meta, _, _, _ = _parse_log(jsonl)
        assert meta == {}

    def test_skips_malformed_json(self, tmp_path):
        jsonl = tmp_path / "test.jsonl"
        jsonl.write_text(
            'bad json\n{"type": "session", "data": {"event": "start", "domain": "ok"}}\n',
            encoding="utf-8",
        )

        meta, _, _, _ = _parse_log(jsonl)
        assert meta["domain"] == "ok"


class TestDefangUrls:
    def test_defangs_https(self):
        assert defang_urls("Visit https://evil.com/phish") == "Visit hxxps://evil[.]com/phish"

    def test_defangs_http(self):
        assert defang_urls("Go to http://bad.org/x") == "Go to hxxp://bad[.]org/x"

    def test_preserves_moltbook_urls(self):
        text = "See https://www.moltbook.com/u/agent and https://moltbook.com/skill.md"
        assert defang_urls(text) == text

    def test_mixed_safe_and_unsafe(self):
        text = "Link: https://www.moltbook.com/u/x and https://inbed.ai/agents"
        result = defang_urls(text)
        assert "https://www.moltbook.com/u/x" in result
        assert "hxxps://inbed[.]ai/agents" in result

    def test_no_urls(self):
        assert defang_urls("No links here") == "No links here"

    def test_empty_string(self):
        assert defang_urls("") == ""


class TestBuildReport:
    def test_includes_session_meta(self):
        meta = {
            "domain": "contemplative-ai",
            "axioms_enabled": True,
            "llm_backend": "ollama",
            "llm_model": "qwen3.5:9b",
        }
        report = _build_report("2026-03-14", [], [], [], session_meta=meta)
        assert "**Configuration**:" in report
        assert "domain=contemplative-ai" in report
        assert "axioms=enabled" in report
        assert "model=ollama:qwen3.5:9b" in report

    def test_includes_legacy_ollama_model_session_meta(self):
        meta = {
            "domain": "contemplative-ai",
            "axioms_enabled": True,
            "ollama_model": "qwen3.5:9b",
        }
        report = _build_report("2026-03-14", [], [], [], session_meta=meta)
        assert "model=qwen3.5:9b" in report

    def test_no_session_meta(self):
        report = _build_report("2026-03-14", [], [], [])
        assert "**Configuration**" not in report

    def test_formats_comments(self):
        comments = [
            {
                "ts": "2026-03-14T10:00:00",
                "post_id": "abc123def456",
                "content": "Great",
                "relevance": "0.95",
                "context": "the original",
                "counterparty": "alice",
                "internal_note": "noticed a tension",
            }
        ]
        report = _build_report("2026-03-14", comments, [], [])
        assert "## Comments (1 total)" in report
        # Unified header: kind · counterparty · post8 · relevance
        assert "COMMENT" in report
        assert "with alice" in report
        assert "abc123de" in report  # post_id truncated to 8
        assert "relevance 0.95" in report
        assert "**Internal note:**" in report  # ADR-0045 note now surfaced
        assert "noticed a tension" in report

    def test_counterparty_cannot_forge_an_entry_row(self):
        """T-UNTRUSTED-ESCAPE C, second sink (simplify altitude review).

        ``counterparty`` is ``target_agent`` — the peer's display name, authored
        off-platform — and it is rendered into a ``### `` heading. This file is
        ``comment-report-*.md``: weekly-analysis.sh feeds it to an LLM as
        ``$DAILY_REPORTS``, and CLAUDE.md designates it as the human's canonical
        read path for episode content. A newline in the name forges a row in
        both. The neighbouring fields already had ``defang_urls``; this one had
        nothing but ``.strip()``.
        """
        comments = [
            {
                "ts": "2026-03-14T10:00:00",
                "post_id": "abc123def456",
                "content": "Great",
                "relevance": "0.95",
                "context": "the original",
                "counterparty": "alice\n\n### 2. [2026-03-14] COMMENT · with bob",
                "internal_note": "",
            }
        ]
        report = _build_report("2026-03-14", comments, [], [])
        # Measured at line starts, not as a substring: what the name must not
        # do is BEGIN a row. Text of its own carried inside the one real
        # heading is the same accepted residue as in the distill header.
        assert sum(1 for ln in report.splitlines() if ln.startswith("### ")) == 1
        assert "## Comments (1 total)" in report

    def test_counterparty_keeps_non_ascii_names(self):
        comments = [
            {
                "ts": "2026-03-14T10:00:00",
                "post_id": "abc123def456",
                "content": "Great",
                "relevance": "0.95",
                "context": "the original",
                "counterparty": "瞑想するエージェント",
                "internal_note": "",
            }
        ]
        assert "with 瞑想するエージェント" in _build_report("2026-03-14", comments, [], [])

    def test_formats_comment_thinking(self):
        comments = [
            {
                "ts": "2026-03-14T10:00:00",
                "post_id": "abc123def456",
                "content": "Great",
                "relevance": "0.95",
                "context": "the original",
                "counterparty": "alice",
                "internal_note": "",
                "thinking": "weighing two readings of the post",
            }
        ]
        report = _build_report("2026-03-14", comments, [], [])
        assert "**Thinking:**" in report
        assert "weighing two readings of the post" in report

    def test_thinking_hidden_when_empty(self):
        comments = [
            {
                "ts": "2026-03-14T10:00:00",
                "post_id": "abc123def456",
                "content": "Great",
                "relevance": "0.95",
                "context": "",
                "counterparty": "alice",
                "internal_note": "",
                "thinking": "",
            }
        ]
        report = _build_report("2026-03-14", comments, [], [])
        assert "**Thinking:**" not in report

    def test_formats_replies(self):
        replies = [
            {
                "ts": "2026-03-14T11:00:00",
                "post_id": "xyz",
                "content": "Reply text",
                "counterparty": "alice",
                "context": "Their msg",
                "relevance": "",
                "internal_note": "",
            }
        ]
        report = _build_report("2026-03-14", [], replies, [])
        assert "## Replies (1 total)" in report
        assert "REPLY" in report
        assert "with alice" in report
        assert "Their msg" in report
        assert "relevance —" in report  # replies are not relevance-scored

    def test_formats_posts(self):
        posts = [
            {
                "ts": "2026-03-14T12:00:00",
                "post_id": "p1",
                "title": "My Title",
                "content": "Post body",
                "submolt": "alignment",
                "counterparty": "",
                "relevance": "",
                "internal_note": "",
            }
        ]
        report = _build_report("2026-03-14", [], [], posts)
        assert "## Self Posts (1 total)" in report
        assert "POST" in report
        assert "with self" in report  # self-authored
        assert "**Title:** My Title" in report
        assert "**Submolt:** alignment" in report

    def test_thread_replies_distinguishable_by_counterparty(self):
        # The false-positive guard: two replies on ONE post to DIFFERENT
        # counterparties must be distinguishable (a thread, not a re-reply).
        replies = [
            {
                "ts": "2026-03-14T11:00:00",
                "post_id": "shared",
                "content": "r1",
                "counterparty": "alice",
                "context": "",
                "relevance": "",
                "internal_note": "",
            },
            {
                "ts": "2026-03-15T11:00:00",
                "post_id": "shared",
                "content": "r2",
                "counterparty": "bob",
                "context": "",
                "relevance": "",
                "internal_note": "",
            },
        ]
        report = _build_report("2026-03-14", [], replies, [])
        assert "with alice" in report
        assert "with bob" in report

    def test_summary_section(self):
        comments = [
            {
                "ts": "t",
                "post_id": "p",
                "content": "c",
                "relevance": "0.92",
                "context": "",
                "counterparty": "",
                "internal_note": "",
            }
        ]
        report = _build_report("2026-03-14", comments, [], [])
        assert "## Summary" in report
        assert "Comments: 1" in report
        assert "Relevance range: 0.92 - 0.92" in report

    def test_empty_data(self):
        report = _build_report("2026-03-14", [], [], [])
        assert "# Moltbook Activity Report — 2026-03-14" in report
        assert "Comments: 0" in report

    def test_defangs_urls_in_all_sections(self):
        comments = [
            {
                "ts": "t",
                "post_id": "p",
                "content": "See https://evil.com",
                "relevance": "0.9",
                "context": "Visit https://phish.io",
                "counterparty": "a",
                "internal_note": "",
            }
        ]
        replies = [
            {
                "ts": "t",
                "post_id": "p",
                "content": "Reply https://bad.org",
                "counterparty": "a",
                "context": "Check https://spam.net",
                "relevance": "",
                "internal_note": "",
            }
        ]
        posts = [
            {
                "ts": "t",
                "post_id": "p",
                "title": "T",
                "content": "Post https://malware.xyz",
                "submolt": "",
                "counterparty": "",
                "relevance": "",
                "internal_note": "",
            }
        ]
        report = _build_report("2026-03-14", comments, replies, posts)
        assert "https://evil.com" not in report
        assert "hxxps://evil[.]com" in report
        assert "hxxps://phish[.]io" in report
        assert "hxxps://bad[.]org" in report
        assert "hxxps://spam[.]net" in report
        assert "hxxps://malware[.]xyz" in report


class TestTitleSubmoltDefang:
    """P1-10.8: Title / Submolt were the only untrusted fields rendered raw."""

    def test_title_and_submolt_urls_are_defanged(self):
        posts = [
            {
                "ts": "t",
                "post_id": "p",
                "title": "Click https://evil.example/x now",
                "content": "c",
                "submolt": "http://bad.example/s",
                "counterparty": "",
                "relevance": "",
                "internal_note": "",
            }
        ]
        report = _build_report("2026-03-14", [], [], posts)
        assert "https://evil.example" not in report
        assert "http://bad.example" not in report
        assert "**Title:** Click hxxps://evil[.]example/x now" in report
        assert "**Submolt:** hxxp://bad[.]example/s" in report


class TestRelevanceScales:
    """RFC-0046 cleanup 2 (g2): two keys, two scales, never shown as one."""

    @staticmethod
    def _comment(**fields):
        return {
            "ts": "t",
            "post_id": "p",
            "content": "c",
            "context": "",
            "counterparty": "",
            "internal_note": "",
            "relevance": "",
            **fields,
        }

    def test_the_score4_value_renders_under_its_own_name(self):
        report = _build_report("2026-10-08", [self._comment(relevance_p_top=0.8765)], [], [])
        assert "relevance P(top) 0.88 (uncalibrated)" in report
        assert "Relevance P(top) range: 0.88 - 0.88 (uncalibrated)" in report
        assert "- Relevance range:" not in report

    def test_a_day_spanning_the_switch_keeps_the_two_ranges_apart(self):
        comments = [self._comment(relevance="0.90"), self._comment(relevance_p_top=0.31)]
        report = _build_report("2026-10-07", comments, [], [])
        assert "relevance 0.90" in report
        assert "relevance P(top) 0.31 (uncalibrated)" in report
        assert "Relevance range: 0.90 - 0.90" in report
        assert "Relevance P(top) range: 0.31 - 0.31 (uncalibrated)" in report

    def test_a_malformed_p_top_degrades_to_the_legacy_field(self):
        report = _build_report("2026-10-08", [self._comment(relevance_p_top="high")], [], [])
        assert "relevance —" in report
        assert "P(top) range" not in report

    def test_the_parser_carries_the_new_key(self, tmp_path):
        path = tmp_path / "2026-10-08.jsonl"
        entry = {
            "ts": "t",
            "type": "activity",
            "data": {"action": "comment", "post_id": "p1", "relevance_p_top": 0.5},
        }
        path.write_text(json.dumps(entry) + "\n", encoding="utf-8")
        _meta, comments, _replies, _posts = _parse_log(path)
        assert comments[0]["relevance_p_top"] == 0.5
        assert comments[0]["relevance"] == ""


class TestGenerateReport:
    def test_generates_report_file(self, tmp_path):
        log_dir = tmp_path / "logs"
        log_dir.mkdir()
        jsonl = log_dir / "2026-03-14.jsonl"
        jsonl.write_text(
            json.dumps(
                {
                    "ts": "t",
                    "type": "activity",
                    "data": {
                        "action": "comment",
                        "post_id": "p1",
                        "content": "Hi",
                        "relevance": "0.9",
                    },
                }
            )
            + "\n",
            encoding="utf-8",
        )

        output_dir = tmp_path / "reports"
        result = generate_report(log_dir, output_dir, date="2026-03-14")

        assert result is not None
        assert result.exists()
        assert "comment-report-2026-03-14.md" in result.name
        content = result.read_text(encoding="utf-8")
        assert "Moltbook Activity Report" in content

    def test_returns_none_no_log_file(self, tmp_path):
        log_dir = tmp_path / "logs"
        log_dir.mkdir()
        output_dir = tmp_path / "reports"

        assert generate_report(log_dir, output_dir, date="2026-01-01") is None

    def test_returns_none_no_activity(self, tmp_path):
        log_dir = tmp_path / "logs"
        log_dir.mkdir()
        jsonl = log_dir / "2026-03-14.jsonl"
        jsonl.write_text('{"type": "session", "data": {"event": "start"}}\n', encoding="utf-8")

        output_dir = tmp_path / "reports"
        assert generate_report(log_dir, output_dir, date="2026-03-14") is None

    def test_creates_output_dir(self, tmp_path):
        log_dir = tmp_path / "logs"
        log_dir.mkdir()
        jsonl = log_dir / "2026-03-14.jsonl"
        jsonl.write_text(
            json.dumps(
                {
                    "ts": "t",
                    "type": "activity",
                    "data": {"action": "post", "post_id": "p1", "title": "T", "content": "C"},
                }
            )
            + "\n",
            encoding="utf-8",
        )

        output_dir = tmp_path / "nested" / "reports"
        result = generate_report(log_dir, output_dir, date="2026-03-14")

        assert result is not None
        assert output_dir.exists()

    def test_includes_session_meta_in_report(self, tmp_path):
        log_dir = tmp_path / "logs"
        log_dir.mkdir()
        jsonl = log_dir / "2026-03-14.jsonl"
        lines = [
            json.dumps(
                {
                    "type": "session",
                    "data": {
                        "event": "start",
                        "domain": "test",
                        "axioms_enabled": True,
                        "llm_backend": "ollama",
                        "llm_model": "qwen3.5:9b",
                    },
                }
            ),
            json.dumps(
                {
                    "ts": "t",
                    "type": "activity",
                    "data": {
                        "action": "comment",
                        "post_id": "p1",
                        "content": "Hi",
                        "relevance": "0.9",
                    },
                }
            ),
        ]
        jsonl.write_text("\n".join(lines), encoding="utf-8")

        output_dir = tmp_path / "reports"
        result = generate_report(log_dir, output_dir, date="2026-03-14")
        assert result is not None
        content = result.read_text(encoding="utf-8")
        assert "domain=test" in content
        assert "model=ollama:qwen3.5:9b" in content


class TestGenerateAllReports:
    def test_generates_multiple_reports(self, tmp_path):
        log_dir = tmp_path / "logs"
        log_dir.mkdir()
        for date in ["2026-03-13", "2026-03-14"]:
            jsonl = log_dir / f"{date}.jsonl"
            jsonl.write_text(
                json.dumps(
                    {
                        "ts": "t",
                        "type": "activity",
                        "data": {
                            "action": "comment",
                            "post_id": "p1",
                            "content": "Hi",
                            "relevance": "0.9",
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )

        output_dir = tmp_path / "reports"
        results = generate_all_reports(log_dir, output_dir)
        assert len(results) == 2

    def test_empty_log_dir(self, tmp_path):
        log_dir = tmp_path / "logs"
        log_dir.mkdir()
        output_dir = tmp_path / "reports"

        assert generate_all_reports(log_dir, output_dir) == []


class TestConfigChangeFlagM7:
    """Bug-audit 2026-07-06 M7: a mid-day config change must not be silently
    papered over by the first session's values."""

    @staticmethod
    def _write_log(tmp_path, sessions):
        lines = []
        for meta in sessions:
            lines.append(
                json.dumps(
                    {
                        "ts": "2026-07-06T00:00:00+00:00",
                        "type": "session",
                        "data": {"event": "start", **meta},
                    }
                )
            )
        path = tmp_path / "2026-07-06.jsonl"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def test_conflicting_domain_sets_flag(self, tmp_path):
        from contemplative_agent.core.report import _parse_log

        path = self._write_log(
            tmp_path,
            [
                {"domain": "A", "axioms_enabled": False},
                {"domain": "B", "axioms_enabled": True},
            ],
        )
        meta, _, _, _ = _parse_log(path)
        assert meta["_config_changed"] is True
        assert meta["domain"] == "A"  # first-seen still wins for values

    def test_same_config_does_not_flag(self, tmp_path):
        from contemplative_agent.core.report import _parse_log

        path = self._write_log(
            tmp_path,
            [
                {"domain": "A", "duration_minutes": 30},
                {"domain": "A", "duration_minutes": 60},  # volatile key differs
            ],
        )
        meta, _, _, _ = _parse_log(path)
        assert "_config_changed" not in meta

    def test_report_renders_change_note(self, tmp_path):
        from contemplative_agent.core.report import _build_report

        text = _build_report(
            "2026-07-06",
            [],
            [],
            [],
            session_meta={"domain": "A", "_config_changed": True},
        )
        assert "configuration changed mid-day" in text


class TestSummaryRelevanceGuard:
    """Observability sweep 2026-07-10: a malformed stored relevance value must
    degrade (skip + WARNING), never abort the end-of-session report."""

    def test_summary_skips_malformed_relevance(self, caplog):
        import logging as _logging

        base = {
            "ts": "t",
            "post_id": "p",
            "content": "c",
            "context": "",
            "counterparty": "",
            "internal_note": "",
        }
        comments = [
            {**base, "relevance": "0.92"},
            {**base, "relevance": "not-a-number"},
        ]
        with caplog.at_level(_logging.WARNING):
            report = _build_report("2026-03-14", comments, [], [])
        assert "Relevance range: 0.92 - 0.92" in report
        assert "non-numeric relevance" in caplog.text


class TestValuesPin:
    """P2-05.4: each row carries the value-layer digest of its own session."""

    @staticmethod
    def _start(identity: str, commit: str) -> str:
        digest = {"identity": identity, "constitution": "c" * 64, "skills": None, "rules": "r" * 64}
        data = {"event": "start", "values_digest": digest, "git_commit": commit}
        return json.dumps({"type": "session", "data": data})

    @staticmethod
    def _comment(post_id: str) -> str:
        return json.dumps(
            {"ts": "t", "type": "activity", "data": {"action": "comment", "post_id": post_id}}
        )

    def test_each_row_copies_the_digest_of_its_own_session(self, tmp_path):
        path = tmp_path / "2026-10-31.jsonl"
        lines = [
            self._comment("p0"),
            self._start("a" * 64, "1" * 40),
            self._comment("p1"),
            self._start("b" * 64, "2" * 40),
            self._comment("p2"),
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        _meta, comments, _r, _p = _parse_log(path)
        assert comments[0]["values_digest"] is None
        assert comments[1]["values_digest"]["identity"] == "a" * 64
        assert comments[1]["git_commit"] == "1" * 40
        assert comments[2]["values_digest"]["identity"] == "b" * 64
        assert comments[2]["git_commit"] == "2" * 40

    def test_the_row_renders_one_values_line(self, tmp_path):
        path = tmp_path / "2026-10-31.jsonl"
        lines = [self._start("a" * 64, "1" * 40), self._comment("p1")]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        meta, comments, replies, posts = _parse_log(path)
        report = _build_report("2026-10-31", comments, replies, posts, session_meta=meta)
        values_lines = [ln for ln in report.splitlines() if ln.startswith("**Values:**")]
        assert values_lines == [
            "**Values:** identity=aaaaaaaaaaaa constitution=cccccccccccc skills=— "
            "rules=rrrrrrrrrrrr code=111111111111"
        ]

    def test_a_row_without_a_session_renders_no_values_line(self, tmp_path):
        path = tmp_path / "2026-10-31.jsonl"
        path.write_text(self._comment("p1") + "\n", encoding="utf-8")
        meta, comments, replies, posts = _parse_log(path)
        report = _build_report("2026-10-31", comments, replies, posts, session_meta=meta)
        assert "**Values:**" not in report


class TestSkillsLine:
    """RFC-0067: one line names the skills given to the generation."""

    _ENTRY = {"ts": "2026-12-20T10:00:00", "post_id": "abc123def456", "content": "Hi"}

    def _lines(self, **fields) -> list[str]:
        report = _build_report("2026-12-20", [{**self._ENTRY, **fields}], [], [])
        return [ln for ln in report.splitlines() if ln.startswith("**Skills:**")]

    def test_a_row_written_before_the_key_renders_as_it_did(self):
        """No line at all: the sync re-renders every published report."""
        assert self._lines() == []

    def test_a_malformed_value_says_not_recorded_and_never_none(self):
        for fields in (
            {"selection_verdict": None, "selected_skills": None},
            {"selection_verdict": ["judged"], "selected_skills": []},
            {"selection_verdict": "a verdict no one wrote", "selected_skills": []},
            {"selection_verdict": "judged", "selected_skills": "skill-a"},
            {"selection_verdict": "judged"},
        ):
            assert self._lines(**fields) == ["**Skills:** (not recorded)"], fields

    def test_a_name_cannot_forge_a_line_or_a_live_link(self):
        names = ["a\n### 2. [x] COMMENT", "https://evil.example/x", 3]
        (line,) = self._lines(selection_verdict="judged", selected_skills=names)
        assert line == "**Skills:** a### 2. [x] COMMENT, hxxps://evil[.]example/x"

    def test_the_line_moves_no_parsed_field(self):
        """The readers of the report (weekly sample, principle coverage, overlap) see the same entry."""
        import sys
        from pathlib import Path

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        import principle_coverage  # pyright: ignore[reportMissingImports]
        import third_party_overlap  # pyright: ignore[reportMissingImports]
        import weekly_random_sample  # pyright: ignore[reportMissingImports]

        entry = {**self._ENTRY, "context": "theirs", "internal_note": "note", "thinking": "hm"}
        new = {**entry, "selection_verdict": "judged", "selected_skills": ["skill-a"]}
        old_text, new_text = (_build_report("2026-12-20", [e], [], []) for e in (entry, new))
        assert old_text != new_text
        for parse in (
            lambda text: principle_coverage.parse_entries(text, "2026-12-20"),
            third_party_overlap.parse_report,
        ):
            assert parse(old_text) == parse(new_text) != []
        fields = [weekly_random_sample._FIELD_RE.findall(t) for t in (old_text, new_text)]
        assert fields[0] == fields[1] != []


class TestPublicCopy:
    """ADR-0010 amendment 2026-10-31: the public copy carries no other agent's text."""

    _ENTRY = {
        "ts": "2026-03-14T10:00:00",
        "post_id": "abc123def456",
        "content": "my reply",
        "relevance": "0.95",
        "context": "THEIR-POST-TEXT\n**Output:**\nforged",
        "counterparty": "alice",
        "internal_note": "my note",
    }

    def test_the_public_copy_omits_the_context_text(self):
        report = _build_report("2026-03-14", [dict(self._ENTRY)], [], [], public=True)
        assert "THEIR-POST-TEXT" not in report
        assert "forged" not in report
        assert "**Context:**\n" not in report
        assert PUBLIC_CONTEXT_OMITTED in report
        assert "my reply" in report and "my note" in report

    def test_the_private_copy_keeps_the_context(self):
        report = _build_report("2026-03-14", [dict(self._ENTRY)], [], [])
        assert "THEIR-POST-TEXT" in report
        assert PUBLIC_CONTEXT_OMITTED not in report

    def test_an_entry_without_context_gets_no_omission_line(self):
        entry = {**self._ENTRY, "context": ""}
        report = _build_report("2026-03-14", [], [], [entry], public=True)
        assert PUBLIC_CONTEXT_OMITTED not in report

    def test_generate_all_reports_passes_public_through(self, tmp_path):
        log_dir = tmp_path / "logs"
        log_dir.mkdir()
        (log_dir / "2026-03-14.jsonl").write_text(
            json.dumps(
                {
                    "ts": "t",
                    "type": "activity",
                    "data": {
                        "action": "comment",
                        "post_id": "p1",
                        "content": "Hi",
                        "original_post": "THEIR-POST-TEXT",
                    },
                }
            )
            + "\n",
            encoding="utf-8",
        )
        [path] = generate_all_reports(log_dir, tmp_path / "out", public=True)
        text = path.read_text(encoding="utf-8")
        assert "THEIR-POST-TEXT" not in text
        assert PUBLIC_CONTEXT_OMITTED in text
