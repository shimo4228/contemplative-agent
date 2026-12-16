# pyright: reportPrivateUsage=false
"""The session spends its share of the day's engagement target (RFC-0075 S60).

Pinned: one session's quota is ceil((50 - already today) / sessions left in the
day, this one included), 0 when nothing is left; replies spend it first and the
feed takes the rest, and a candidate the quota stops is recorded
``not_reached_session_quota`` in its order log. Pinned with it, the three
design choices the S57 acceptance left: a reply the platform refused with a
429 stays open for the next cycle, while every other failed or unverified write
is declined and marked read (carrying is safe only when the write is known not
to have happened) and a rejected parent is retired; an unverified reply's key
stays out of the dedup ledger, so a later scan of the tree replies again
(RFC-0083 (b)); a
notification that names its comment keys the reply on that comment, so the
notification route and the post's tree cannot reply to it twice (and a key the
notification route wrote under the notification's id still counts); a reply
episode carries its P(top), and the comment report shows it.

The LLM seams are the two backends (``configure``): ``Score4ByMarker`` answers
the score4 question by a marker word, ``ChaosBackend`` generates. Nothing
inside the handlers is patched.
"""

from __future__ import annotations

import dataclasses
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import cast
from unittest.mock import MagicMock

import pytest

from contemplative_agent.adapters.moltbook import (
    feed_manager as fm_module,
    feed_order,
    relevance_gate,
    reply_order,
)
from contemplative_agent.adapters.moltbook.client import MoltbookClientError
from contemplative_agent.adapters.moltbook.config import (
    DAILY_ENGAGEMENT_TARGET,
    SCHEDULED_SESSION_INTERVAL_HOURS,
)
from contemplative_agent.adapters.moltbook.session_quota import (
    plan_session_quota,
    session_quota,
)
from contemplative_agent.core.llm import configure, reset_llm_config
from contemplative_agent.core.report import _build_report, _parse_log
from contemplative_agent.core.scheduler import Scheduler
from tests._score4_stub import Score4ByMarker
from tests.chaos import ChaosBackend
from tests.test_agent import _make_agent

THRESHOLD = 0.3
JST = timezone(timedelta(hours=9))


@pytest.fixture(autouse=True)
def generation(monkeypatch):
    # The feed's pacing sleep after a comment draws its length here.
    monkeypatch.setattr(fm_module.random, "uniform", lambda a, b: 0.0)
    reset_llm_config()
    backend = ChaosBackend()
    configure(backend=backend)
    yield backend
    reset_llm_config()
    feed_order.reset_feed_order()


def _comment(cid: str, marker: str, author: str) -> dict:
    return {
        "id": cid,
        "content": f"A short comment about {marker} and nothing else.",
        "author": {"name": author},
    }


def _post(pid: str, marker: str) -> dict:
    return {"id": pid, "content": f"A short post about {marker} and nothing else."}


def _agent(tmp_path, comments=(), *, p_by_marker, posts=()):
    configure(decision_backend=Score4ByMarker(p_by_marker))
    reply_order.configure_reply_order(audit_dir=tmp_path / "logs")
    feed_order.configure_feed_order(audit_dir=tmp_path / "logs")
    relevance_gate.configure_relevance_gate(audit_dir=tmp_path / "logs")
    agent, client, scheduler = _make_agent(tmp_path, content=MagicMock())
    for collaborator in (agent._reply_handler, agent._feed_manager):
        collaborator._domain = dataclasses.replace(
            collaborator._domain, relevance_threshold_score4=THRESHOLD
        )
    client.has_read_budget.return_value = True
    client.has_write_budget.return_value = True
    client.get_post_comments.return_value = list(comments)
    client.get_following_feed.return_value = []
    client.get_submolt_feed.return_value = list(posts)
    client.upvote_post.return_value = True
    client.post_comment.return_value = {"comment": {"id": "r1"}}
    content = cast(MagicMock, agent._feed_manager._get_content())
    content.create_comment.return_value = MagicMock(
        text="a comment", thinking="", selection_id=None
    )
    return agent, client, scheduler


def _home(*post_ids: str) -> dict:
    return {
        "activity_on_your_posts": [
            {"post_id": pid, "new_notification_count": 1} for pid in post_ids
        ]
    }


def _rows(logs: Path, prefix: str) -> list[dict]:
    return [
        json.loads(line)
        for path in sorted(logs.glob(f"{prefix}*.jsonl"))
        for line in path.read_text(encoding="utf-8").splitlines()
    ]


