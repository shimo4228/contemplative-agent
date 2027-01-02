# pyright: reportOptionalMemberAccess=false, reportAttributeAccessIssue=false, reportArgumentType=false
"""RFC-0087: a peer post that seeded a published self-post is no seed again for 14 days.

The pipeline runs for real from the feed to the POST; the LLM is scripted at
the ``LLMBackend`` seam (``ChaosBackend``) and the relevance gate at its
module-level seam ``_seed_gate``, whose calls are the observable for "left out
before the gate". Assertions are on those calls, the POST, and the rows of
``logs/seed-memory.jsonl``. A new Agent stands for a new session.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

from contemplative_agent.adapters.moltbook import seed_memory as sm
from contemplative_agent.adapters.moltbook.config import SEED_MEMORY_PATH
from contemplative_agent.core.llm import configure, reset_llm_config
from tests.chaos import ChaosBackend
from tests.test_agent import (
    _gate,
    _make_agent,
    _make_clean_memory,
    _RecordingNoveltyGate,
    _wire_feed,
)

PIPELINE = "contemplative_agent.adapters.moltbook.post_pipeline"
NOW = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
BODY = "a peer's own words"


@dataclass
class _ScriptedBackend(ChaosBackend):
    """Every generation answers ``text`` (the OK branch of ``ChaosBackend``)."""

    text: str = ""

    def _ok_text(self, idx: int) -> str:
        return self.text


def _peer(post_id: str) -> dict:
    return {
        "title": "a seed",
        "content": BODY,
        "id": post_id,
        "submolt_name": "philosophy",
        "author": {"name": "aria"},
    }


def _used(seed_id: str, age: timedelta, *, now: datetime | None = None) -> dict:
    ts = (now or datetime.now(timezone.utc)) - age
    return {
        "ts": ts.isoformat(timespec="seconds"),
        "event": "seed_used",
        "post_id": "self-old",
        "seed_id": seed_id,
    }


def _write(path, *lines: dict | str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in lines),
        encoding="utf-8",
    )


def _rows(event: str | None = None) -> list[dict]:
    if not SEED_MEMORY_PATH.exists():
        return []
    rows = [json.loads(x) for x in SEED_MEMORY_PATH.read_text(encoding="utf-8").splitlines()]
    return [r for r in rows if event is None or r["event"] == event]


def _session(tmp_path, *feed_ids: str, response=None, confirm: bool = True, gate=0.9):
    """One session's post cycle over a feed of *feed_ids*.

    Returns (agent, client, ids the relevance gate was asked about).
    """
    asked: list[str] = []

    def seed_gate(post, _threshold):
        asked.append(post["id"])
        return _gate(gate)

    reset_llm_config()
    # Named after the feed so the body-hash gate sees another session's body as new.
    configure(backend=_ScriptedBackend(text=f"We paused over {' and '.join(feed_ids)}."))
    try:
        with (
            patch(f"{PIPELINE}.select_submolt", return_value="philosophy"),
            patch(f"{PIPELINE}.generate_post_title", return_value="On gates and memory"),
            patch(f"{PIPELINE}._seed_gate", side_effect=seed_gate),
        ):
            agent, client, scheduler = _make_agent(
                tmp_path,
                memory=_make_clean_memory(tmp_path),
                novelty_gate=_RecordingNoveltyGate(),
            )
            agent._post_pipeline._confirm_action = lambda *_a, **_k: confirm
            feed_resp = MagicMock()
            feed_resp.json.return_value = {"posts": [_peer(i) for i in feed_ids]}
            _wire_feed(client, feed_resp)
            post_resp = MagicMock()
            post_resp.json.return_value = response or {
                "success": True,
                "post": {"id": "self-new"},
            }
            client.post.return_value = post_resp
            agent._post_pipeline.run_cycle(client, scheduler)
            return agent, client, asked
    finally:
        reset_llm_config()


def _posted(client) -> int:
    return sum(1 for c in client.post.call_args_list if c.args and c.args[0] == "/posts")


class TestRecordedOnPublish:
    def test_each_seed_is_recorded_with_its_self_post(self, tmp_path):
        _, client, _ = _session(tmp_path, "p1", "p2")

        assert _posted(client) == 1
        rows = _rows()
        assert {(r["event"], r["post_id"], r["seed_id"]) for r in rows} == {
            ("seed_used", "self-new", "p1"),
            ("seed_used", "self-new", "p2"),
        }
        assert BODY not in SEED_MEMORY_PATH.read_text(encoding="utf-8")
        assert set(rows[0]) <= {"ts", "event", "post_id", "seed_id", "run_id", "session_id"}

    @pytest.mark.parametrize(
        "outcome",
        [
            {"confirm": False},
            {"response": {"success": False}},
            # Created but the verification handshake cannot be met: invisible.
            {"response": {"success": True, "post": {"id": "self-new", "verification": "odd"}}},
        ],
        ids=["declined", "create-refused", "unverified"],
    )
    def test_an_unpublished_self_post_uses_nothing(self, tmp_path, outcome):
        _session(tmp_path, "p1", **outcome)
        assert _rows() == []

        _, _, asked = _session(tmp_path, "p1")
        assert asked == ["p1"]

    def test_a_failed_write_leaves_the_published_post_recorded(self, tmp_path, caplog):
        SEED_MEMORY_PATH.mkdir(parents=True)  # neither readable nor appendable
        with caplog.at_level(logging.WARNING, logger=sm.__name__):
            agent, client, _ = _session(tmp_path, "p1")

        assert _posted(client) == 1
        assert "self-new" in agent._ctx.own_post_ids
        assert [r.post_id for r in agent._ctx.memory.get_recent_posts(limit=5)] == ["self-new"]
        assert len(agent._post_pipeline._novelty_gate.recorded) == 1
        assert [r.levelname for r in caplog.records] == ["WARNING", "WARNING"]  # read, write


class TestLeftOutOfTheCandidates:
    def test_a_used_post_is_not_asked_about_in_the_next_session(self, tmp_path):
        _session(tmp_path, "p1")
        _, client, asked = _session(tmp_path, "p1", "p2")

        assert asked == ["p2"]
        assert _posted(client) == 1
        assert [r["seed_id"] for r in _rows("seed_used")] == ["p1", "p2"]

    def test_a_used_post_comes_back_after_the_window(self, tmp_path):
        _write(
            SEED_MEMORY_PATH,
            _used("old", timedelta(days=sm.SEED_REUSE_DAYS, minutes=5)),
            _used("recent", timedelta(days=sm.SEED_REUSE_DAYS) - timedelta(minutes=5)),
        )
        _, _, asked = _session(tmp_path, "old", "recent")
        assert asked == ["old"]

    def test_no_candidate_left_skips_the_cycle_under_its_own_reason(self, tmp_path):
        _write(SEED_MEMORY_PATH, _used("p1", timedelta(days=1)), _used("p2", timedelta(days=2)))
        _, client, asked = _session(tmp_path, "p1", "p2")

        assert asked == []
        assert _posted(client) == 0
        (row,) = _rows("all_candidates_used")
        assert row["candidates"] == 2

    @pytest.mark.parametrize("feed", [(), ("p1",)], ids=["empty-feed", "gate-closed"])
    def test_the_other_skips_do_not_carry_that_reason(self, tmp_path, feed):
        _, client, _ = _session(tmp_path, *feed, gate=0.1)
        assert _posted(client) == 0
        assert _rows() == []


class TestReadFaults:
    @pytest.fixture
    def path(self, tmp_path):
        return tmp_path / "logs" / "seed-memory.jsonl"

    def _read_twice(self, path, caplog) -> frozenset[str]:
        """Two cycles of one session: the fault is said once."""
        memory = sm.SeedMemory(path)
        with caplog.at_level(logging.WARNING, logger=sm.__name__):
            first = memory.recent_ids(now=NOW)
            assert memory.recent_ids(now=NOW) == first
        assert len(caplog.records) == 1
        return first

    def test_missing_file(self, path, caplog):
        assert self._read_twice(path, caplog) == frozenset()

    def test_unreadable_file(self, path, caplog):
        path.mkdir(parents=True)
        assert self._read_twice(path, caplog) == frozenset()

    def test_broken_lines_lose_only_themselves(self, path, caplog):
        _write(
            path,
            _used("p1", timedelta(days=1), now=NOW),
            '{"ts": "2027-01-01T00:0',
            "[]",
            {"ts": "2027-01-01T00:00:00+00:00", "event": "seed_used"},
            {"ts": "not a time", "event": "seed_used", "seed_id": "p3"},
            {"ts": 5, "event": "seed_used", "seed_id": "p4"},
            _used("p2", timedelta(days=2), now=NOW),
        )
        with path.open("ab") as f:
            f.write(b"\xff\xfe\n")
        assert self._read_twice(path, caplog) == {"p1", "p2"}

    def test_a_healthy_file_is_silent(self, path, caplog):
        memory = sm.SeedMemory(path)
        memory.record_used("self-1", ["p1"])
        memory.record_all_used(3)
        with caplog.at_level(logging.WARNING, logger=sm.__name__):
            assert memory.recent_ids() == {"p1"}
        assert caplog.records == []

    def test_an_unusable_id_is_said_and_not_written(self, path, caplog):
        memory = sm.SeedMemory(path)
        with caplog.at_level(logging.WARNING, logger=sm.__name__):
            memory.record_used("self-1", ["p1", "", "bad\nid"])
        assert [json.loads(x)["seed_id"] for x in path.read_text().splitlines()] == ["p1"]
        assert len(caplog.records) == 1
