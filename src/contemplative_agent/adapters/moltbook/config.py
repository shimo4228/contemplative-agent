"""Moltbook platform-specific constants.

URLs, paths, timeouts, and rate limits specific to the Moltbook deployment.
"""

from dataclasses import dataclass
from pathlib import Path

from ...core._io import resolve_home_path
from ...core.env import env_get
from ...core.llm import DEFAULT_OLLAMA_MODEL, DEFAULT_OLLAMA_URL

# --- API ---
BASE_URL = "https://www.moltbook.com/api/v1"
ALLOWED_DOMAIN = "www.moltbook.com"

# Submolt feeds (/submolts/{name}/feed) return `content` truncated to a
# preview of this length; the following feed (/feed?filter=following) returns
# the full body. A post whose content length equals this exact value is a
# truncation candidate worth re-fetching via GET /posts/{id}.
FEED_CONTENT_PREVIEW_LEN = 500

# --- Data paths ---
DEFAULT_MOLTBOOK_HOME = Path.home() / ".config" / "moltbook"
MOLTBOOK_DATA_DIR = resolve_home_path(env_get("MOLTBOOK_HOME", str(DEFAULT_MOLTBOOK_HOME)))
CREDENTIALS_PATH = MOLTBOOK_DATA_DIR / "credentials.json"
RATE_STATE_PATH = MOLTBOOK_DATA_DIR / "rate_state.json"
# Process lock serialising the scheduled run/distill entry points (audit M5).
RUN_LOCK_PATH = MOLTBOOK_DATA_DIR / ".run.lock"
EPISODE_LOG_DIR = MOLTBOOK_DATA_DIR / "logs"
# Episode logs (YYYY-MM-DD.jsonl — raw text authored by OTHER agents, the
# prompt-injection carrier) live in their own subdirectory so the read boundary
# is a folder, not a filename regex over everything in logs/. Every other file
# under EPISODE_LOG_DIR is self-written telemetry and stays readable (ADR-0107).
EPISODES_DIR = EPISODE_LOG_DIR / "episodes"
# RFC-0087: ids of the peer posts behind each published self-post (seed_memory).
SEED_MEMORY_PATH = EPISODE_LOG_DIR / "seed-memory.jsonl"

COMMENTED_CACHE_PATH = MOLTBOOK_DATA_DIR / "commented_cache.json"
# RFC-0046 S38: relevance readings remembered across sessions (relevance_cache).
RELEVANCE_CACHE_PATH = MOLTBOOK_DATA_DIR / "relevance_cache.json"

# --- Runtime data (lives in MOLTBOOK_HOME, user-specific) ---
# Leaf names beside the frozen paths, for the same reason as
# ``SKILLS_DIRNAME``: the store writers derive their paths from a per-call /
# test-patched data root, and a second spelling of the layout is how the
# adopt guard silently stops recognising the canonical target (P4-2).
IDENTITY_FILENAME = "identity.md"
IDENTITY_PATH = MOLTBOOK_DATA_DIR / IDENTITY_FILENAME
KNOWLEDGE_PATH = MOLTBOOK_DATA_DIR / "knowledge.json"
AGENTS_PATH = MOLTBOOK_DATA_DIR / "agents.json"
SKILLS_DIRNAME = "skills"
SKILLS_DIR = MOLTBOOK_DATA_DIR / SKILLS_DIRNAME
# ADR-0097 D5: the skill store's exit. A retired skill MOVES here instead of
# being unlinked, so "removed from the store" and "gone" stop being the same
# act and restoring is a plain `mv` back. Only the leaf name lives here
# beside ``SKILLS_DIRNAME`` because the two writers (`cli/remove_skill.py`'s
# `remove-skill` and `cli/adopt.py`'s `adopt-staged --archive-names`, both
# archiving through `cli/skill_archive.py`) derive the store dir from
# ``MOLTBOOK_DATA_DIR`` at call time rather than from ``SKILLS_DIR``, which
# is frozen at import and would ignore a per-call / test-patched home.
# A leading dot so it is invisible to every store reader: they all glob
# ``*.md`` non-recursively, and ``read_markdown_documents`` skips dotted
# entries besides. The directory is created lazily at the first archive —
# an empty one in every fresh ``init`` would advertise an exit nobody used.
SKILLS_ARCHIVE_DIRNAME = ".archive"
RULES_DIR = MOLTBOOK_DATA_DIR / "rules"
CONSTITUTION_DIRNAME = "constitution"
CONSTITUTION_DIR = MOLTBOOK_DATA_DIR / CONSTITUTION_DIRNAME
MEDITATION_DIR = MOLTBOOK_DATA_DIR / "meditation"
REPORTS_DIR = MOLTBOOK_DATA_DIR / "reports" / "comment-reports"
STAGED_DIR = MOLTBOOK_DATA_DIR / ".staged"
VIEWS_DIR = MOLTBOOK_DATA_DIR / "views"
PROMPTS_DIR = MOLTBOOK_DATA_DIR / "prompts"
EPISODE_EMBEDDINGS_PATH = MOLTBOOK_DATA_DIR / "embeddings.sqlite"
SNAPSHOTS_DIR = MOLTBOOK_DATA_DIR / "snapshots"