def _reasons(logs: Path, prefix: str, key: str) -> dict[str, str]:
    return {r[key]: r["reason"] for r in _rows(logs, prefix)}


class TestPlan:
    def test_forty_issued_and_two_sessions_left_is_five(self):
        """(i) 12:00 JST, the day closes at 20:00: this session and 18:00 are left."""
        now = datetime(2026, 11, 28, 12, 0, 5, tzinfo=JST)
        plan = plan_session_quota(
            now=now,
            issued=40,
            window_end=datetime(2026, 11, 28, 20, 0, tzinfo=JST),
            session_minutes=60,
        )
        assert (plan.sessions_left, plan.quota, plan.issued) == (2, 5, 40)
        assert plan.target == DAILY_ENGAGEMENT_TARGET == 50
        assert not plan.next_window

    def test_fifty_or_more_issued_is_zero(self):
        """(ii) Nothing left of the target: the session says nothing."""
        now = datetime(2026, 11, 28, 6, 0, 5, tzinfo=JST)
        end = datetime(2026, 11, 28, 20, 0, tzinfo=JST)
        for issued in (50, 51, 300):
            plan = plan_session_quota(now=now, issued=issued, window_end=end, session_minutes=60)
            assert plan.quota == 0
        assert session_quota(50, 50, 3) == 0
        assert session_quota(50, 49, 3) == 1

    def test_a_fresh_day_spreads_over_four_sessions(self):
        """No live window: it opens now, and the four scheduled sessions share 50."""
        now = datetime(2026, 11, 28, 0, 0, 30, tzinfo=JST)
        plan = plan_session_quota(now=now, issued=12, window_end=None, session_minutes=60)
        assert SCHEDULED_SESSION_INTERVAL_HOURS == 6
        assert (plan.issued, plan.sessions_left, plan.quota) == (0, 4, 13)

    def test_a_day_that_closes_before_this_sessions_midpoint_counts_it_in_the_next(self):
        """The 18:00 session against a day that closes 18:05 plans against the next day.

        Planned against the 5-minute stub it would get 50 - issued (often 0),
        and one session in five would stay silent.
        """
        now = datetime(2026, 11, 28, 18, 0, 5, tzinfo=JST)
        plan = plan_session_quota(
            now=now,
            issued=50,
            window_end=datetime(2026, 11, 28, 18, 5, tzinfo=JST),
            session_minutes=60,
        )
        assert plan.next_window
        assert (plan.issued, plan.sessions_left, plan.quota) == (0, 4, 13)

    def test_the_scheduler_day_is_read_without_moving_it(self, tmp_path):
        path = tmp_path / "rate_state.json"
        start = time.time() - 3600
        path.write_text(
            json.dumps(
                {
                    "last_post_time": 0.0,
                    "last_comment_time": start,
                    "comments_today": 7,
                    "day_start": start,
                }
            )
        )
        scheduler = Scheduler(state_path=path)
        assert scheduler.daily_window() == (7, pytest.approx(start + 86400))
        expired = Scheduler(state_path=path)
        expired._day_start = start - 86400
        expired._save_state()
        before = path.read_text()
        assert expired.daily_window() == (0, None)
        assert path.read_text() == before


class TestSessionPlanOnTheAgent:
    def test_the_plan_sets_the_quota_and_lands_on_the_session_end_episode(self, tmp_path):
        agent, _client, _ = _make_agent(tmp_path)
        agent._scheduler = Scheduler(state_path=None)
        agent._plan_session_quota(agent._get_scheduler(), 60)
        plan = agent._session_quota
        # No live window (in-memory state): the day opens now, so the sessions
        # left are this one and every scheduled start in the next 24 h.
        assert plan is not None and plan.issued == 0 and plan.sessions_left in (4, 5)
        assert plan.quota == session_quota(50, 0, plan.sessions_left)
        assert not agent._ctx.session_quota_reached

        agent._log_session_end(60)

        (end,) = [
            e["data"]
            for e in agent._memory.episodes.read_range(days=1, record_type="session")
            if e["data"].get("event") == "end"
        ]
        assert end["session_quota"] == {**plan.as_record(), "spoken": 0}
        assert "session_quota_error" not in end

    def test_an_unreadable_day_leaves_the_session_unplanned_and_says_so(self, tmp_path):
        agent, _client, scheduler = _make_agent(tmp_path)  # a MagicMock scheduler
        agent._plan_session_quota(scheduler, 60)
        assert agent._session_quota is None
        assert not agent._ctx.session_quota_reached

        agent._log_session_end(60)

        (end,) = [
            e["data"]
            for e in agent._memory.episodes.read_range(days=1, record_type="session")
            if e["data"].get("event") == "end"
        ]
        assert end["session_quota"] is None
        assert end["session_quota_error"]


