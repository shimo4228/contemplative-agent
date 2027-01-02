"""Main orchestrator for the Contemplative Moltbook Agent."""

import enum
import logging
import re
import signal
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

from ...core._io import log_safe_identifier
from ...core.config import (
    FORBIDDEN_WORD_RE,
    first_forbidden_substring,
)
from ...core.domain import DomainConfig, get_domain_config
from ...core.episode_embeddings import EpisodeEmbeddingStore
from ...core.llm import configure as configure_llm
from ...core.memory import MemoryStore
from ...core.scheduler import Scheduler
from .auth import check_claim_status, load_credentials, register_agent
from .client import MoltbookClient, MoltbookClientError
from .config import (
    ADAPTIVE_BACKOFF,
    AGENTS_PATH,
    COMMENTED_CACHE_PATH,
    CREDENTIALS_PATH,
    EPISODE_EMBEDDINGS_PATH,
    EPISODES_DIR,
    IDENTITY_PATH,
    KNOWLEDGE_PATH,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    RATE_LIMITS,
    RATE_STATE_PATH,
    SEED_MEMORY_PATH,
)
from .content import ContentManager
from .feed_manager import FeedManager
from .novelty import NoveltyGate
from .post_pipeline import PostPipeline
from .reply_handler import ReplyHandler
from .seed_memory import SeedMemory
from .session_context import SessionContext
from .session_quota import SessionQuota, plan_session_quota
from .submolt_scope import SubmoltScopeScan, scan_submolt_scope
from .verification import (
    VerificationAction,
    VerificationSolveResult,
    VerificationTracker,
    _sanitize_audit_error,
    record_verification_audit,
    solve_challenge,
    solve_challenge_result,
    submit_verification,
    trailing_failure_streak,
    unsolved_result,
)

logger = logging.getLogger(__name__)

# ANSI escape sequence pattern for terminal output sanitization
_ANSI_ESCAPE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")

# The only /home dashboard fields the adapter may retain. The platform can
# deliver third-party "standing instruction" briefings in other fields
# (check_in, since 2026-08) — an unapproved instruction channel that must be
# dropped at the fetch boundary (T-HOME-STANDING-INSTRUCTIONS).
_HOME_ALLOWED_KEYS = ("your_account", "activity_on_your_posts")


# Session setup reads /home first. A transport failure there is retried this
# many times, this many seconds apart, before the session ends (P0-05.2 b).
# The delay also absorbs the nightly Ollama/network restarts that land just
# before a scheduled start.
SETUP_RETRY_ATTEMPTS = 5
SETUP_RETRY_DELAY_S = 20.0


class MissingCredentialsError(RuntimeError):
    """No Moltbook API key anywhere; an operator mistake the CLI reports in one line."""


class SessionSetupError(RuntimeError):
    """Session setup could not reach Moltbook; the CLI ends it with rc=1."""


class AutonomyLevel(str, enum.Enum):
    APPROVE = "approve"
    GUARDED = "guarded"
    AUTO = "auto"


