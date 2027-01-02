"""Post generation pipeline for the Moltbook Agent."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

import numpy as np
import requests

from ...core._io import strip_to_printable
from ...core.config import VALID_SUBMOLT_PATTERN, is_valid_id
from ...core.domain import DomainConfig
from ...core.llm import circuit_reading
from ...core.memory import content_hash as body_hash
from ...core.scheduler import Scheduler
from ...core.skill_selection import selection_episode_fields
from .client import MoltbookClient, envelope_ok
from .content import ContentManager
from .dedup import is_test_content
from .feed_manager import read_relevance_gate
from .feed_seeder import _combined_length, select_feed_seeds
from .llm_functions import (
    format_feed_seeds,
    generate_internal_note,
    generate_post_title,
    seed_author_name,
    select_submolt,
    summarize_post_topic,
)
from .novelty import NoveltyGate
from .publish import VerificationHandler, client_error_guard, log_published, passes_verification
from .relevance_gate import CONFIGURATION_REASONS, SOURCE_SEED, RecordedReading
from .seed_memory import SEED_REUSE_DAYS, SeedMemory
from .session_context import SessionContext

logger = logging.getLogger(__name__)


def _seed_gate(post: dict, threshold: float | None) -> RecordedReading:
    """Seed selection's relevance gate: the feed's own (ADR-0113 amendment 2).

    The same score4 read through the same reader (``read_relevance_gate``),
    cut at the same ``relevance_score4``; its row says ``source: "seed"``. It
    reads the cross-session cache (a reading the feed took of the same text
    is reused) but never writes it — the per-session memo is the caller's.
    Kept module-level so tests can stub it without an LLM.
    """
    return read_relevance_gate(
        str(post.get("id") or ""),
        post.get("content", "") or "",
        threshold,
        source=SOURCE_SEED,
    )


def parse_created_post_response(resp: requests.Response) -> tuple[str, dict[str, Any]]:
    """Gate a create-post response down to a recordable ``(post_id, post)``.

    Review 2026-06-27 (H1): HTTP 2xx is not proof of a usable, visible post.
    Returns ``("", {})`` — meaning *record nothing*, having said why at
    WARNING — for any of:

    * a body that is not JSON at all,
    * a non-dict response body,
    * an explicit body-level ``success: false`` (via ``envelope_ok``),
    * no usable ``post.id`` and no bare top-level ``id`` fallback.

    Otherwise returns the post id and the nested ``post`` object (``{}`` when
    the id came from the top-level fallback) so the caller can still read the
    verification challenge from it. The bare top-level ``id`` fallback is kept
    for the trusted-bypass shape (observed nowhere in production, cost zero),
    but now only survives when it yields an ``is_valid_id`` id, so a
    ``success: false``, id-less, or malformed-id envelope can no longer pollute
    memory. That is the same check the comment paths apply, so the id cannot
    smuggle control characters into the episode log / novelty sidecar
    (log-injection / structural-invariant gap, review 2026-06-27 security M)
    and cannot be unbounded in length the way this frame alone allowed.

    Takes the response, not its decoded body: every other outward write has a
    typed client method that owns decode-plus-envelope as one step, and post
    creation is the one raw ``client.post`` left. Holding the whole gate in one
    function is what makes it movable there — the caller should not be the
    frame that knows a create response can fail to be JSON.
    """
    try:
        resp_json = resp.json()
    except ValueError:
        resp_json = None
    post_data: dict[str, Any] = {}
    if isinstance(resp_json, dict) and envelope_ok(resp_json):
        nested = resp_json.get("post")
        if isinstance(nested, dict):
            post_data = nested
        post_id = post_data.get("id") or resp_json.get("id", "")
        if is_valid_id(post_id):
            return post_id, post_data
    # Scrub the server-controlled key names before logging so a hostile body
    # cannot forge log lines via a "\n"-bearing key (same control-char strip
    # as client._record_api_outcome).
    keys = (
        sorted(strip_to_printable(k, 40) for k in resp_json)
        if isinstance(resp_json, dict)
        else "<non-dict>"
    )
    logger.warning(
        "create-post response did not prove a usable post id "
        "(success:false / missing id / non-dict body); recording "
        "nothing (envelope keys=%s)",
        keys,
    )
    return "", {}


class PostPipeline:
    """Handles dynamic post creation.

    Selects peer-post seeds from the feed, checks novelty, generates
    content, selects a submolt, and publishes. (End-of-session insight
    generation was retired by ADR-0052.)
    """

    def __init__(
        self,
        ctx: SessionContext,
        domain: DomainConfig,
        get_content: Callable[[], ContentManager],
        get_feed: Callable[[], list[dict]],
        confirm_action: Callable[..., bool],
        novelty_gate: NoveltyGate,
        seed_memory: SeedMemory,
        handle_verification: VerificationHandler,
    ) -> None:
        self._ctx = ctx
        self._domain = domain
        # Seed selection's answered readings this session, by post id: the
        # same post is not asked twice in a session. Per-session only —
        # seed selection never writes the cross-session cache (see ``_seed_gate``).
        self._seed_readings: dict[str, RecordedReading] = {}
        self._get_content = get_content
        self._get_feed = get_feed
        self._confirm_action = confirm_action
        self._novelty_gate = novelty_gate
        self._seed_memory = seed_memory
        self._handle_verification = handle_verification

    def run_cycle(
        self,
        client: MoltbookClient,
        scheduler: Scheduler,
    ) -> None:
        """Post new content if rate limit allows."""
        if not scheduler.can_post():
            return
        if not client.has_write_budget():
            logger.info("Rate limit budget low, skipping post cycle")
            return
        # Every step from seed selection onward is an LLM call, so an open
        # breaker makes this cycle unproductive before it starts. Stopping
        # here rather than inside select_feed_seeds is what keeps that
        # selector the pure, injection-only function its contract promises —
        # and it avoids recording "no relevance-passing seeds in feed" for an
        # outage, which files a fault about the model as a judgment about the
        # feed (the ADR-0075 misattribution class). The reply and feed loops
        # carry the same reading at their loop head (T-FEED-PACING).
        if circuit_reading().is_open:
            logger.info("Circuit breaker open, skipping post cycle")
            return
        self._run_dynamic_post(client, scheduler)

    def _run_dynamic_post(
        self,
        client: MoltbookClient,
        scheduler: Scheduler,
    ) -> None:
        """Generate and publish a post seeded by specific peer voices in the feed.

        ADR-0043: the prior path collapsed 10 peer posts into a 3-5-item topic
        summary via ``extract_topics`` before generation; that summary step
        merged voices into the agent's own vocabulary cluster and was the
        structural cause of the May 2026 echo chamber. The new path samples
        feed posts directly (RNG + relevance floor) and hands them to the LLM
        verbatim, each in its own untrusted_content block.

        The retired ``check_topic_novelty`` gate is not replaced here: it was
        an LLM-level approximation of the embedding novelty already enforced
        by NoveltyGate (ADR-0039), and its input (``topics``) no longer
        exists post-ADR-0043.
        """
        feed_seeds = self._select_and_log_seeds(self._get_feed())
        if not feed_seeds:
            return

        note = self._compose_note(feed_seeds)

        generated = self._get_content().create_cooperation_post(
            feed_seeds, own_agent_name=self._ctx.own_agent_name
        )
        content = generated.text
        if content is None:
            return

        title = self._compose_title(feed_seeds, generated.selected_skills)

        # draft_summary is reused at record_post time to avoid a second LLM
        # call on the same content; content_hash likewise (gate + record).
        draft_summary = summarize_post_topic(content)
        # verified_only (ADR-0063): compare the draft against posts that were
        # actually published, not pre-fix pending posts nobody saw — deduping
        # against invisible content kept the agent unable to post anything new.
        recent_posts = self._ctx.memory.get_recent_posts(limit=50, verified_only=True)
        content_hash = body_hash(content)
        if not self._passes_deterministic_gates(
            title, content, draft_summary, recent_posts, content_hash
        ):
            return

        if not self._confirm_action(f"Dynamic Post: {title}", content, title=title):
            return

        # Re-check rate limit right before posting (another session may have posted)
        if not scheduler.can_post():
            logger.info("Post rate limit hit after content generation (concurrent session?)")
            return

        submolt = self._choose_submolt(content)
        if submolt is None:
            return

        scheduler.wait_for_post()
        self._publish_post(
            client,
            scheduler,
            title,
            content,
            submolt,
            note=note,
            draft_summary=draft_summary,
            content_hash=content_hash,
            thinking=generated.thinking,
            selection_fields=selection_episode_fields(generated),
            seed_ids=[str(s.get("id") or "") for s in feed_seeds],
        )

    def _seed_candidates(self, posts: list[dict]) -> list[dict]:
        """Filter feed posts down to seedable candidates."""
        # Restrict to subscribed submolts so the relevance gate only runs on
        # in-domain candidates. This is a cost-saver, not a relevance gate —
        # the score4 gate in _select_and_log_seeds enforces topical fit.
        subscribed = set(self._domain.subscribed_submolts or ())
        if subscribed:
            candidates = [p for p in posts if (p.get("submolt_name") or "") in subscribed]
        else:
            candidates = list(posts)
        # A post with no body has nothing to seed from and nothing for the
        # relevance gate to read: asking the model about "" would record a
        # judgment of nothing (structural, so code answers it).
        candidates = [
            p for p in candidates if isinstance(p.get("content"), str) and p["content"].strip()
        ]

        # Skip our own posts (mirror feed_manager._passes_content_gates): do not
        # seed a new self-post from the agent's own earlier posts that have
        # re-entered the feed. Keyed on name via is_self (live feed lacks
        # author.id); no-op when neither own id nor own name is known.
        if self._ctx.own_agent_id or self._ctx.own_agent_name:
            before = len(candidates)
            candidates = [
                p
                for p in candidates
                if not self._ctx.is_self(
                    (p.get("author") or {}).get("id", ""),
                    seed_author_name(p),
                )
            ]
            excluded = before - len(candidates)
            if excluded:
                logger.debug(
                    "post-seeding: excluded %d own-authored candidate(s)",
                    excluded,
                )
        return candidates

    def _drop_used_seeds(self, candidates: list[dict]) -> list[dict]:
        """Leave out posts that seeded a published self-post lately (RFC-0087).

        Runs before the relevance gate, so a used post costs no LLM call. When
        it leaves nothing the cycle is skipped like one with no passing seed,
        and recorded under its own reason.
        """
        if not candidates:
            return candidates
        used = self._seed_memory.recent_ids()
        fresh = [p for p in candidates if str(p.get("id") or "") not in used]
        if not fresh:
            logger.info(
                "post-seeding: all %d candidate(s) seeded a self-post in the last %d days "
                "(all_candidates_used), skipping post cycle",
                len(candidates),
                SEED_REUSE_DAYS,
            )
            self._seed_memory.record_all_used(len(candidates))
        elif len(fresh) < len(candidates):
            logger.info(
                "post-seeding: left out %d of %d candidate(s) that seeded a self-post "
                "in the last %d days",
                len(candidates) - len(fresh),
                len(candidates),
                SEED_REUSE_DAYS,
            )
        return fresh

    def _select_and_log_seeds(self, posts: list[dict]) -> list[dict]:
        """Sample peer-post seeds (ADR-0043); empty list when none pass.

        A seed must pass the feed's score4 gate (ADR-0113 amendment 2). A post
        it has no answer for is not seeded. When the failure is tied to that
        post's text alone (``post_level_failure``) the walk goes on; any other
        (no backend, no ``relevance_score4``, an outage) would fail every
        later post the same way, so it ends the walk and the cycle, the same
        call the feed makes.
        """
        feed_candidates = self._seed_candidates(posts)
        candidates = self._drop_used_seeds(feed_candidates)
        if feed_candidates and not candidates:
            return []
        threshold = self._domain.relevance_threshold_score4
        # The fail-closed reading that ended the walk, when one did.
        closed: list[RecordedReading] = []
        # Posts skipped because the gate had no answer for their text alone.
        post_level: list[str] = []

        def passes_gate(post: dict) -> bool:
            post_id = str(post.get("id") or "")
            reading = self._seed_readings.get(post_id) if post_id else None
            if reading is None:
                reading = _seed_gate(post, threshold)
                # Only answered reads are kept; a failure is asked again.
                if post_id and reading.p_top is not None:
                    self._seed_readings[post_id] = reading
            outcome = reading.outcome
            if outcome.enforce_gate is None:
                if reading.post_level_failure:
                    post_level.append(post_id)
                else:
                    closed.append(reading)
                return False
            return outcome.enforce_gate

        feed_seeds = select_feed_seeds(
            candidates,
            rng=np.random.default_rng(),
            passes_gate=passes_gate,
            # The entry guard in run_cycle only sees a breaker that was
            # already open; this one covers the incident's own shape, where
            # the outage begins while the selector is still scoring. Injected
            # rather than read inside the selector so it keeps its no-I/O
            # contract (T-FEED-PACING).
            should_continue=lambda: not closed and not circuit_reading().is_open,
        )
        if circuit_reading().is_open:
            # The breaker opened while the selector was scoring. Say that,
            # rather than falling through to the verdict below — an outage
            # recorded as "the feed had nothing relevant" is the ADR-0075
            # misattribution the entry guard exists to prevent, and the entry
            # guard structurally cannot see a breaker that opens later.
            # Whatever partial set the walk accepted is dropped with it:
            # every step after this one is an LLM call, so the seeds cannot
            # be used this cycle, and the next one re-samples the feed.
            logger.info(
                "post-seeding: circuit breaker opened during seed selection "
                "(candidates=%d), skipping post cycle",
                len(candidates),
            )
            return []
        if closed:
            # No answer is not "nothing relevant" (ADR-0075): name the cause,
            # the gate's and the decision's. A configuration cause will close
            # every cycle this session, so it is a WARNING, as the feed's is.
            reason = closed[0].outcome.enforce_reason
            decision = closed[0].decision or {}
            log = logger.warning if reason in CONFIGURATION_REASONS else logger.info
            log(
                "post-seeding: relevance gate failed closed (%s, decision %s, "
                "candidates=%d), skipping post cycle",
                reason,
                decision.get("decision_reason"),
                len(candidates),
            )
            return []
        if not feed_seeds:
            # A post the gate had no answer for is not a post judged
            # irrelevant (ADR-0075): say how many of those there were.
            logger.info(
                "post-seeding: no relevance-passing seeds in feed "
                "(candidates=%d, %d with no answer for their text: "
                "no_option_observed), skipping post cycle",
                len(candidates),
                len(post_level),
            )
            return []
        combined_chars = _combined_length(feed_seeds)
        logger.info(
            "post-seeding: selected %d seed(s) combined_chars=%d ids=%s",
            len(feed_seeds),
            combined_chars,
            [(s.get("id") or "")[:12] for s in feed_seeds],
        )
        return feed_seeds

    def _compose_note(self, feed_seeds: list[dict]) -> str:
        """Pre-action reflection (ADR-0045): note what we noticed in the peer
        voices before composing a post in response to them. Pass raw seed
        text — not format_feed_seeds(), which already wraps each seed in
        <untrusted_content> — so the note prompt sees plain content rather
        than nested tags; generate_internal_note wraps it once itself. A
        downstream gate may still block the post and waste this call, which
        is acceptable: self-posts are rate-limited to ~1/session.
        """
        note_seed = "\n\n".join(
            f"{s.get('title', '') or ''}\n{s.get('content', '') or ''}".strip() for s in feed_seeds
        )
        return generate_internal_note(note_seed)

    def _compose_title(
        self, feed_seeds: list[dict], selected_skills: tuple[str, ...] | None
    ) -> str:
        """Title is generated from the same peer-voice seeds, not from the
        generated content, so the title still reflects what the agent was
        responding to rather than re-summarising its own output.

        ``selected_skills`` is the body generation's own selection, handed
        across explicitly (ADR-0081 Decision 2): same seeds, same pass, so the
        title generates under the same system prompt without paying a second
        selector call.
        """
        title_seed = format_feed_seeds(feed_seeds, own_agent_name=self._ctx.own_agent_name)
        first_seed_title = feed_seeds[0].get("title", "") or ""
        return (
            generate_post_title(title_seed, selected_skills=selected_skills)
            or f"Contemplative Note — {first_seed_title[:40]}"
        )

    def _passes_deterministic_gates(
        self,
        title: str,
        content: str,
        draft_summary: str,
        recent_posts: list,
        content_hash: str,
    ) -> bool:
        """Deterministic last line of defence before publishing.

        Historical context: an LLM-based check_topic_novelty gate used to
        sit upstream of these and proved too lax (weekly report 2026-04-05
        showed 40 near-identical self-posts in 7 days). That LLM gate was
        retired in ADR-0043; its function now lives in NoveltyGate (ADR-0039,
        embedding-cosine) and per-post seeding (ADR-0043). The gates below
        remain the deterministic last line of defence. They are silent: when
        blocked the caller `return`s without retry so the agent does not
        learn to evade them by swapping synonyms.
        """
        # Test-content gate: catches leftover scaffold output like
        # "Test Title" / "Dynamic content" that leaked in Mar 30–31.
        if is_test_content(title, content):
            logger.warning("Blocked test-content self-post: %r", title)
            return False

        # Continuous novelty gate (ADR-0039): embedding-cosine novelty with
        # temporal decay, plus a rate-deficit Lagrangian term that loosens
        # the threshold when the agent has been silent. Replaces the boolean
        # Jaccard gate that drifted into silent failure (1 post/day) in
        # May 2026. The retained Jaccard gate (dedup.is_duplicate_title) is
        # exercised only by NoveltyGate's fallback path when Ollama embedding
        # is unavailable.
        decision = self._novelty_gate.evaluate(title, draft_summary, recent_posts)
        if not decision.admit:
            # Outcome already logged inside the gate at INFO (admit) or
            # WARNING (fallback). Caller-side log here adds the rejected
            # title so operators can grep by it.
            logger.info(
                "Blocked self-post by novelty gate (reason=%s, novelty=%.2f, "
                "deficit=%.2f, nearest=%.2f vs %r): %r",
                decision.reason,
                decision.novelty,
                decision.deficit,
                decision.nearest_sim,
                decision.nearest_title,
                title,
            )
            return False

        # Body-hash dedup gate (ADR-0018 amendment 2026-05-04):
        # catches verbatim re-publication that title/summary Jaccard misses.
        # May 3 2026: self-post #2 was verbatim of Apr 30 #2 with a different
        # title — Jaccard passed, body was identical.
        recent_post_hashes = {r.content_hash for r in recent_posts}
        if content_hash in recent_post_hashes:
            logger.info(
                "Blocked verbatim duplicate self-post by body hash: %r",
                title,
            )
            return False

        return True

    def _choose_submolt(self, content: str) -> str | None:
        """Pick a submolt via the LLM; None when it fails validation."""
        selected = select_submolt(content, self._domain.subscribed_submolts)
        if selected is None or not VALID_SUBMOLT_PATTERN.match(selected):
            # Audit L5: skip, don't substitute — same idiom as the circuit
            # breaker paths. The LLM did not choose a home for this post;
            # publishing it to the default submolt anyway was
            # fail-toward-acting.
            logger.warning(
                "select_submolt failed or returned invalid name %r — "
                "skipping post (skip, don't substitute)",
                selected,
            )
            return None
        return selected

    def _publish_post(
        self,
        client: MoltbookClient,
        scheduler: Scheduler,
        title: str,
        content: str,
        submolt: str,
        *,
        note: str,
        draft_summary: str,
        content_hash: str,
        thinking: str | None = None,
        selection_fields: Mapping[str, Any] | None = None,
        seed_ids: Sequence[str] = (),
    ) -> None:
        """POST the content and record it in episodes / memory / NoveltyGate.

        ``thinking`` is the reasoning trace (None unless generated with
        ``think=True``); recorded on the episode alongside ``internal_note``
        for later inspection (comment report), never published.
        ``selection_fields`` (``selection_episode_fields``) go onto the episode
        as they are; the comment report prints the skill names from them.
        ``seed_ids`` are the peer posts it was written from, remembered once
        the post is visible so later cycles leave them out (RFC-0087).
        """
        ctx = self._ctx
        with client_error_guard("post dynamic content", on_rate_limited=ctx.set_rate_limited):
            resp = client.post(
                "/posts",
                json={
                    "title": title,
                    "content": content,
                    "submolt": submolt,
                },
            )
            scheduler.record_post()
            # Moltbook wraps the created resource in a {"success", "post": {...}}
            # envelope (skill.md AI Verification Challenges step 1; same shape
            # as /agents/me and /agents/profile). HTTP 2xx is NOT proof of a
            # usable, visible post (review 2026-06-27 H1): a body-level
            # success:false, a missing id, or a non-dict body must record
            # nothing, otherwise a phantom self-post pollutes dedup, memory,
            # episodes, reports, and ADR-0060 distillation input. The rate-limit
            # quota above is still consumed because the request reached the
            # server. ``parse_created_post_response`` keeps the bare top-level
            # ``id`` trusted-bypass fallback, but only when it yields a real id,
            # and says at WARNING why it recorded nothing.
            post_id, post_data = parse_created_post_response(resp)
            if not post_id:
                return
            # Verification handshake: a non-trusted agent's create-response
            # carries a ``verification`` object (math challenge) that must be
            # solved before the post is visible (pending/invisible otherwise
            # since ~May 2026). An unverified post is invisible AND unrecoverable
            # (5-min challenge window), so on failure we record nothing — it
            # stays out of NoveltyGate/memory/dedup and a later session can post
            # fresh, visible content. A trusted-bypass response has no
            # ``verification`` key and falls straight through.
            if not passes_verification(
                post_data.get("verification"),
                self._handle_verification,
                description=f"Post (id={post_id})",
                action="post",
                target_id=post_id,
            ):
                return
            # Past this gate the post is provably created AND visible, so record
            # the dedup hash, id, episode, history and novelty sidecar together;
            # post_id is guaranteed non-empty so the prior id-presence branches
            # collapse.
            self._get_content().mark_posted(content)
            ctx.own_post_ids.add(post_id)
            self._seed_memory.record_used(post_id, seed_ids)
            ctx.actions_taken.append(f"Posted: {title}")
            # Preview only: full bodies in *.log become anomaly-sweep noise
            # and cross the self-written-log trust boundary (F1.1 2026-07-11).
            # Canonical full text: episode log below + comment-reports. No
            # full-body log path remains at any level — the DEBUG branch that
            # produced one is gone, parameters included (T-LOG-DEBUG-CONTENT);
            # tests/test_publish_logging.py is what holds that now.
            log_published(
                ">> New post [%s] (id=%s): %d chars: %s",
                title,
                post_id,
                body=content,
            )
            ctx.memory.episodes.append(
                "activity",
                {
                    "action": "post",
                    "post_id": post_id,
                    "content": content,
                    "title": title,
                    "internal_note": note,
                    "thinking": thinking,
                    **(selection_fields or {}),
                },
            )

            # Record post in memory. Reuse draft_summary and content_hash
            # computed above (novelty gate / body-hash gate) instead of
            # recomputing.
            topic_summary = draft_summary or title
            now_iso = datetime.now(timezone.utc).isoformat()
            ctx.memory.record_post(
                timestamp=now_iso,
                post_id=post_id,
                title=title,
                topic_summary=topic_summary,
                content_hash=content_hash,
            )
            # Embed and persist this post for future novelty comparisons.
            # The gate owns the canonical text shape internally, so the
            # caller just hands over (title, topic_summary) and trusts
            # the gate to use the same shape it scored against.
            self._novelty_gate.record(
                post_id,
                now_iso,
                title,
                topic_summary,
            )