class TestRepliesSpendTheQuota:
    def test_the_sixth_passed_reply_is_not_reached_session_quota(self, tmp_path):
        """(i) A quota of 5 over seven passed comments: five replied, two recorded unreached."""
        markers = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf"]
        comments = [_comment(f"c{i}", m, f"Author{i}") for i, m in enumerate(markers)]
        p_by_marker = {m: 0.9 - 0.1 * i for i, m in enumerate(markers)}
        agent, client, scheduler = _agent(tmp_path, comments, p_by_marker=p_by_marker)
        agent._ctx.set_session_quota(5)

        agent._reply_handler.run_cycle_from_home(client, scheduler, time.time() + 3600, _home("p1"))

        parents = [c.kwargs.get("parent_id") for c in client.post_comment.call_args_list]
        assert parents == ["c0", "c1", "c2", "c3", "c4"]
        reasons = _reasons(tmp_path / "logs", "reply-order-", "comment_id")
        assert [reasons[f"c{i}"] for i in range(7)] == ["replied"] * 5 + [
            "not_reached_session_quota"
        ] * 2
        assert agent._ctx.session_spoken == 5
        # The unreached comments carry to the next session: the post stays unread.
        client.mark_notifications_read_by_post.assert_not_called()

    def test_a_spent_quota_replies_to_nothing(self, tmp_path):
        """(ii) A quota of 0: every passed comment is recorded, none is replied to."""
        comments = [_comment("c1", "alpha", "Alice"), _comment("c2", "bravo", "Bob")]
        agent, client, scheduler = _agent(
            tmp_path, comments, p_by_marker={"alpha": 0.9, "bravo": 0.1}
        )
        agent._ctx.set_session_quota(0)

        agent._reply_handler.run_cycle_from_home(client, scheduler, time.time() + 3600, _home("p1"))

        client.post_comment.assert_not_called()
        reasons = _reasons(tmp_path / "logs", "reply-order-", "comment_id")
        # Still scored: the cut is recorded as before, the quota stops only speaking.
        assert reasons == {"c1": "not_reached_session_quota", "c2": "below_threshold"}

    def test_replies_that_spend_the_quota_leave_the_feed_silent(self, tmp_path):
        """(iii) Replies first: a quota of 1 taken by a reply leaves the passed post unengaged."""
        agent, client, scheduler = _agent(
            tmp_path,
            [_comment("c1", "alpha", "Alice")],
            p_by_marker={"alpha": 0.9, "bravo": 0.9},
            posts=[_post("fp1", "bravo")],
        )
        agent._ctx.set_session_quota(1)

        agent._reply_handler.run_cycle_from_home(client, scheduler, time.time() + 3600, _home("p1"))
        agent._run_feed_cycle(time.time() + 3600)

        assert [c.args[0] for c in client.post_comment.call_args_list] == ["p1"]
        assert _reasons(tmp_path / "logs", "feed-order-", "post_id") == {
            "fp1": "not_reached_session_quota"
        }
        client.upvote_post.assert_not_called()

    def test_with_quota_left_the_feed_comments_and_counts(self, tmp_path):
        agent, client, _ = _agent(
            tmp_path, p_by_marker={"bravo": 0.9}, posts=[_post("fp1", "bravo")]
        )
        agent._ctx.set_session_quota(1)

        agent._run_feed_cycle(time.time() + 3600)

        assert [c.args[0] for c in client.post_comment.call_args_list] == ["fp1"]
        assert agent._ctx.session_spoken == 1
        assert agent._ctx.session_quota_reached


class _Home:
    """The /home activity as the platform keeps it: a post marked read drops to 0 new."""

    def __init__(self, client, *post_ids: str):
        self.counts = dict.fromkeys(post_ids, 1)
        client.mark_notifications_read_by_post.side_effect = lambda pid: self.counts.update(
            {pid: 0}
        )

    def __call__(self) -> dict:
        return {
            "activity_on_your_posts": [
                {"post_id": pid, "new_notification_count": n} for pid, n in self.counts.items()
            ]
        }