# --- Agent pacing ---
COMMENT_PACING_MIN_SECONDS = 60
COMMENT_PACING_MAX_SECONDS = 180

# --- Ollama LLM ---
# Same single-source rule as OLLAMA_MODEL below: the localhost literal lives in
# core/llm/backend.py only (a second definition is how the two drift apart).
OLLAMA_BASE_URL = DEFAULT_OLLAMA_URL
# Track the core generation default (ADR-0069: gemma4:e4b) as the single source
# of truth. Agent.__init__ passes this to configure_llm(ollama_model=...), so a
# bare literal here would silently re-pin the autonomous `run` path to a stale
# model even after the core default changes — the exact drift ADR-0069's
# cross-model review caught. Env still wins at call time via llm.get_ollama_model().
OLLAMA_MODEL = DEFAULT_OLLAMA_MODEL

# --- HTTP client ---
MAX_VERIFICATION_FAILURES = 7
# Cumulative ceiling across sessions (P1-07.3 follow-up). The platform's
# suspension rule is read as 10 consecutive verification failures
# (unconfirmed, docs/evidence/moltbook-platform-readings.md). The failure
# streak read back from the audit log plus this session's failures must never
# pass this value, which leaves two failures of margin. A session that finds
# the carried streak already at the ceiling attempts no verification at all
# and ends with ``verification_carryover_ceiling``.
VERIFICATION_CARRYOVER_CEILING = 8
# Max length of an untrusted Moltbook CAPTCHA challenge fed to either the
# deterministic parser (verification_parse) or the LLM solve path (verification);
# anything longer is malicious or unparseable by the finite grammar — abstain.
# Shared here so the two bounds cannot silently drift apart.
MAX_CHALLENGE_INPUT = 2000
MAX_RETRY_ON_429 = 3
CONNECT_TIMEOUT = 30
READ_TIMEOUT = 60


# --- Rate limits ---
@dataclass(frozen=True)
class RateLimits:
    """Rate limits for Moltbook API actions."""

    post_interval_seconds: int = 1800  # 1 per 30 min
    comment_interval_seconds: int = 20
    # A runaway guard, not a target. skill.md 1.12.0 and rules.md state 50
    # comments a day; the agent runs at about 77 a day (replies + comments).
    # The owner kept 300 on 2026-11-05 and aims to fall under 50 by choosing
    # what to answer (RFC-0068, RFC-0075), not by cutting at a cap.
    comments_per_day: int = 300


RATE_LIMITS = RateLimits()

# The day's engagement target, comments and replies together (RFC-0075 部品 3,
# owner-approved 2026-11-28): Moltbook's own figure — skill.md 1.12.0 "50
# comments per day (generous for genuine use, stops farming)" and the rules.md
# table "Comments: ... 50/day". A target, not a cap: each session takes its
# share of what is left of the day (``session_quota``) and the cap above stays
# the runaway guard.
DAILY_ENGAGEMENT_TARGET = 50

# Hours between scheduled sessions; launchd starts one at every multiple of it
# from local midnight (JST 0 / 6 / 12 / 18 at 6). ``install-schedule
# --interval`` defaults to this value, and the session quota counts the day's
# remaining sessions from it.
SCHEDULED_SESSION_INTERVAL_HOURS = 6


@dataclass(frozen=True)
class AdaptiveBackoffConfig:
    """Adaptive backoff parameters for API rate limit management.

    The API uses separate quotas: GET 60 req/min, POST 30 req/min.
    One cycle consumes ~3-5 requests with /home-based approach.
    """

    base_cycle_wait: float = 60.0  # Normal cycle interval (seconds)
    max_cycle_wait: float = 600.0  # Maximum backoff (10 minutes)
    backoff_multiplier: float = 2.0  # Exponential backoff multiplier
    decay_factor: float = 0.5  # Shrink factor on clean cycle
    remaining_threshold: int = 10  # Start slowing when <= 10 remaining
    read_budget_reserve: int = 5  # In-cycle: stop GET when <= 5 remaining
    write_budget_reserve: int = 3  # In-cycle: stop POST when <= 3 remaining
    proactive_wait_seconds: float = 120.0  # Default wait when reset time unknown


ADAPTIVE_BACKOFF = AdaptiveBackoffConfig()
