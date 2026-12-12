"""Rewrites of existing skills: insight writes them, the gate swaps them (RFC-0084).

Pinned here: one rewrite per target skill per run; the original's name and
title survive; a run that cannot stage writes none; adoption is refused unless
the same run archives the original, and refused when the original changed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from contemplative_agent.cli.adopt import _handle_adopt_staged
from contemplative_agent.cli.staging import StageItem, _stage_results
from contemplative_agent.core import insight
from contemplative_agent.core.knowledge_store import pattern_id
from contemplative_agent.core.text_utils import skill_theme
from tests.chaos import ChaosBackend

ORIGINAL = (
    '---\nname: ask-first\ndescription: "Ask before reacting to a claim"\n'
    "origin: auto-extracted\n---\n\n# Asking First\n\nAsk one question before answering.\n"
)
NEW_BODY = "Ask which measure the claim rests on before answering."
NEW_DESCRIPTION = "Ask which measure a claim rests on before reacting to it"


def _skills(tmp_path: Path, name: str = "ask-first-20260701.md") -> Path:
    skills = tmp_path / "skills"
    skills.mkdir(exist_ok=True)
    (skills / name).write_text(ORIGINAL, encoding="utf-8")
    return skills


def _request(pattern: dict, topic: str = "cluster-1", target: str = "ask-first", reason="measure"):
    pid = pattern_id(pattern)
    return insight._RevisionRequest(topic, target, reason, (pid,), (pid,))


PATTERNS = [{"pattern": f"observation {i}", "distilled": f"2026-12-0{i}"} for i in (1, 2)]
BY_ID = {pattern_id(p): p for p in PATTERNS}


def _write(tmp_path: Path, requests, skills: Path, outputs):
    from contemplative_agent.core.llm import configure, reset_llm_config

    backend = ScriptedBackend(outputs)
    log = tmp_path / "stages.jsonl"
    reset_llm_config()
    configure(backend=backend)
    try:
        written, abstained = insight._write_revisions(requests, skills, BY_ID, log)
    finally:
        reset_llm_config()
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    return written, abstained, rows, backend


OK = (NEW_BODY, json.dumps({"description": NEW_DESCRIPTION}))


class ScriptedBackend(ChaosBackend):
    """Answer each call with the next scripted text."""

    def __init__(self, texts):
        super().__init__()
        self.texts = list(texts)

    def _ok_text(self, idx: int) -> str:
        return self.texts[idx]


class TestWriteRevisions:
    def test_the_rewrite_keeps_the_identity_and_replaces_the_text(self, tmp_path):
        skills = _skills(tmp_path)
        written, abstained, rows, _ = _write(tmp_path, [_request(PATTERNS[0])], skills, OK)
        assert not abstained
        (result,) = written
        assert skill_theme(result.text) == ("ask-first", NEW_DESCRIPTION)
        assert "# Asking First" in result.text and NEW_BODY in result.text
        assert result.revises is not None
        assert result.revises.filename == "ask-first-20260701.md"
        assert result.revises.sha256 == hashlib.sha256(ORIGINAL.encode()).hexdigest()
        assert result.target_path.parent == skills
        assert [(r["kind"], r["verdict"], r["reason"]) for r in rows] == [
            ("insight_revision", "revised", None)
        ]

    def test_a_name_longer_than_a_slug_is_kept_whole(self, tmp_path):
        """The name is the selection key; a shortened one would lose its history."""
        name = "identifying-structural-tensions-via-system-metaphors"
        skills = tmp_path / "skills"
        skills.mkdir()
        (skills / "old.md").write_text(ORIGINAL.replace("ask-first", name), encoding="utf-8")
        written, _, _, _ = _write(tmp_path, [_request(PATTERNS[0], target=name)], skills, OK)
        assert skill_theme(written[0].text)[0] == name

    def test_two_clusters_for_one_skill_make_one_rewrite_from_both(self, tmp_path):
        requests = [
            _request(PATTERNS[0], "cluster-1", reason="first reason"),
            _request(PATTERNS[1], "cluster-2", reason="second reason"),
        ]
        written, _, rows, backend = _write(tmp_path, requests, _skills(tmp_path), OK)
        assert len(written) == 1 and len(rows) == 1
        prompt = backend.calls[0]["prompt"]
        for piece in ("first reason", "second reason", "observation 1", "observation 2"):
            assert piece in prompt
        assert written[0].revises is not None
        assert written[0].revises.evidence_count == 2

    @pytest.mark.parametrize(
        ("outputs", "reason"),
        [
            (("NOTHING-PROMOTABLE",), "nothing_promotable"),
            ((NEW_BODY, json.dumps({"description": "short"})), "description_invalid"),
        ],
    )
    def test_a_rewrite_that_fails_says_why_and_writes_nothing(self, tmp_path, outputs, reason):
        written, abstained, rows, _ = _write(
            tmp_path, [_request(PATTERNS[0])], _skills(tmp_path), outputs
        )
        assert written == []
        assert abstained == {reason: 1}
        assert (rows[0]["verdict"], rows[0]["reason"]) == (None, reason)

    def test_two_files_under_one_name_are_not_guessed_between(self, tmp_path):
        skills = _skills(tmp_path)
        _skills(tmp_path, "ask-first-20260801.md")
        _, abstained, _, backend = _write(tmp_path, [_request(PATTERNS[0])], skills, OK)
        assert abstained == {"path_unresolved": 1}
        assert backend.calls == []

    @pytest.mark.parametrize("stage", [True, False])
    def test_only_a_staged_run_writes_them(self, tmp_path, stage):
        """Interactive insight cannot archive the original, so it records only."""
        verdict = insight.insight_stages.NamingVerdict("revise", "ask-first", "r", ())
        from contemplative_agent.core.memory import KnowledgeStore

        ks = KnowledgeStore(path=tmp_path / "knowledge.json")
        for i in range(4):
            ks.add_learned_pattern(
                f"observation {i} long enough to clear the gate", embedding=[1.0]
            )
        ks.save()
        with (
            patch.object(insight.StoreIndex, "build", return_value=MagicMock()),
            patch.object(insight.insight_stages, "judge_naming", return_value=verdict),
            patch.object(insight, "_write_revisions", return_value=([], Counter())) as write,
        ):
            result = insight.extract_insight(
                ks, tmp_path / "skills", full=True, write_revisions=stage
            )
        assert write.called is stage
        assert not isinstance(result, str)
        assert result.abstained["revise"] == 1


@pytest.mark.parametrize(
    ("reason", "kept"), [("llm_none", True), ("path_unresolved", False), ("body_invalid", False)]
)
def test_only_a_silent_model_keeps_the_window_for_next_week(reason, kept):
    """``path_unresolved`` repeats on the same files; it must not hold the window open."""
    result = insight.InsightResult(skills=(), revision_abstained=Counter({reason: 1}))
    assert result.window_unread is kept


class TestAdoptRevision:
    def _stage(self, tmp_path: Path) -> tuple[Path, Path]:
        skills = _skills(tmp_path)
        staged = tmp_path / ".staged"
        new = "ask-first-20261219.md"
        item = StageItem(
            new,
            ORIGINAL.replace("Ask one question before answering.", NEW_BODY),
            skills / new,
            revises={
                "file": "ask-first-20260701.md",
                "sha256": hashlib.sha256(ORIGINAL.encode()).hexdigest(),
                "change_reason": "measure",
                "evidence_count": 1,
            },
        )
        with self._env(tmp_path, staged):
            assert _stage_results([item], command="insight")
        return skills, staged

    def _env(self, tmp_path, staged):
        return patch.multiple(
            "contemplative_agent.adapters.moltbook.config",
            STAGED_DIR=staged,
            MOLTBOOK_DATA_DIR=tmp_path,
        )

    def _run(self, tmp_path, staged, **files) -> None:
        args = {"yes": False, "reject_rest": False, "reason": "t", "reason_code": "other"}
        for key, line in files.items():
            if isinstance(line, str):
                path = tmp_path / key
                path.write_text(line + "\n", encoding="utf-8")
                args[key] = str(path)
            else:
                args[key] = line
        with (
            self._env(tmp_path, staged),
            patch(
                "contemplative_agent.cli.approval.AUDIT_LOG_PATH", tmp_path / "logs" / "audit.jsonl"
            ),
        ):
            _handle_adopt_staged(argparse.Namespace(**args), MagicMock())

    PAIR = "ask-first-20260701.md superseded-by ask-first-20261219.md"

    def test_adopted_with_its_pair_the_original_moves_to_the_archive(self, tmp_path):
        skills, staged = self._stage(tmp_path)
        self._run(tmp_path, staged, adopt_names="ask-first-20261219.md", archive_names=self.PAIR)
        assert [p.name for p in skills.glob("*.md")] == ["ask-first-20261219.md"]
        assert NEW_BODY in (skills / "ask-first-20261219.md").read_text()
        assert (skills / ".archive" / "ask-first-20260701.md").exists()

    @pytest.mark.parametrize(
        "files",
        [
            {"adopt_names": "ask-first-20261219.md"},
            {"yes": True},
            {"adopt_names": "ask-first-20261219.md", "archive_names": "ask-first-20260701.md"},
        ],
    )
    def test_adopting_without_the_pair_moves_nothing(self, tmp_path, files):
        skills, staged = self._stage(tmp_path)
        with pytest.raises(SystemExit) as exc:
            self._run(tmp_path, staged, **files)
        assert exc.value.code == 2
        assert [p.name for p in skills.glob("*.md")] == ["ask-first-20260701.md"]
        assert (staged / "ask-first-20261219.md").exists()

    def test_a_changed_original_is_refused(self, tmp_path):
        skills, staged = self._stage(tmp_path)
        (skills / "ask-first-20260701.md").write_text(ORIGINAL + "edited\n", encoding="utf-8")
        with pytest.raises(SystemExit) as exc:
            self._run(
                tmp_path, staged, adopt_names="ask-first-20261219.md", archive_names=self.PAIR
            )
        assert exc.value.code == 2
        assert [p.name for p in skills.glob("*.md")] == ["ask-first-20260701.md"]

    def test_rejecting_needs_no_pair_and_leaves_the_original(self, tmp_path):
        skills, staged = self._stage(tmp_path)
        self._run(tmp_path, staged, reject_names="ask-first-20261219.md")
        assert [p.name for p in skills.glob("*.md")] == ["ask-first-20260701.md"]
        assert not (staged / "ask-first-20261219.md").exists()