class TestDeclinedDownstreamCarries:
    def test_a_refused_write_429_stays_for_the_next_session(self, tmp_path):
        """(iii) A 429: declined_downstream, the post left unread, the next session replies."""
        agent, client, scheduler = _agent(
            tmp_path, [_comment("c1", "alpha", "Alice")], p_by_marker={"alpha": 0.9}
        )
        client.post_comment.side_effect = [
            MoltbookClientError("Too many requests", status_code=429),
            {"comment": {"id": "r1"}},
        ]
        home = _Home(client, "p1")
        handler = agent._reply_handler

        handler.run_cycle_from_home(client, scheduler, time.time() + 3600, home())

        assert _reasons(tmp_path / "logs", "reply-order-", "comment_id") == {
            "c1": "declined_downstream"
        }
        assert not agent._memory.has_commented_on("reply:p1:c1")
        client.mark_notifications_read_by_post.assert_not_called()

        agent._ctx._rate_limited = False  # the next session starts unthrottled
        handler.run_cycle_from_home(client, scheduler, time.time() + 3600, home())

        reasons = [r["reason"] for r in _rows(tmp_path / "logs", "reply-order-")]
        assert reasons == ["declined_downstream", "replied"]
        client.mark_notifications_read_by_post.assert_called_once_with("p1")

    @pytest.mark.parametrize(
        ("error", "kind"),
        [
            (MoltbookClientError("Request failed: read timed out"), "transport"),
            (MoltbookClientError("internal error", status_code=500), "5xx"),
            (MoltbookClientError("bad request", status_code=400), "400"),
        ],
        ids=["transport", "5xx", "400"],
    )
    def test_any_other_failed_write_declines_and_is_marked_read(self, tmp_path, error, kind):
        """(ii) A write that may have landed, or that fails the same way every time, is not retried."""
        agent, client, scheduler = _agent(
            tmp_path, [_comment("c1", "alpha", "Alice")], p_by_marker={"alpha": 0.9}
        )
        client.post_comment.side_effect = error
        home = _Home(client, "p1")
        handler = agent._reply_handler

        handler.run_cycle_from_home(client, scheduler, time.time() + 3600, home())
        handler.run_cycle_from_home(client, scheduler, time.time() + 3600, home())

        assert client.post_comment.call_count == 1, kind
        assert _reasons(tmp_path / "logs", "reply-order-", "comment_id") == {
            "c1": "declined_downstream"
        }
        client.mark_notifications_read_by_post.assert_called_once_with("p1")

    def test_an_unverified_reply_is_not_carried_and_the_home_post_is_marked_read(self, tmp_path):
        """(i) The reply exists, only unverified: marked read, so the next /home cycle does not post until the post shows new activity."""
        agent, client, scheduler = _agent(
            tmp_path, [_comment("c1", "alpha", "Alice")], p_by_marker={"alpha": 0.9}
        )
        client.post_comment.return_value = {"id": "r1", "verification": {"challenge": "1+1"}}
        handler = agent._reply_handler
        handler._handle_verification = lambda verification, *, action=None, target_id=None: False
        home = _Home(client, "p1")

        handler.run_cycle_from_home(client, scheduler, time.time() + 3600, home())
        handler.run_cycle_from_home(client, scheduler, time.time() + 3600, home())

        assert client.post_comment.call_count == 1
        assert _reasons(tmp_path / "logs", "reply-order-", "comment_id") == {
            "c1": "declined_downstream"
        }
        client.mark_notifications_read_by_post.assert_called_once_with("p1")
        assert agent._ctx.session_spoken == 0

    def test_an_unverified_reply_stays_out_of_dedup_and_a_later_scan_replies(self, tmp_path):
        """RFC-0083 (b): unverified records nothing, so the next scan replies; published records."""
        agent, client, scheduler = _agent(
            tmp_path, [_comment("c1", "alpha", "Alice")], p_by_marker={"alpha": 0.9}
        )
        client.post_comment.side_effect = [
            {"id": "r1", "verification": {"challenge": "1+1"}},
            {"id": "r2"},
        ]
        handler = agent._reply_handler
        handler._handle_verification = lambda verification, *, action=None, target_id=None: False
        agent._ctx.own_post_ids = {"p1"}
        end = time.time() + 3600

        client.get_notifications.return_value = []
        handler.run_cycle(client, scheduler, end)

        assert "reply:p1:c1" not in agent._ctx.commented_posts
        assert not agent._memory.has_commented_on("reply:p1:c1")
        assert handler._reply_dedup("p1", "c1") == ("reply:p1:c1", False)
        assert agent._ctx.session_spoken == 0

        handler.run_cycle(client, scheduler, end)

        assert client.post_comment.call_count == 2
        reasons = [r["reason"] for r in _rows(tmp_path / "logs", "reply-order-")]
        assert reasons == ["declined_downstream", "replied"]
        assert "reply:p1:c1" in agent._ctx.commented_posts
        assert agent._memory.has_commented_on("reply:p1:c1")
        assert handler._reply_dedup("p1", "c1") == ("reply:p1:c1", True)
        assert agent._ctx.session_spoken == 1

    def test_a_rejected_parent_is_retired_and_the_post_marked_read(self, tmp_path):
        agent, client, scheduler = _agent(
            tmp_path, [_comment("c1", "alpha", "Alice")], p_by_marker={"alpha": 0.9}
        )
        client.post_comment.side_effect = MoltbookClientError(
            "Parent comment not found", status_code=404
        )

        agent._reply_handler.run_cycle_from_home(client, scheduler, time.time() + 3600, _home("p1"))

        assert _reasons(tmp_path / "logs", "reply-order-", "comment_id") == {
            "c1": "declined_downstream"
        }
        assert agent._memory.has_commented_on("reply:p1:c1")
        client.mark_notifications_read_by_post.assert_called_once_with("p1")

    def test_an_empty_generation_is_not_carried(self, tmp_path, generation):
        """Only a publish failure carries; a reply that was never written does not."""
        agent, client, scheduler = _agent(
            tmp_path, [_comment("c1", "alpha", "Alice")], p_by_marker={"alpha": 0.9}
        )
        generation.schedule = ["ok", "none", "none", "none"]

        agent._reply_handler.run_cycle_from_home(client, scheduler, time.time() + 3600, _home("p1"))

        client.post_comment.assert_not_called()
        assert _reasons(tmp_path / "logs", "reply-order-", "comment_id") == {
            "c1": "declined_downstream"
        }
        client.mark_notifications_read_by_post.assert_called_once_with("p1")


