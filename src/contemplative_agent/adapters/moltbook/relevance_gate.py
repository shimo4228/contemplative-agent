"""The relevance gate: a 4-level Score read and its record (RFC-0046 / ADR-0113).

One row per relevance reading in ``logs/relevance-{date}.jsonl``: what the
decision backend says when asked, for the ``relevance`` face, the 4-level
Score (``core.relevance_state``) read through first-token logprobs, and the
gate outcome that gives. Every failure degrades to a named reason in the row.

**One judge, fail-closed (RFC-0046 cleanup 2, owner decision 2026-10-07).**
The gate is ``P(directly on-topic) >= domain.relevance_threshold_score4`` and
it is the only relevance judgment the feed acts on: the comment, the upvote,
the pre-action note and the full-body fetch all follow it. The feed no longer
asks the free-generated 0-1 score — deleted with its prompt in RFC-0046
cleanup 3 (ADR-0113 amendment 3) — so a row carries no ``live_*`` /
``threshold_applied`` / ``author_known`` field (rows written before
2026-10-07 do). When the gate cannot answer — the domain has no
``relevance_score4``, the decision was not ``answered`` (no backend
included), or resolving raised — the outcome is ``gate_source:
"fail_closed"`` with ``enforce_gate`` null and the cause in
``enforce_reason`` (no silent fallback, ADR-0075): the feed engages with
nothing that cycle and asks again on the next. Fail-closed is a form of
absence: with no answer there is no action, and nothing to fall back to.

**No switch but the backend (ADR-0113 amendment 3).** The gate is always on:
``DECISION_FACES`` / ``DECISION_ENFORCE`` and the ``enforce_unconfigured``
reason are gone (rows written before the amendment may carry that reason).
``DECISION_MODEL`` set empty leaves no backend; every read is then
``decision_reason: "unconfigured"`` and the gate fails closed
(``enforce_backend_null``). Leaving ``audit_dir`` unset — the default —
disables the recorder, which is its kill switch; it is independent of the
gate.

**Two callers of one gate (ADR-0113 amendment 2, 2026-10-09).** The feed and
self-post seed selection (ADR-0043) ask the same question, cut at the same
``relevance_score4``, through ``feed_manager.read_relevance_gate``. A row says
which asked in ``source`` (:data:`SOURCE_FEED` / :data:`SOURCE_SEED`; rows
written before the field existed are all feed rows), and the telemetry caller
differs the same way. The feed writes the cross-session cache's feed section;
seed selection only reads it. The reply cycle (RFC-0075 S57) is a third caller,
``source: "reply"``, cut at the same ``relevance_score4``: it asks
:func:`enforce_and_record` directly, and remembers its answers in a per-session
memo and, across sessions, in the cache's own reply section (RFC-0082; a
comment is not a feed post, so the two never share an entry). The
submolt-scope instrument (ADR-0086) asks the same question through :func:`read_score4` under its own caller and writes its own
log, never a row here.

The state's ``domain`` is identity + axioms
(``core.relevance_state.production_domain_text``, RFC-0046) and every row
names it in ``domain_source``.

The post body is stored only as ``content_b64`` + digest (``b64_audit_fields``),
the same form ``submolt-scope`` uses: a Claude Code session reading this log
meets no plaintext from another agent.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ...core._io import append_jsonl_restricted, b64_audit_fields, now_iso, strip_to_printable
from ...core.llm import (
    REASON_ANSWERED,
    decide,
    decision_backend_name,
)
from ...core.relevance_state import (
    DOMAIN_SOURCE_PRODUCTION,
    TOP_LEVEL,
    build_state,
    production_domain_text,
    score4_question,
    state_text,
)

logger = logging.getLogger(__name__)

LOG_PREFIX = "relevance-"
# Which caller asked the gate: the row's ``source`` field. Closed. A row
# without the field predates seed selection's move to this gate (2026-10-09)
# and is a feed row.
SOURCE_FEED = "feed"
SOURCE_SEED = "seed"
# The reply cycle (RFC-0075 S57): the text is a counterparty's comment and the
# row's ``post_id`` holds the comment's id (the notification's on the
# notification route) — the reply-order record's ``comment_id``.
SOURCE_REPLY = "reply"
SOURCES: tuple[str, ...] = (SOURCE_FEED, SOURCE_SEED, SOURCE_REPLY)
# Telemetry caller tags (``logs/llm-calls-*.jsonl``, ``kind: "decision"``),
# one per source, so the gate's calls stay separable by who asked and from the
# generation rows the deleted free-generated scorer wrote (its feed and
# submolt-scope callers stopped on 2026-10-09). The feed's tag keeps its shadow-era spelling on purpose:
# it names a series in ``llm-calls-*.jsonl`` that runs back to 2026-09-22,
# and renaming it would cut that series in two (the module was renamed, the
# data was not).
DECISION_CALLER = "moltbook.relevance_shadow"
SEED_DECISION_CALLER = "moltbook.relevance_seed"
REPLY_DECISION_CALLER = "moltbook.relevance_reply"
_CALLER_BY_SOURCE: dict[str, str] = {
    SOURCE_FEED: DECISION_CALLER,
    SOURCE_SEED: SEED_DECISION_CALLER,
    SOURCE_REPLY: REPLY_DECISION_CALLER,
}
# The same byte cap submolt-scope gives the same kind of text.
_MAX_POST_AUDIT_BYTES = 8192
_POST_ID_MAX_CHARS = 64

_DECISION_FIELDS: tuple[str, ...] = (
    "decision_backend",
    "decision_model",
    "decision_reason",
    "decision_p",
    "decision_p_top",
    "decision_expected_level",
    "decision_latency_ms",
)

# Why the gate's outcome is what it is. Closed: ``enforced`` is the only value
# with ``gate_source == "score4"``; each other names one missing piece and
# means the gate failed closed. Rows written before ADR-0113 amendment 3 may
# also carry ``enforce_unconfigured`` (``DECISION_ENFORCE`` lacked
# ``relevance``), a switch that no longer exists.
ENFORCE_ENFORCED = "enforced"
ENFORCE_NO_THRESHOLD = "enforce_no_threshold"  # domain has no relevance_score4
# The decision was not answered; the row's ``decision_reason`` says how.
ENFORCE_BACKEND_NULL = "enforce_backend_null"
ENFORCE_EXCEPTION = "enforce_exception"  # resolving the outcome raised
ENFORCE_REASONS: tuple[str, ...] = (
    ENFORCE_ENFORCED,
    ENFORCE_NO_THRESHOLD,
    ENFORCE_BACKEND_NULL,
    ENFORCE_EXCEPTION,
)
# The reasons no answer can fix within a session: the configuration lacks a
# piece, so every post this session fails closed for the same cause. (No
# backend at all is a configuration cause too, but it reads as
# ``enforce_backend_null``; the CLI warns about it once at startup.)
CONFIGURATION_REASONS = frozenset({ENFORCE_NO_THRESHOLD})
# Decision reasons that come from the post's own text, not from the backend,
# the batch or the configuration: the next post may well be answered, so the
# feed skips this one instead of ending the cycle. Every other reason
# (``circuit_open``, ``http_error``, ``budget_exceeded``, ``backend_exception``
# — which an outage also raises — ...) ends it.
POST_LEVEL_DECISION_REASONS = frozenset({"no_option_observed"})
GATE_SOURCE_SCORE4 = "score4"
# No answer to cut, so no verdict. Rows written before 2026-10-07 carry
# ``"live"`` here instead: the free-generated gate that acted then.
GATE_SOURCE_FAIL_CLOSED = "fail_closed"


@dataclass(frozen=True)
class EnforceOutcome:
    """The gate's outcome for one post, and why. ``enforce_gate`` is None unless enforced.

    None is "no verdict", never "judged and closed": the caller engages with
    nothing and does not memoize it, so the next cycle asks again.
    """

    gate_source: str
    enforce_gate: bool | None
    enforce_reason: str
    enforce_threshold: float | None

    def fields(self) -> dict[str, Any]:
        return {
            "gate_source": self.gate_source,
            "enforce_gate": self.enforce_gate,
            "enforce_reason": self.enforce_reason,
            "enforce_threshold": self.enforce_threshold,
        }


@dataclass(frozen=True)
class RecordedReading:
    """What :func:`enforce_and_record` decided, and the decision half it read.

    ``decision`` is the row's decision fields (``decision_reason``,
    ``decision_p_top`` ...); None only for a reading built by hand (the
    gate itself always asks). The cross-session relevance cache
    (``relevance_cache``) remembers it, and re-derives ``outcome`` from it with
    :func:`resolve_enforce` at today's threshold.
    """

    outcome: EnforceOutcome
    decision: Mapping[str, Any] | None
    # When this reading came from the cross-session cache: the remembered
    # ``judged_at``. None for a fresh read (or none at all).
    cached_at: str | None = None

    @property
    def post_level_failure(self) -> bool:
        """The gate failed closed for a reason tied to this post's text alone."""
        reason = self.decision.get("decision_reason") if self.decision is not None else None
        return (
            self.outcome.enforce_reason == ENFORCE_BACKEND_NULL
            and reason in POST_LEVEL_DECISION_REASONS
        )

    @property
    def p_top(self) -> float | None:
        """P(directly on-topic) when the decision answered, else None."""
        value = self.decision.get("decision_p_top") if self.decision is not None else None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        return float(value)


