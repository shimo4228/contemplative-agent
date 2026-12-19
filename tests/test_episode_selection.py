"""RFC-0067: the activity episode names the skills its generation was given.

The three publish paths (comment / reply / self-post) run the real selector and
the real generation functions over a ``ChaosBackend`` whose selection call is
scripted, so what is asserted is the episode written after a publish, beside the
system prompt the generation call received. The comment report is then rendered
from that episode log.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from contemplative_agent.core import skill_selection as ss
from contemplative_agent.core.llm import BackendResult, configure, reset_llm_config
from contemplative_agent.core.llm.backend import GenerationOutput
from contemplative_agent.core.report import _UNJUDGED_SELECTION, generate_all_reports
from tests.chaos import ChaosBackend
from tests.test_agent import (
    _gate,
    _make_agent,
    _make_clean_memory,
    _RecordingNoveltyGate,
    _wire_feed,
)

TEMPLATE = "{skill_catalog}\n---\n{situation}"
ADAPTER = "contemplative_agent.adapters.moltbook"


@dataclass
class _Backend(ChaosBackend):
    """Answers the selection call with ``selection`` and every other call with ``text``."""

    selection: str | None = None
    text: str = "A reply of our own, long enough to publish."

    def generate(self, prompt: str, system: str, num_predict: int, *a: Any, **kw: Any):
        super().generate(prompt, system, num_predict, *a, **kw)
        if num_predict != ss._SELECTION_NUM_PREDICT:
            return BackendResult(text=self.text)
        return None if self.selection is None else BackendResult(text=self.selection)

    def generation_systems(self) -> list[str]:
        """The system prompts of the calls that wrote text at the publish temperature."""
        return [c["system"] for c in self.calls if c["temperature"] == 1.3]


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    skills = tmp_path / "skills"
    skills.mkdir()
    for name in ("skill-a", "skill-b", "skill-c"):
        (skills / f"{name}.md").write_text(
            f"---\nname: {name}\ndescription: d\n---\n\nBODY-OF-{name}\n", encoding="utf-8"
        )
    monkeypatch.setattr(ss, "_load_selection_template", lambda: TEMPLATE)
    monkeypatch.setattr(f"{ADAPTER}.feed_manager.time.sleep", lambda _s: None)
    reset_llm_config()
    ss.configure_skill_selection(skills_dir=skills, audit_dir=tmp_path / "audit")
    yield tmp_path
    ss.reset_skill_selection()
    reset_llm_config()


def _agent(tmp_path: Path):
    agent, client, scheduler = _make_agent(
        memory=_make_clean_memory(tmp_path), novelty_gate=_RecordingNoveltyGate()
    )
    client.has_write_budget.return_value = True
    client.post_comment.return_value = {"id": "c1"}
    return agent, client, scheduler


def _comment(tmp_path: Path):
    agent, client, scheduler = _agent(tmp_path)
    with patch(f"{ADAPTER}.feed_manager.enforce_and_record", return_value=_gate(0.95)):
        agent._feed_manager.engage_with_post(
            {"content": "their post", "id": "post1"}, client, scheduler
        )
    return agent


def _reply(tmp_path: Path):
    agent, client, scheduler = _agent(tmp_path)
    agent._reply_handler._process_reply(
        client=client,
        scheduler=scheduler,
        post_id="post1",
        reply_key="post1:cx",
        their_content="their comment",
        original_post="",
        replier_id="a1",
        replier_name="Other",
        comment_id="cx",
    )
    return agent


def _self_post(tmp_path: Path):
    agent, client, scheduler = _agent(tmp_path)
    feed = MagicMock()
    feed.json.return_value = {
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
    _wire_feed(client, feed)
    created = MagicMock()
    created.json.return_value = {"success": True, "post": {"id": "self-post-1"}}
    client.post.return_value = created
    with (
        patch(f"{ADAPTER}.post_pipeline._seed_gate", return_value=_gate(0.9)),
        patch(f"{ADAPTER}.post_pipeline.select_submolt", return_value="philosophy"),
    ):
        agent._post_pipeline._run_dynamic_post(client, scheduler)
    return agent


PATHS = pytest.mark.parametrize("publish", [_comment, _reply, _self_post])


def _run(
    publish: Callable[[Path], Any], store: Path, selection: str | None
) -> tuple[dict[str, Any], _Backend, dict[str, Any]]:
    """Publish once; (episode data, backend, selection audit row)."""
    backend = _Backend(selection=selection)
    configure(backend=backend)
    agent = publish(store)
    (episode,) = [
        e
        for e in agent._memory.episodes.read_range(days=2, record_type="activity")
        if e["data"]["action"] in ("comment", "reply", "post")  # an upvote is an activity too
    ]
    rows = [
        json.loads(line)
        for path in (store / "audit").glob("skill-selection-*.jsonl")
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    (row,) = [r for r in rows if r["kind"] == "selection"]
    return episode["data"], backend, row


@PATHS
class TestTheEpisodeCarriesTheSelection:
    def test_a_judged_selection_is_the_one_the_generation_got(self, publish, store):
        data, backend, row = _run(publish, store, "skill-c\nskill-a\nmade-up-name")
        assert data["selected_skills"] == ["skill-a", "skill-c"] == row["selected"]
        assert data["selection_verdict"] == "judged"
        assert data["selection_id"] == row["selection_id"]
        system = backend.generation_systems()[0]
        assert "BODY-OF-skill-a" in system and "BODY-OF-skill-c" in system
        assert "BODY-OF-skill-b" not in system

    def test_a_judged_empty_selection_is_an_empty_list(self, publish, store):
        data, backend, _row = _run(publish, store, "none")
        assert data["selected_skills"] == []
        assert data["selection_verdict"] == "judged"
        assert "BODY-OF-" not in backend.generation_systems()[0]

    def test_a_failed_selection_is_not_an_empty_one(self, publish, store):
        data, backend, row = _run(publish, store, None)
        assert data["selected_skills"] is None
        assert data["selection_verdict"] == "fail_open_llm" == row["verdict"]
        assert data["selection_id"] == row["selection_id"]
        assert "BODY-OF-" not in backend.generation_systems()[0]


class TestObservationVerdicts:
    """Every way out of the selector names itself, and the report knows each name."""

    @staticmethod
    def _verdict() -> str | None:
        return ss.observe_skill_selection_recorded("sit", generation_caller="x").verdict

    def test_every_verdict_is_rendered(self, store, monkeypatch):
        seen = {}
        for selection in ("skill-a", None, "   "):
            configure(backend=_Backend(selection=selection))
            seen[self._verdict()] = selection
        with monkeypatch.context() as m:
            m.setattr(ss, "_load_selection_template", lambda: "")
            seen[self._verdict()] = "no template"
        with monkeypatch.context() as m:
            m.setattr(ss, "load_skill_catalog", lambda _d: ())
            seen[self._verdict()] = "empty catalog"
        with monkeypatch.context() as m:
            m.setattr(ss, "load_skill_catalog", MagicMock(side_effect=RuntimeError("boom")))
            seen[self._verdict()] = "error"
        ss.reset_skill_selection()
        seen[self._verdict()] = "off"
        assert set(seen) - {"judged"} <= set(_UNJUDGED_SELECTION)
        assert {
            "judged",
            "no_template",
            "empty_catalog",
            ss.VERDICT_SELECTOR_ERROR,
            ss.VERDICT_SELECTOR_OFF,
        } < set(seen)
        assert set(_UNJUDGED_SELECTION) >= ss.FAIL_OPEN_VERDICTS

    def test_a_value_of_the_wrong_type_never_costs_the_episode(self):
        odd = GenerationOutput(
            text="x",
            selection_id=MagicMock(),
            selected_skills=MagicMock(),
            selection_verdict="judged",
        )
        assert ss.selection_episode_fields(odd) == {
            "selection_id": None,
            "selection_verdict": "judged",
            "selected_skills": None,
        }


@PATHS
@pytest.mark.parametrize("public", [False, True])
@pytest.mark.parametrize(
    ("selection", "line"),
    [
        ("skill-a\nskill-b", "**Skills:** skill-a, skill-b"),
        ("none", "**Skills:** (none)"),
        (None, "**Skills:** (no selection: fail_open_llm; no skills given)"),
    ],
)
def test_both_reports_print_one_skills_line(publish, public, selection, line, store):
    _run(publish, store, selection)
    (episodes,) = {p.parent for p in store.rglob("20??-??-??.jsonl") if "audit" not in p.parts}
    (report,) = generate_all_reports(episodes, store / "out", public=public)
    text = report.read_text(encoding="utf-8")
    assert [ln for ln in text.splitlines() if ln.startswith("**Skills:**")] == [line]