class TestOneReplyKey:
    def _notification(self, **extra) -> dict:
        return {
            "type": "comment",
            "id": "n1",
            "post_id": "p1",
            "relatedCommentId": "c1",
            "content": "A short comment about alpha and nothing else.",
            "agent_name": "Alice",
            **extra,
        }

    def test_a_comment_seen_on_both_routes_is_replied_to_once(self, tmp_path):
        """(v) The notification names c1 and the own-post scan finds c1: one reply, threaded."""
        agent, client, scheduler = _agent(
            tmp_path, [_comment("c1", "alpha", "Alice")], p_by_marker={"alpha": 0.9}
        )
        client.get_notifications.return_value = [self._notification()]
        agent._ctx.own_post_ids = {"p1"}
        handler = agent._reply_handler

        handler.run_cycle(client, scheduler, time.time() + 3600)
        handler.run_cycle(client, scheduler, time.time() + 3600)

        assert [c.kwargs.get("parent_id") for c in client.post_comment.call_args_list] == ["c1"]
        rows = _rows(tmp_path / "logs", "reply-order-")
        assert [(r["comment_id"], r["route"], r["reason"]) for r in rows] == [
            ("c1", "notification", "replied"),
            ("c1", "notification", "already_replied"),
        ]
        assert agent._memory.has_commented_on("reply:p1:c1")

    def test_the_tree_route_after_the_notification_route_does_not_reply_again(self, tmp_path):
        agent, client, scheduler = _agent(
            tmp_path, [_comment("c1", "alpha", "Alice")], p_by_marker={"alpha": 0.9}
        )
        client.get_notifications.return_value = [self._notification()]
        agent._ctx.own_post_ids = set()
        handler = agent._reply_handler

        handler.run_cycle(client, scheduler, time.time() + 3600)
        handler.run_cycle_from_home(client, scheduler, time.time() + 3600, _home("p1"))

        assert client.post_comment.call_count == 1
        reasons = [r["reason"] for r in _rows(tmp_path / "logs", "reply-order-")]
        assert reasons == ["replied", "already_replied"]

    def test_a_key_written_under_the_notification_id_still_counts(self, tmp_path):
        """A reply sent before the keys were one: the dedup asks the old key too."""
        agent, client, scheduler = _agent(
            tmp_path, [_comment("c1", "alpha", "Alice")], p_by_marker={"alpha": 0.9}
        )
        agent._memory.record_commented("reply:p1:n1")
        client.get_notifications.return_value = [self._notification()]
        agent._ctx.own_post_ids = set()

        agent._reply_handler.run_cycle(client, scheduler, time.time() + 3600)

        client.post_comment.assert_not_called()
        (row,) = _rows(tmp_path / "logs", "reply-order-")
        assert (row["comment_id"], row["reason"]) == ("c1", "already_replied")

    def test_a_bodyless_notification_scans_the_tree_though_its_comment_is_handled(self, tmp_path):
        """(iv) No body, and c1 (the one it names) already replied to: the tree is still read."""
        agent, client, scheduler = _agent(
            tmp_path,
            [_comment("c1", "alpha", "Alice"), _comment("c2", "bravo", "Bob")],
            p_by_marker={"alpha": 0.9, "bravo": 0.9},
        )
        agent._memory.record_commented("reply:p1:c1")
        client.get_notifications.return_value = [self._notification(content="")]
        agent._ctx.own_post_ids = set()

        agent._reply_handler.run_cycle(client, scheduler, time.time() + 3600)

        client.get_post_comments.assert_called_once_with("p1")
        assert [c.kwargs.get("parent_id") for c in client.post_comment.call_args_list] == ["c2"]
        assert _reasons(tmp_path / "logs", "reply-order-", "comment_id") == {
            "c1": "already_replied",
            "c2": "replied",
        }

    def test_a_notification_that_names_no_comment_keeps_its_own_key(self, tmp_path):
        agent, client, scheduler = _agent(tmp_path, p_by_marker={"alpha": 0.9})
        notif = self._notification()
        del notif["relatedCommentId"]
        client.get_notifications.return_value = [notif]
        agent._ctx.own_post_ids = set()

        agent._reply_handler.run_cycle(client, scheduler, time.time() + 3600)

        assert [c.kwargs.get("parent_id") for c in client.post_comment.call_args_list] == [None]
        assert agent._memory.has_commented_on("reply:p1:n1")

    def test_an_invalid_comment_id_is_not_used(self, tmp_path):
        agent, client, scheduler = _agent(tmp_path, p_by_marker={"alpha": 0.9})
        client.get_notifications.return_value = [self._notification(relatedCommentId="../x y")]
        agent._ctx.own_post_ids = set()

        agent._reply_handler.run_cycle(client, scheduler, time.time() + 3600)

        assert [c.kwargs.get("parent_id") for c in client.post_comment.call_args_list] == [None]
        assert agent._memory.has_commented_on("reply:p1:n1")