_audit_dir: Path | None = None


def configure_relevance_gate(audit_dir: Path | None = None) -> None:
    """Point the recorder at a log directory. ``None`` leaves it off."""
    global _audit_dir
    _audit_dir = audit_dir


def reset_relevance_gate() -> None:
    global _audit_dir
    _audit_dir = None


def _null_decision(reason: str) -> dict[str, Any]:
    fields: dict[str, Any] = {name: None for name in _DECISION_FIELDS}
    fields["decision_reason"] = reason
    return fields


def read_score4(content: str, *, caller: str = DECISION_CALLER) -> dict[str, Any]:
    """Ask the 4-level Score once; the decision half of a row. Never raises.

    The one reader of the question: the gate (feed and seed selection) and the
    submolt-scope instrument all come through here, under their own telemetry
    *caller*. Its own handler: anything raised while building the question or
    the state (an unparseable home override of the prompt, say) or while
    reading the answer (a distribution shorter than the levels) is recorded as
    ``backend_exception``, and the gate then fails closed
    (``enforce_backend_null``).
    """
    try:
        return _read_decision(content, caller)
    except Exception as exc:
        logger.warning("relevance read failed (the gate fails closed): %s", exc)
        return _null_decision("backend_exception")


def _read_decision(content: str, caller: str) -> dict[str, Any]:
    question = score4_question()
    state = state_text(build_state(production_domain_text(), content))
    result = decide(state, (question,), caller=caller, system="")
    if result is None:
        # No backend: nothing was sent and nothing was timed.
        return _null_decision("unconfigured")
    fields = _null_decision(result.reason)
    fields["decision_backend"] = decision_backend_name()
    fields["decision_model"] = result.model
    fields["decision_latency_ms"] = result.latency_ms
    answer = result.answers[0] if result.answers else None
    if answer is not None and answer.reason == REASON_ANSWERED:
        probabilities = [round(p, 6) for _level, p in answer.probabilities]
        expected = answer.expected_level()
        fields["decision_p"] = probabilities
        fields["decision_p_top"] = probabilities[TOP_LEVEL]
        fields["decision_expected_level"] = round(expected, 6) if expected is not None else None
    return fields