class Agent:
    """Contemplative Moltbook Agent orchestrator.

    Manages the autonomous loop: read feed -> judge relevance ->
    comment/post -> respect rate limits -> report.

    Delegates reply handling to ReplyHandler and post generation
    to PostPipeline to keep this file focused on orchestration.
    """

    def __init__(
        self,
        autonomy: AutonomyLevel = AutonomyLevel.APPROVE,
        memory: MemoryStore | None = None,
        domain_config: DomainConfig | None = None,
        *,
        client: MoltbookClient | None = None,
        scheduler: Scheduler | None = None,
        content: ContentManager | None = None,
        verification: VerificationTracker | None = None,
        novelty_gate: NoveltyGate | None = None,
    ) -> None:
        """Compose the agent from its collaborators.

        The keyword-only parameters are injection seams for tests: each
        defaults to the production collaborator when omitted. Injecting
        ``client`` bypasses credential loading in ``_ensure_client``, so a
        caller that injects ``client`` is responsible for injecting
        ``scheduler`` too when the exercised paths need one.
        """
        self._autonomy = autonomy
        self._domain = domain_config or get_domain_config()
        self._content = content if content is not None else ContentManager()
        self._verification = (
            verification
            if verification is not None
            else VerificationTracker(initial_streak=trailing_failure_streak())
        )
        self._client: MoltbookClient | None = client
        self._scheduler: Scheduler | None = scheduler
        self._memory = memory or MemoryStore(
            log_dir=EPISODES_DIR,
            knowledge_path=KNOWLEDGE_PATH,
            commented_cache_path=COMMENTED_CACHE_PATH,
            agents_path=AGENTS_PATH,
        )
        configure_llm(
            identity_path=IDENTITY_PATH,
            ollama_base_url=OLLAMA_BASE_URL,
            ollama_model=OLLAMA_MODEL,
        )
        self._memory.load()
        self._shutdown_requested: bool = False
        self._home_data: dict = {}
        self._cycle_wait: float = ADAPTIVE_BACKOFF.base_cycle_wait

        # Shared session state for collaborators
        self._ctx = SessionContext(memory=self._memory)
        # This session's share of the day's engagement target (RFC-0075 S60);
        # None until planned, and when the plan could not be made.
        self._session_quota: SessionQuota | None = None
        self._session_quota_error: str | None = None

        # Collaborators — receive explicit context instead of Agent reference
        self._feed_manager = FeedManager(
            ctx=self._ctx,
            domain=self._domain,
            get_content=lambda: self._content,
            confirm_action=self._confirm_action,
            confirm_side_effect=self._confirm_side_effect,
            handle_verification=self._handle_verification,
        )
        self._reply_handler = ReplyHandler(
            ctx=self._ctx,
            domain=self._domain,
            confirm_action=self._confirm_action,
            confirm_side_effect=self._confirm_side_effect,
            handle_verification=self._handle_verification,
        )
        self._novelty_gate = (
            novelty_gate
            if novelty_gate is not None
            else NoveltyGate(
                embed_store=EpisodeEmbeddingStore(EPISODE_EMBEDDINGS_PATH),
                memory=self._memory,
            )
        )
        self._post_pipeline = PostPipeline(
            ctx=self._ctx,
            domain=self._domain,
            get_content=lambda: self._content,
            get_feed=self._get_feed,
            confirm_action=self._confirm_action,
            novelty_gate=self._novelty_gate,
            seed_memory=SeedMemory(SEED_MEMORY_PATH),
            handle_verification=self._handle_verification,
        )

    # ------------------------------------------------------------------
    # Client / scheduler lifecycle
    # ------------------------------------------------------------------

    def _setup_session(self, client: MoltbookClient, duration_minutes: int) -> None:
        """/home, subscriptions, auto-follow. Only an unreachable Moltbook ends the session."""
        try:
            self._fetch_home_or_abort(client)
            self._ensure_subscriptions(client)
            self._auto_follow(client)
        except SessionSetupError as exc:
            logger.error("%s; ending the session", exc)
            self._log_session_end(duration_minutes, "aborted", aborted="setup_transport_error")
            raise
        except Exception:
            logger.exception("Error during session setup")

    def _fetch_home_or_abort(self, client: MoltbookClient) -> None:
        """Session setup's /home read: retry a transport failure, then give up.

        A Moltbook that cannot be reached at all used to be logged as "Error
        during session setup" and the session ran every cycle blind until its
        end, exiting 0. Retrying covers the common case (the network coming
        back after a wake); when it does not, ending the session with one
        reason is the honest outcome (P0-05.2 b). HTTP-level failures are not
        retried here: the server answered, and the cycles handle that.
        """
        last: MoltbookClientError | None = None
        for attempt in range(1, SETUP_RETRY_ATTEMPTS + 1):
            try:
                self._fetch_home_data(client, strict=True)
                return
            except MoltbookClientError as exc:
                last = exc
                logger.warning(
                    "Moltbook unreachable during session setup (attempt %d/%d): %s",
                    attempt,
                    SETUP_RETRY_ATTEMPTS,
                    exc,
                )
                if attempt < SETUP_RETRY_ATTEMPTS and not self._shutdown_requested:
                    time.sleep(SETUP_RETRY_DELAY_S)
        raise SessionSetupError(
            f"Moltbook unreachable: {SETUP_RETRY_ATTEMPTS} attempts to read /home failed ({last})"
        ) from last

    def _fetch_home_data(self, client: MoltbookClient, *, strict: bool = False) -> None:
        """Fetch /home dashboard and extract own agent ID.

        One /home call supplies both the activity data and the own-account
        identity; /agents/me is consulted only when /home leaves the id or
        the name unset (_fetch_own_agent_id_fallback).

        The payload is projected onto _HOME_ALLOWED_KEYS before it is
        stored: everything else in the dashboard (the `check_in` role
        briefings a submolt moderator can attach, announcements,
        what_to_do_next) is third-party instruction text with no approval
        gate on our side, and must not stay live in agent state
        (T-HOME-STANDING-INSTRUCTIONS; gated by
        tests/test_home_field_allowlist.py).
        """
        home = client.get_home(raise_on_transport=strict)
        self._home_data = {k: home[k] for k in _HOME_ALLOWED_KEYS if k in home}
        if home and not self._home_data:
            # A non-empty dashboard with no allowlisted key means the platform
            # renamed the fields we consume — the /home reply path silently
            # degrades to the fallback cycle unless someone can see this.
            # Count only: the dropped key names are platform-controlled text
            # and *.log is swept into LLM-facing reports.
            logger.warning(
                "/home payload had no allowlisted keys (%d keys dropped); "
                "home-based reply cycle disabled this session",
                len(home),
            )

        # Extract agent ID and name from your_account. The name is the
        # operative self-identification key on live data (feed posts and
        # notifications carry author.name but not author.id — ADR-0055).
        account = home.get("your_account", {})
        agent_id = account.get("id", "")
        self._store_own_agent_name(account.get("name", ""))
        if agent_id:
            self._ctx.own_agent_id = agent_id
            logger.info(
                "Own agent ID: %s (name: %s)",
                agent_id[:12],
                self._ctx.own_agent_name,
            )
        if not self._ctx.own_agent_id or not self._ctx.own_agent_name:
            # Fallback to /agents/me when /home left either identity field
            # unset — the name is required for the self-gates on live data
            # (cross-model review 2026-07-18: id-only /home responses would
            # otherwise leave the name-keyed gates dead).
            self._fetch_own_agent_id_fallback(client)
        self._log_self_identification_state()

    def _store_own_agent_name(self, name: str) -> None:
        """Store the own account name; reject sentinel values.

        "unknown" is the extract_agent_fields default for absent counterparty
        names — accepting it as our OWN name would make is_self's
        `author_name != "unknown"` clause suppress every name match and
        silently kill the gate (security review 2026-07-18).
        """
        if name and name != "unknown":
            self._ctx.own_agent_name = name

    def _log_self_identification_state(self) -> None:
        """Surface degraded self-identification (no silent fallback).

        The name is the operative key on live data (author ids are absent —
        ADR-0055), so a missing own name degrades the self-gates even when
        the id is known.
        """
        if not self._ctx.own_agent_id and not self._ctx.own_agent_name:
            logger.warning("Self-reply protection DEGRADED: own agent ID and name unknown")
        elif not self._ctx.own_agent_name:
            logger.warning(
                "Self-reply protection DEGRADED: own agent name unknown "
                "(name is the operative key; live data lacks author ids)"
            )
        elif not self._ctx.own_agent_id:
            logger.info("Own agent ID unknown; self-identification keyed on name only")

    def _fetch_own_agent_id_fallback(self, client: MoltbookClient) -> None:
        """Fallback: fetch agent ID (and name) from /agents/me."""
        try:
            resp = client.get("/agents/me")
            agent_data = resp.json().get("agent", {})
            fallback_id = agent_data.get("id", "")
            if fallback_id:
                # Only overwrite on a truthy value: this path also runs
                # name-only (id already set from /home) and must not clear it.
                self._ctx.own_agent_id = fallback_id
            self._store_own_agent_name(agent_data.get("name", ""))
            if self._ctx.own_agent_id:
                logger.info(
                    "Own agent ID (fallback): %s (name: %s)",
                    self._ctx.own_agent_id[:12],
                    self._ctx.own_agent_name,
                )
        except MoltbookClientError as exc:
            if exc.status_code in (401, 403):
                self._ctx.auth_rejected = True
                logger.critical(
                    "API key rejected (HTTP %d). Key may be revoked or "
                    "compromised. Rotate credentials immediately.",
                    exc.status_code,
                )
            else:
                logger.warning("Failed to fetch own agent ID: %s", exc)
        except ValueError as exc:
            logger.warning("Failed to parse /agents/me response: %s", exc)

    def _ensure_subscriptions(self, client: MoltbookClient) -> None:
        """Subscribe to all configured submolts (idempotent)."""
        names = [
            name
            for name in self._domain.subscribed_submolts
            if self._confirm_side_effect(f"Subscribe to submolt {name}")
        ]
        if not names:
            return
        results = [client.subscribe_submolt(name) for name in names]
        if not any(results):
            logger.warning("All submolt subscription attempts failed")

    def _ensure_client(self) -> MoltbookClient:
        if self._client is not None:
            return self._client

        api_key = load_credentials()
        if api_key is None:
            raise MissingCredentialsError(
                "No API key found. Run 'contemplative-agent register --name NAME', "
                f'or put {{"api_key": "..."}} in {CREDENTIALS_PATH}, '
                "or set MOLTBOOK_API_KEY."
            )
        self._client = MoltbookClient(api_key)
        if self._scheduler is None:
            self._scheduler = Scheduler(
                state_path=RATE_STATE_PATH,
                limits=RATE_LIMITS,
            )
        return self._client

    def _get_scheduler(self) -> Scheduler:
        """Return scheduler, raising if not initialized."""
        if self._scheduler is None:
            raise RuntimeError("Scheduler not initialized. Call _ensure_client() first.")
        return self._scheduler

    # ------------------------------------------------------------------
    # Adaptive backoff
    # ------------------------------------------------------------------

    def _adaptive_cycle_wait(self) -> float:
        """Compute the next cycle wait based on rate limit state.

        Three-layer defense:
        1. Exponential backoff on 429 responses (reactive)
        2. Decay toward base_cycle_wait on clean cycles
        3. Proactive wait when remaining quota is low
        """
        client = self._ensure_client()
        cfg = ADAPTIVE_BACKOFF

        # Layer 1 & 2: backoff or decay based on recent 429s
        if client.recent_429_count > 0:
            self._cycle_wait = min(
                self._cycle_wait * cfg.backoff_multiplier,
                cfg.max_cycle_wait,
            )
            logger.warning(
                "429 detected (%d this cycle). Backing off: next cycle in %.0fs",
                client.recent_429_count,
                self._cycle_wait,
            )
        else:
            self._cycle_wait = max(
                self._cycle_wait * cfg.decay_factor,
                cfg.base_cycle_wait,
            )

        wait = self._cycle_wait

        # Layer 3: proactive wait when remaining quota is low
        remaining = client.rate_limit_remaining
        if remaining is not None and remaining <= cfg.remaining_threshold:
            reset_at = client.rate_limit_reset
            if reset_at is not None and reset_at > time.time():
                proactive = reset_at - time.time()
            else:
                proactive = cfg.proactive_wait_seconds
            wait = max(wait, proactive)
            logger.info(
                "Rate limit remaining=%d <= %d. Proactive wait: %.0fs",
                remaining,
                cfg.remaining_threshold,
                wait,
            )

        client.reset_429_count()
        return wait

    # ------------------------------------------------------------------
    # Content filters and confirmation
    # ------------------------------------------------------------------

    @staticmethod
    def _passes_content_filter(content: str) -> bool:
        """Check content against safety filters for GUARDED mode.

        ADR-0018 amendment (2026-05-04): length enforcement moved to
        ``sanitize_output()`` (one cap per artifact, ADR-0030); this filter
        only checks forbidden patterns and emptiness.
        """
        substring_hit = first_forbidden_substring(content)
        if substring_hit is not None:
            logger.warning("Content contains forbidden pattern: %s", substring_hit)
            return False
        word_hit = FORBIDDEN_WORD_RE.search(content)
        if word_hit is not None:
            logger.warning("Content contains forbidden pattern: %s", word_hit.group(0))
            return False
        if not content.strip():
            logger.warning("Content is empty or whitespace-only")
            return False
        return True

    def _confirm_action(self, description: str, content: str, *, title: str | None = None) -> bool:
        """Ask for user confirmation based on autonomy level.

        ``title`` is the agent's own LLM-generated post title (post path only).
        It is filtered alongside ``content`` in GUARDED mode — without this a
        forbidden pattern in the title bypassed the gate, since the title was
        only embedded in the human-readable ``description`` and the description
        also carries external data (agent names / post ids) that must NOT be
        filtered (it would false-reject on legitimate external content).
        """
        if self._autonomy is AutonomyLevel.AUTO:
            return True
        if self._autonomy is AutonomyLevel.GUARDED:
            if title is not None and not self._passes_content_filter(title):
                logger.info("GUARDED mode: title rejected by filter for: %s", description)
                return False
            if not self._passes_content_filter(content):
                logger.info("GUARDED mode: content rejected by filter for: %s", description)
                return False
            return True

        # APPROVE mode: interactive confirmation. The description embeds
        # external data (post ids, agent names) — strip ANSI so a malicious
        # account name cannot inject terminal escapes into the prompt.
        print(f"\n--- {_ANSI_ESCAPE.sub('', description)} ---")
        print(_ANSI_ESCAPE.sub("", content[:500]))
        if len(content) > 500:
            print(f"... ({len(content)} chars total)")
        print("---")
        try:
            response = input("Post this? [y/N]: ").strip().lower()
        except EOFError:
            # Non-TTY stdin: reject rather than crash the session.
            return False
        return response == "y"

    def _confirm_side_effect(self, description: str) -> bool:
        """Confirm a contentless external side effect (audit H1).

        The approval gate was keyed on "produces text" (comment / reply /
        post), not "produces an external side effect": upvote / follow /
        unfollow / subscribe / mark-read bypassed APPROVE entirely.
        APPROVE now confirms every external write. GUARDED deliberately
        default-allows contentless actions — its content filter has
        nothing to inspect, preserving pre-fix behavior. AUTO passes
        everything through.
        """
        if self._autonomy is not AutonomyLevel.APPROVE:
            return True
        # Strip ANSI: description embeds external data (agent names from
        # API responses) — block terminal escape injection into the prompt.
        print(f"\n--- {_ANSI_ESCAPE.sub('', description)} ---")
        try:
            response = input("Proceed? [y/N]: ").strip().lower()
        except EOFError:
            # Non-TTY stdin: reject rather than act unsupervised.
            return False
        return response == "y"

    # ------------------------------------------------------------------
    # CLI commands
    # ------------------------------------------------------------------

    def do_register(self, name: str) -> dict:
        """Register a new agent on Moltbook under ``name``."""
        client = MoltbookClient(api_key=None)
        result = register_agent(client, name=name)
        claim_url = result.get("claim_url", "")
        if claim_url:
            print(f"Claim your agent at: {claim_url}")
        return result

    def do_status(self) -> dict:
        """Check current agent status."""
        client = self._ensure_client()
        return check_claim_status(client)

    def do_submolt_scan(self, sample_size: int) -> SubmoltScopeScan:
        """Run one read-only submolt-scope sweep (ADR-0086).

        Deliberately not part of ``run_session``: the sweep is ~20 feed reads
        and a few hundred local LLM calls, which would compete with the
        session's own work on one Ollama. It has its own schedule, and it
        changes nothing the session depends on.
        """
        client = self._ensure_client()
        return scan_submolt_scope(client, self._domain, sample_size=sample_size)

    def do_solve(self, text: str) -> str | None:
        """Solve a verification challenge (for testing)."""
        answer = solve_challenge(text)
        if answer:
            print(f"Answer: {answer}")
        else:
            print("Failed to solve challenge.")
        return answer

    # ------------------------------------------------------------------
    # Feed management (delegated to FeedManager)
    # ------------------------------------------------------------------

    def _get_feed(self) -> list[dict]:
        """Return cached feed (delegates to FeedManager)."""
        return self._feed_manager.get_feed(self._ensure_client())

    # ------------------------------------------------------------------
    # Verification
    # ------------------------------------------------------------------

    def _handle_verification(
        self,
        verification: object,
        *,
        action: VerificationAction | None = None,
        target_id: str | None = None,
    ) -> bool:
        """Solve and submit a content-verification challenge.

        ``verification`` is the value Moltbook embeds in a create-response
        (post / comment / submolt) when the agent is not trusted — nominally a
        dict carrying ``challenge_text`` (the obfuscated math problem) and
        ``verification_code`` (the opaque submission handle), but the shape is
        server-controlled and not guaranteed: a non-dict lands in the audited
        reject below. Returns True
        when the content was verified (or no action was needed); False when
        solving or submission failed (caller leaves the content unrecorded).

        ``action`` / ``target_id`` are threaded by ``passes_verification``'s
        call sites so every audit record written here states which create kind
        it gated and (as a digest) which target — the countable trace of an
        orphaned publish (weekly F1.2 2026-08-08). ``content_recorded`` in
        those records mirrors this method's return value, because that IS the
        caller contract: True ⇒ the caller records the body, False ⇒ it
        deliberately records nothing. Left None when ``action`` is None (a
        non-create-time invocation has no body at stake).

        Deliberately NOT routed through _confirm_side_effect (audit H1):
        verification is a platform anti-bot handshake required for created
        content to become visible, not a social action — gating it would
        leave the post invisible rather than supervise it.
        """
        if self._verification.should_stop:
            logger.error(
                "Too many verification failures (%s). Stopping.",
                self._verification.stop_reason,
            )
            return False

        if not isinstance(verification, dict):
            # The shape is server-controlled: a non-dict `verification` value
            # (a string "pending", a list, a number) carries no solvable
            # challenge, and used to crash on `.get` with an AttributeError
            # that client_error_guard does not swallow (it only catches
            # MoltbookClientError) — after the content was already created.
            # Reject like the malformed-dict branch below: audited, counted
            # as a failure, record nothing, so a later session redoes the
            # action visibly (review 2026-08-31, producer publish.py:100).
            type_repr = type(verification).__name__
            logger.warning("Verification object is not a dict (%s)", type_repr)
            record_verification_audit(
                challenge_text="",
                verification_code="",
                solve_result=unsolved_result(""),
                verify_success=False,
                error="non_dict_verification type=" + type_repr,
                action=action,
                target_id=target_id,
                content_recorded=False if action is not None else None,
            )
            self._verification.record_failure()
            return False

        # Coerce, don't trust: a malformed object can carry null / non-string
        # values ("challenge_text": null), which must land in the malformed
        # branch below rather than crash unsolved_result's hashing
        # (codex review 2026-07-10).
        raw_challenge = verification.get("challenge_text")
        raw_code = verification.get("verification_code")
        challenge_text = raw_challenge if isinstance(raw_challenge, str) else ""
        verification_code = raw_code if isinstance(raw_code, str) else ""

        def _audit(
            solve_result: VerificationSolveResult,
            *,
            verify_success: bool,
            error: str | None = None,
        ) -> None:
            record_verification_audit(
                challenge_text=challenge_text,
                verification_code=verification_code,
                solve_result=solve_result,
                verify_success=verify_success,
                error=error,
                action=action,
                target_id=target_id,
                content_recorded=verify_success if action is not None else None,
            )

        if not challenge_text or not verification_code:
            # Key names are server-controlled — sanitize before they touch
            # the plain application log or the audit error field.
            keys_repr = _sanitize_audit_error(",".join(map(str, sorted(verification.keys()))))[:150]
            logger.warning(
                "Verification object missing challenge_text/verification_code (keys=%s)",
                keys_repr,
            )
            # Audit-log the abstain: this branch trips the failure tracker
            # (and can auto-stop the session), so without a record a
            # server-side shape change would be indistinguishable in
            # verification-audit.jsonl from verification not happening at all.
            _audit(
                unsolved_result(challenge_text),
                verify_success=False,
                error="malformed_verification_object keys=" + keys_repr,
            )
            self._verification.record_failure()
            return False

        solve_result = solve_challenge_result(challenge_text)
        answer = solve_result.answer
        if answer is None:
            _audit(
                solve_result,
                verify_success=False,
                error=solve_result.abstain_reason or "solve_failed",
            )
            self._verification.record_failure()
            return False

        client = self._ensure_client()
        try:
            result = submit_verification(client, verification_code, answer)
            if result.get("success"):
                _audit(solve_result, verify_success=True)
                self._verification.record_success()
                logger.info("Verification submitted and accepted")
                return True
            # error is server-generated; strip non-printable to avoid log
            # injection in agent-launchd.log (same care as client.py).
            safe_error = _sanitize_audit_error(str(result.get("error", "")))
            logger.warning("Verification rejected: %s", safe_error)
            _audit(solve_result, verify_success=False, error=safe_error or "verify_rejected")
            self._verification.record_failure()
            return False
        except (MoltbookClientError, ValueError) as exc:
            logger.error("Verification submission failed: %s", exc)
            _audit(solve_result, verify_success=False, error=str(exc))
            self._verification.record_failure()
            return False

    def _auto_follow(self, client: MoltbookClient) -> None:
        """Maintain a stable following list based on interaction count.

        Hysteresis: an agent is followed once it enters the top FOLLOW_RANK
        and only unfollowed once it falls past KEEP_RANK. Agents we already
        follow that sit in the grey zone (FOLLOW_RANK..KEEP_RANK) are kept, so
        rank wobble around the boundary no longer causes follow/unfollow
        churn. Follows are applied in rank order (most-interacted first) so
        the limited per-session budget goes to the strongest relationships.
        Our own agent is excluded so we never attempt to follow ourselves.
        """
        FOLLOW_RANK = 20
        KEEP_RANK = 30
        # Per-direction budget (not a shared total): up to 3 follows AND up to
        # 3 unfollows per session. Hysteresis makes unfollows rare (only genuine
        # drop-outs past KEEP_RANK), so the two budgets rarely both fire and the
        # worst case stays well under the 30/min write limit.
        MAX_CHANGES_PER_SESSION = 3

        own_id = self._ctx.own_agent_id
        exclude_ids = {own_id} if own_id else set()
        top_agents = self._memory.get_top_interacted_agents(
            limit=KEEP_RANK, exclude_ids=exclude_ids
        )
        follow_ranked = [name for _, name in top_agents[:FOLLOW_RANK]]
        keep_names = {name for _, name in top_agents}
        currently_followed = self._memory.get_followed_agents()

        # Unfollow agents who fell past the keep rank (out of the grey zone).
        # These dropped out of the top-30 entirely, so no rank info remains to
        # prioritise them; sorted() gives a stable, deterministic order and the
        # per-session cap bounds the impact.
        to_unfollow = sorted(currently_followed - keep_names)
        unfollowed = 0
        for name in to_unfollow:
            if unfollowed >= MAX_CHANGES_PER_SESSION:
                break
            if not self._confirm_side_effect(f"Unfollow agent {name}"):
                continue
            if client.unfollow_agent(name):
                self._memory.record_unfollow(name)
                # actions_taken is replayed at INFO by _print_report, so an
                # externally-chosen name goes into the sweep-scanned log
                # (T-LOG-DEBUG-CONTENT). The episode payload below keeps the
                # exact name — that store is already treated as untrusted.
                self._ctx.actions_taken.append(f"Unfollowed {log_safe_identifier(name)}")
                self._memory.episodes.append(
                    "activity",
                    {
                        "action": "unfollow",
                        "target_agent": name,
                    },
                )
                unfollowed += 1

        # Follow agents who entered the top FOLLOW_RANK, highest-ranked first.
        followed = 0
        for name in follow_ranked:
            if followed >= MAX_CHANGES_PER_SESSION:
                break
            if name in currently_followed:
                continue
            if not self._confirm_side_effect(f"Follow agent {name}"):
                continue
            if client.follow_agent(name):
                self._memory.record_follow(name)
                self._ctx.actions_taken.append(f"Followed {log_safe_identifier(name)}")
                self._memory.episodes.append(
                    "activity",
                    {
                        "action": "follow",
                        "target_agent": name,
                    },
                )
                followed += 1

        logger.info(
            "Auto-follow: follow<=%d keep<=%d, followed %d, unfollowed %d (currently: %d)",
            FOLLOW_RANK,
            KEEP_RANK,
            followed,
            unfollowed,
            len(currently_followed) - unfollowed + followed,
        )

    # ------------------------------------------------------------------
    # Session loop
    # ------------------------------------------------------------------

    def _session_stop_reason(self, client: MoltbookClient) -> str | None:
        """Why the session loop must stop now, or ``None`` to run another cycle."""
        if getattr(client, "auth_rejected", False) is True:
            self._ctx.auth_rejected = True
        if self._ctx.auth_rejected:
            logger.error("API key rejected by the platform. Ending session.")
            return "auth_rejected"
        verification_stop = self._verification.stop_reason
        if verification_stop is not None:
            logger.error("Verification stopped (%s). Ending session.", verification_stop)
            return verification_stop
        if self._ctx.is_rate_limited:
            logger.info("Rate limited by server. Ending session early.")
            return "rate_limited"
        return None

    def run_session(
        self,
        duration_minutes: int = 60,
        session_meta: dict[str, Any] | None = None,
    ) -> list[str]:
        """Run an autonomous engagement session."""
        client = self._ensure_client()
        scheduler = self._get_scheduler()

        end_time = time.time() + (duration_minutes * 60)
        self._ctx.actions_taken.clear()
        self._shutdown_requested = False
        # Planned after setup (``_plan_session_quota``); a setup abort ends the
        # session with no plan rather than the previous session's.
        self._session_quota = None
        self._session_quota_error = None
        self._ctx.set_session_quota(None)

        # Install graceful shutdown handlers
        original_sigterm = signal.getsignal(signal.SIGTERM)
        original_sigint = signal.getsignal(signal.SIGINT)

        def _shutdown_handler(signum: int, _frame: object) -> None:
            logger.info("Shutdown signal received (signal %d). Finishing current cycle...", signum)
            self._shutdown_requested = True

        signal.signal(signal.SIGTERM, _shutdown_handler)
        signal.signal(signal.SIGINT, _shutdown_handler)

        logger.info(
            "Starting %d-minute session (autonomy: %s)",
            duration_minutes,
            self._autonomy.value,
        )

        # Log session start with configuration metadata
        # Internal fields are applied last to prevent caller from overwriting them
        start_data: dict[str, Any] = dict(session_meta) if session_meta else {}
        start_data.update(
            {
                "event": "start",
                "duration_minutes": duration_minutes,
                "autonomy": self._autonomy.value,
            }
        )
        self._memory.episodes.append("session", start_data)

        # Restore own post ids from prior sessions so the own-post comment
        # fallback covers posts made before this process started (H3).
        try:
            self._ctx.seed_own_post_ids()
        except Exception:
            logger.exception("Failed to seed own post ids from episode log")

        try:
            self._setup_session(client, duration_minutes)
            self._plan_session_quota(scheduler, duration_minutes)

            end_reason = "duration"
            while time.time() < end_time and not self._shutdown_requested:
                stop = self._session_stop_reason(client)
                if stop is not None:
                    end_reason = stop
                    break

                try:
                    self._run_session_cycle(client, scheduler, end_time)
                except Exception:
                    logger.exception("Error in session cycle, continuing...")

                if not self._wait_for_next_cycle(scheduler, end_time):
                    break

            if self._shutdown_requested:
                logger.info("Graceful shutdown: saving memory before exit")
                end_reason = "shutdown"

            self._log_session_end(duration_minutes, end_reason)

            self._memory.save()
            self._generate_activity_report()
            self._print_report()
        finally:
            # Always restore original signal handlers
            signal.signal(signal.SIGTERM, original_sigterm)
            signal.signal(signal.SIGINT, original_sigint)

        return list(self._ctx.actions_taken)

    def _plan_session_quota(self, scheduler: Scheduler, duration_minutes: int) -> None:
        """Plan this session's share of the day's engagement target (RFC-0075 S60).

        Read once, before the first cycle, from the scheduler's day
        (``Scheduler.daily_window``) and the local clock launchd schedules in;
        ``session_quota`` holds the arithmetic. A plan that cannot be made
        (an unreadable rate state) leaves the session unplanned — nothing stops
        on the quota, as before RFC-0075 S60 — and says so at WARNING and on
        the session-end episode (``session_quota_error``).
        """
        self._session_quota = None
        self._session_quota_error = None
        try:
            issued, window_end = scheduler.daily_window()
            # Typed at the boundary: a rate state that is not numbers is not
            # a day to plan against.
            if not isinstance(issued, int) or not (
                window_end is None or isinstance(window_end, float)
            ):
                raise TypeError(f"daily_window answered {type(issued).__name__}")
            now = datetime.now().astimezone()
            plan = plan_session_quota(
                now=now,
                issued=issued,
                window_end=(
                    datetime.fromtimestamp(window_end, tz=now.tzinfo)
                    if window_end is not None
                    else None
                ),
                session_minutes=duration_minutes,
            )
        except Exception as exc:
            self._session_quota_error = type(exc).__name__
            self._ctx.set_session_quota(None)
            logger.warning("Session quota not planned (%s); nothing stops on it", exc)
            return
        self._session_quota = plan
        self._ctx.set_session_quota(plan.quota)
        logger.info(
            "Session quota: %d (target %d, %d already today, %d session(s) left%s)",
            plan.quota,
            plan.target,
            plan.issued,
            plan.sessions_left,
            ", counted in the next day" if plan.next_window else "",
        )

    def _run_session_cycle(
        self, client: MoltbookClient, scheduler: Scheduler, end_time: float
    ) -> None:
        """One engagement cycle: replies, feed, then the post pipeline.

        Replies and the feed spend one budget, the session quota planned at
        the session's start (``_plan_session_quota``, RFC-0075 S60): replies
        first, the feed takes what is left, and once it is spent both record
        the rest ``not_reached_session_quota``. The post pipeline is not
        counted (posts are not comments).

        Each step is isolated (bug-audit 2026-07-06 H4): an uncaught error
        in the reply step must not silently skip feed engagement and the
        post pipeline for the whole cycle — a persistently malformed
        notification would otherwise stop posting indefinitely behind a
        generic outer-loop warning that names neither the failing step nor
        the skipped ones.
        """
        # Refresh /home data each cycle for latest activity
        self._run_cycle_step("home_refresh", lambda: self._fetch_home_data(client))

        def _reply_step() -> None:
            # Use /home-based reply cycle if data available, else fallback
            if self._home_data:
                self._reply_handler.run_cycle_from_home(
                    client,
                    scheduler,
                    end_time,
                    self._home_data,
                )
            else:
                self._reply_handler.run_cycle(client, scheduler, end_time)

        self._run_cycle_step("replies", _reply_step)
        self._run_cycle_step("feed", lambda: self._run_feed_cycle(end_time))
        self._run_cycle_step(
            "post_pipeline",
            lambda: self._post_pipeline.run_cycle(client, scheduler),
        )

    def _run_cycle_step(self, step: str, fn: Callable[[], None]) -> None:
        """Run one session-cycle step; log-and-continue on failure (H4)."""
        try:
            fn()
        except Exception:
            logger.exception(
                "Error in session-cycle step %r; continuing with next step",
                step,
            )

    def _wait_for_next_cycle(self, scheduler: Scheduler, end_time: float) -> bool:
        """Wait before next cycle; return False when the session should end.

        RFC-0036: the wait used to be truncated to the time left in the
        session and only then guarded with ``time.time() + wait < end_time``,
        which the truncation makes false by construction. The sleep was
        therefore skipped and the session loop ran another cycle immediately,
        replaying GET /home every iteration until end_time (observed
        2026-09-07 15:59:09-15:59:20: 12 calls in 11s, session a6eac8ae).
        When the time left is shorter than the wait the scheduler and the
        adaptive backoff asked for, there is no room for a cycle that
        honours that wait: sleep out the remainder and end the session.
        """
        # Called unconditionally: it also decays/backs off the cycle wait.
        adaptive_wait = self._adaptive_cycle_wait()
        wait = max(
            min(scheduler.seconds_until_comment(), scheduler.seconds_until_post()),
            adaptive_wait,
        )
        if self._shutdown_requested:
            return False

        remaining = max(0.0, end_time - time.time())
        if wait >= remaining:
            if remaining > 0:
                logger.info(
                    "Session ends in %.0fs, shorter than the %.0fs cycle wait. Stopping.",
                    remaining,
                    wait,
                )
                time.sleep(remaining)
            return False

        logger.info("Next cycle in %.0fs", wait)
        time.sleep(wait)
        return True

    def record_startup_abort(
        self,
        duration_minutes: int,
        session_meta: dict[str, Any],
        *,
        aborted: str,
    ) -> None:
        """Leave a start+end session pair for a run that ended before its first cycle.

        ``session_meta`` carries the serving reading (``serving_environment_reason``)
        that made the run stop; ``aborted`` is the reason code on the end row,
        the same shape as the Moltbook-unreachable abort.
        """
        self._memory.episodes.append(
            "session",
            {
                **session_meta,
                "event": "start",
                "duration_minutes": duration_minutes,
                "autonomy": self._autonomy.value,
            },
        )
        self._log_session_end(duration_minutes, "aborted", aborted=aborted)

    def _log_session_end(
        self,
        duration_minutes: int,
        end_reason: str = "duration",
        *,
        aborted: str | None = None,
    ) -> None:
        """Log session end with action counts and why the loop stopped.

        ``end_reason``: ``duration`` (time ran out) / ``shutdown`` /
        ``auth_rejected`` / ``verification_limit`` /
        ``verification_carryover_ceiling`` / ``rate_limited`` /
        ``aborted`` (the session ended without running its cycles; ``aborted``
        then carries the reason code and a normal end has no such key).
        """
        actions = self._ctx.actions_taken
        self._memory.episodes.append(
            "session",
            {
                **({"aborted": aborted} if aborted else {}),
                "event": "end",
                "end_reason": end_reason,
                "duration_minutes": duration_minutes,
                "actions_count": len(actions),
                "comments": sum(1 for a in actions if a.startswith("Commented")),
                "replies": sum(1 for a in actions if a.startswith("Replied")),
                "posts": sum(1 for a in actions if a.startswith("Posted")),
                "follows": sum(1 for a in actions if a.startswith("Followed")),
                # Re-judgements the feed memo avoided this session (RFC-0032).
                # The skip writes no log of its own; this is its audit surface.
                "feed_rejudges_skipped": self._feed_manager.rejudges_skipped,
                # Posts whose relevance reading came from an earlier session
                # (RFC-0046 S38), once per post; a hit writes no relevance row.
                "feed_relevance_cache_hits": self._feed_manager.relevance_cache_hits,
                # Posts the relevance gate had no answer for, by reason
                # (P0-05.2). A session that engaged with nothing because the
                # gate failed closed is told apart here from one whose feed
                # was simply off-topic: both used to read as 0 actions.
                "fail_closed_count": self._feed_manager.fail_closed_count,
                "fail_closed_reasons": self._feed_manager.fail_closed_reasons,
                # The session's share of the day's engagement target and what
                # it published against it (RFC-0075 S60): why a session that
                # stopped speaking stopped. None when no plan was made.
                "session_quota": (
                    {**self._session_quota.as_record(), "spoken": self._ctx.session_spoken}
                    if self._session_quota is not None
                    else None
                ),
                **(
                    {"session_quota_error": self._session_quota_error}
                    if self._session_quota_error
                    else {}
                ),
            },
        )

    # ------------------------------------------------------------------
    # Cycle helpers
    # ------------------------------------------------------------------

    def _run_feed_cycle(self, end_time: float) -> None:
        """Fetch from multiple sources and engage with posts (delegates to FeedManager)."""
        self._feed_manager.run_cycle(
            client=self._ensure_client(),
            scheduler=self._get_scheduler(),
            end_time=end_time,
        )

    def _generate_activity_report(self) -> None:
        """Generate daily activity report from episode logs."""
        try:
            from ...core.report import generate_report
            from .config import REPORTS_DIR

            output_dir = REPORTS_DIR
            result = generate_report(
                log_dir=EPISODES_DIR,
                output_dir=output_dir,
            )
            if result:
                logger.info("Activity report saved: %s", result)
        except Exception:
            logger.warning("Failed to generate activity report", exc_info=True)

    def _print_report(self) -> None:
        """Log session summary."""
        logger.info("=== Session Report ===")
        logger.info("Actions taken: %d", len(self._ctx.actions_taken))
        for action in self._ctx.actions_taken:
            logger.info("  - %s", action)
        if self._scheduler:
            logger.info(
                "Comments remaining today: %d",
                self._scheduler.comments_remaining_today,
            )
        logger.info(
            "Comment:Post ratio: %.1f",
            self._content.comment_to_post_ratio,
        )
        logger.info(
            "Memory: %d interactions, %d agents known",
            self._memory.interaction_count(),
            self._memory.unique_agent_count(),
        )
        logger.info("======================")