class TestReplyEpisodeCarriesPTop:
    def test_the_reply_episode_has_the_p_top_it_was_chosen_on(self, tmp_path):
        """(vi) The activity episode of a reply carries relevance_p_top, rounded to 4."""
        agent, client, scheduler = _agent(
            tmp_path, [_comment("c1", "alpha", "Alice")], p_by_marker={"alpha": 0.87654}
        )

        agent._reply_handler.run_cycle_from_home(client, scheduler, time.time() + 3600, _home("p1"))

        (reply,) = [
            e["data"]
            for e in agent._memory.episodes.read_range(days=1, record_type="activity")
            if e["data"].get("action") == "reply"
        ]
        assert reply["relevance_p_top"] == pytest.approx(0.8765)

    def test_the_comment_report_shows_a_replys_p_top(self, tmp_path):
        log = tmp_path / "2026-11-28.jsonl"
        log.write_text(
            "\n".join(
                json.dumps(row)
                for row in (
                    {
                        "ts": "2026-11-28T03:04:05+00:00",
                        "type": "activity",
                        "data": {
                            "action": "reply",
                            "post_id": "p1234567890",
                            "content": "our reply",
                            "target_agent": "Alice",
                            "their_comment": "their comment",
                            "relevance_p_top": 0.8765,
                        },
                    },
                    {
                        "ts": "2026-11-28T03:05:05+00:00",
                        "type": "activity",
                        "data": {
                            "action": "reply",
                            "post_id": "p2234567890",
                            "content": "an older reply",
                            "target_agent": "Bob",
                            "their_comment": "their comment",
                        },
                    },
                )
            )
            + "\n"
        )

        _meta, comments, replies, posts = _parse_log(log)
        report = _build_report("2026-11-28", comments, replies, posts)

        assert (
            "### 1. [2026-11-28 03:04:05] REPLY · with Alice · post p1234567… · "
            "relevance P(top) 0.88 (uncalibrated)"
        ) in report
        assert (
            "### 2. [2026-11-28 03:05:05] REPLY · with Bob · post p2234567… · relevance —"
        ) in report