def _resolve(decision: Mapping[str, Any], threshold: float | None) -> EnforceOutcome:
    if threshold is None:
        return EnforceOutcome(GATE_SOURCE_FAIL_CLOSED, None, ENFORCE_NO_THRESHOLD, None)
    p_top = decision.get("decision_p_top")
    if (
        decision.get("decision_reason") != REASON_ANSWERED
        or isinstance(p_top, bool)
        or not isinstance(p_top, (int, float))
    ):
        return EnforceOutcome(GATE_SOURCE_FAIL_CLOSED, None, ENFORCE_BACKEND_NULL, threshold)
    return EnforceOutcome(GATE_SOURCE_SCORE4, p_top >= threshold, ENFORCE_ENFORCED, threshold)


def resolve_enforce(decision: Mapping[str, Any], threshold: float | None) -> EnforceOutcome:
    """The gate outcome for one decision half of a row. Never raises.

    Anything raised here fails closed with ``enforce_exception``: the post is
    not engaged this cycle, and the session goes on.
    """
    try:
        return _resolve(decision, threshold)
    except Exception as exc:
        logger.warning("relevance gate failed (fails closed): %s", exc)
        kept = threshold if isinstance(threshold, (int, float)) else None
        return EnforceOutcome(GATE_SOURCE_FAIL_CLOSED, None, ENFORCE_EXCEPTION, kept)


def enforce_and_record(
    post_id: str,
    content: str,
    *,
    threshold_score4: float | None,
    source: str = SOURCE_FEED,
) -> RecordedReading:
    """The gate outcome for this post, and its row. Never raises.

    The 4-level question is always asked; without a backend the read is
    ``unconfigured`` and the outcome fails closed (``enforce_backend_null``).
    The row is written when the recorder is on. *source* names the caller in
    the row and picks the telemetry caller tag.
    """
    recording = _audit_dir is not None
    decision = read_score4(content, caller=_CALLER_BY_SOURCE.get(source, DECISION_CALLER))
    outcome = resolve_enforce(decision, threshold_score4)
    if recording:
        _write_row(post_id, content, decision=decision, outcome=outcome, source=source)
    return RecordedReading(outcome, decision)


def _write_row(
    post_id: str,
    content: str,
    *,
    decision: dict[str, Any],
    outcome: EnforceOutcome,
    source: str,
) -> None:
    """``run_id`` / ``session_id`` are stamped by the shared writer. Never raises."""
    if _audit_dir is None:
        return
    try:
        record: dict[str, Any] = {
            "ts": now_iso("seconds"),
            "post_id": strip_to_printable(post_id, _POST_ID_MAX_CHARS),
            # The definition the question is asked under (RFC-0046); rows
            # written before the field existed were identity alone.
            "domain_source": DOMAIN_SOURCE_PRODUCTION,
            "source": source,
            **decision,
            **outcome.fields(),
            **b64_audit_fields("content", content, max_bytes=_MAX_POST_AUDIT_BYTES),
        }
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        append_jsonl_restricted(_audit_dir / f"{LOG_PREFIX}{date_str}.jsonl", record)
    except Exception as exc:
        logger.warning("relevance record not written (gate unaffected): %s", exc)
