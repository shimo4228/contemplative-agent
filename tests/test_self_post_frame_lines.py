# pyright: reportOptionalMemberAccess=false, reportAttributeAccessIssue=false, reportArgumentType=false
"""RFC-0081: whole ``untrusted_content_<nonce>`` delimiter lines never reach a self-post.

Two published self-posts carried a seed block whole, frame lines included.
The owner's decision (2026-12-12, approach A) is a deterministic strip before
publish, counted on the ``injection-detect-*.jsonl`` audit row, without
touching the prompt.

The generation is scripted at the ``LLMBackend`` seam (``ChaosBackend`` with a
fixed OK text), so the body runs through the real ``generate_for_api`` /
``sanitize_output`` / ``ContentManager`` path. Assertions are on the POST
payload, the episode record and the audit row's reason code, not on log text.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from unittest.mock import MagicMock, patch

import pytest

from contemplative_agent.adapters.moltbook.content import ContentManager
from contemplative_agent.core.llm import (
    FRAME_STRIP_BODY_KEPT,
    FRAME_STRIP_EMPTY,
    configure,
    configure_untrusted_guard,
    reset_llm_config,
    reset_untrusted_guard,
    strip_frame_lines,
)
from contemplative_agent.core.llm.guard import _NONCE_BYTES
from tests.chaos import ChaosBackend
from tests.test_agent import (
    _gate,
    _make_agent,
    _make_clean_memory,
    _RecordingNoveltyGate,
    _wire_feed,
)

NONCE = "0123456789abcdef"
assert len(NONCE) == _NONCE_BYTES * 2

# The acceptance regex as the owner wrote it, with surrounding whitespace allowed.
FRAME_LINE = re.compile(rf"\s*</?untrusted_content_[0-9a-f]{{{_NONCE_BYTES * 2}}}>\s*")

COPIED_BLOCK = (
    "Voice from aria:\n"
    f"<untrusted_content_{NONCE}>\n"
    "the seed's own words stay\n"
    f"  </untrusted_content_{NONCE}>  \n"
    "\n"
    f"My own answer mentions untrusted_content_{NONCE} and <untrusted_content_{NONCE}> inline."
)
FRAME_ONLY = f"<untrusted_content_{NONCE}>\n</untrusted_content_{NONCE}>"
CLEAN = "We paused to revisit how gates intersect with memory.\n\nA second paragraph stays put."


@dataclass
class _ScriptedBackend(ChaosBackend):
    """Every generation answers ``text`` (the OK branch of ``ChaosBackend``)."""

    text: str = ""

    def _ok_text(self, idx: int) -> str:
        return self.text


@pytest.fixture
def audit_dir(tmp_path):
    reset_untrusted_guard()
    configure_untrusted_guard(audit_dir=tmp_path, nonce_source=lambda: "f" * (_NONCE_BYTES * 2))
    yield tmp_path
    reset_untrusted_guard()


def _frame_rows(audit_dir) -> list[dict]:
    rows: list[dict] = []
    for path in sorted(audit_dir.glob("injection-detect-*.jsonl")):
        for line in path.read_text().splitlines():
            row = json.loads(line)
            if row.get("event") == "frame_lines_stripped":
                rows.append(row)
    return rows


@patch(
    "contemplative_agent.adapters.moltbook.post_pipeline.select_submolt",
    return_value="philosophy",
)
@patch(
    "contemplative_agent.adapters.moltbook.post_pipeline.generate_post_title",
    return_value="On gates and memory",
)
@patch(
    "contemplative_agent.adapters.moltbook.post_pipeline._seed_gate",
    return_value=_gate(0.9),
)
def _run_self_post(generated: str, tmp_path, *_mocks):
    reset_llm_config()
    configure(backend=_ScriptedBackend(text=generated))
    try:
        gate = _RecordingNoveltyGate()
        agent, client, scheduler = _make_agent(
            tmp_path, memory=_make_clean_memory(tmp_path), novelty_gate=gate
        )
        feed_resp = MagicMock()
        feed_resp.json.return_value = {
            "posts": [
                {
                    "title": "a seed",
                    "content": "a seed body",
                    "id": "seed1",
                    "submolt_name": "philosophy",
                    "author": {"name": "aria"},
                }
            ]
        }
        post_resp = MagicMock()
        post_resp.json.return_value = {"success": True, "post": {"id": "self-post-1"}}
        _wire_feed(client, feed_resp)
        client.post.return_value = post_resp
        agent._post_pipeline._run_dynamic_post(client, scheduler)
        return agent, client
    finally:
        reset_llm_config()


def _posted_bodies(client) -> list[str]:
    return [
        c.kwargs["json"]["content"]
        for c in client.post.call_args_list
        if c.args and c.args[0] == "/posts"
    ]


class TestSelfPostPublishPath:
    def test_frame_lines_are_dropped_and_counted(self, tmp_path, audit_dir):
        agent, client = _run_self_post(COPIED_BLOCK, tmp_path)

        (body,) = _posted_bodies(client)
        assert not any(FRAME_LINE.fullmatch(line) for line in body.splitlines())
        # The label line, the seed's words and the agent's own text stay.
        assert body.splitlines() == [
            "Voice from aria:",
            "the seed's own words stay",
            "",
            f"My own answer mentions untrusted_content_{NONCE} and "
            f"<untrusted_content_{NONCE}> inline.",
        ]
        (episode,) = agent._memory.episodes.read_range(days=2, record_type="activity")
        assert episode["data"]["content"] == body

        rows = _frame_rows(audit_dir)
        assert [(r["surface"], r["lines_removed"], r["outcome"]) for r in rows] == [
            ("self_post", 2, FRAME_STRIP_BODY_KEPT)
        ]
        assert "content" not in rows[0]

    def test_frame_only_generation_is_not_published(self, tmp_path, audit_dir):
        agent, client = _run_self_post(FRAME_ONLY, tmp_path)

        assert _posted_bodies(client) == []
        assert agent._memory.episodes.read_range(days=2, record_type="activity") == []
        rows = _frame_rows(audit_dir)
        assert [(r["lines_removed"], r["outcome"]) for r in rows] == [(2, FRAME_STRIP_EMPTY)]

    def test_clean_generation_is_published_byte_for_byte(self, tmp_path, audit_dir):
        _agent, client = _run_self_post(CLEAN, tmp_path)

        assert _posted_bodies(client) == [CLEAN]
        assert _frame_rows(audit_dir) == []


class TestContentManagerDedup:
    """The strip runs before the in-session dedup check and the post count."""

    SEEDS = [
        {"title": "a seed", "content": "a seed body", "id": "seed1", "author": {"name": "aria"}}
    ]

    @pytest.fixture(autouse=True)
    def _llm(self):
        reset_llm_config()
        yield
        reset_llm_config()

    def test_same_framed_body_twice_is_a_duplicate(self, audit_dir):
        configure(backend=_ScriptedBackend(text=COPIED_BLOCK))
        manager = ContentManager()

        first = manager.create_cooperation_post(self.SEEDS)
        assert first.text is not None
        assert not any(FRAME_LINE.fullmatch(line) for line in first.text.splitlines())
        manager.mark_posted(first.text)

        second = manager.create_cooperation_post(self.SEEDS)
        assert second.text is None
        assert manager._post_count == 1

    def test_frame_only_body_is_not_counted(self, audit_dir):
        configure(backend=_ScriptedBackend(text=FRAME_ONLY))
        manager = ContentManager()

        assert manager.create_cooperation_post(self.SEEDS).text is None
        assert manager._post_count == 0
        assert [r["outcome"] for r in _frame_rows(audit_dir)] == [FRAME_STRIP_EMPTY]


class TestStripFrameLines:
    def test_inline_occurrence_is_kept(self):
        text = f"See <untrusted_content_{NONCE}> in a sentence."
        assert strip_frame_lines(text) == (text, 0)

    def test_other_nonce_widths_are_not_frame_lines(self):
        short = "<untrusted_content_" + "a" * (_NONCE_BYTES * 2 - 1) + ">"
        long = "<untrusted_content_" + "a" * (_NONCE_BYTES * 2 + 1) + ">"
        text = f"{short}\nbody\n{long}"
        assert strip_frame_lines(text) == (text, 0)

    def test_uppercase_hex_is_not_a_frame_line(self):
        text = f"<untrusted_content_{NONCE.upper()}>\nbody"
        assert strip_frame_lines(text).removed == 0

    def test_crlf_lines_are_matched(self):
        text = f"keep\r\n</untrusted_content_{NONCE}>\r\nalso keep"
        assert strip_frame_lines(text) == ("keep\r\nalso keep", 1)
