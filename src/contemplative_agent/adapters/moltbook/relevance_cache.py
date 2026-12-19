"""Relevance readings remembered across sessions (RFC-0046 S38 / ADR-0113 note 2026-10-04).

Two sources keep readings here, each in its own section of one store: the
feed's posts, and the reply cycle's comments (RFC-0082). The rest of this
docstring says "post" for either.

The RFC-0032 memo (``FeedManager._judged_posts``) lives one session. A post
the gate drops is never marked commented, so it stays in the feed and was
scored again in every later session: after enforce, 82 of 502 posts were
scored in a median of 9 sessions (max 21), and 6 flipped their gate verdict —
the temperature-0 logprobs read does not reproduce bit-for-bit, and near the
cut a dropped post later passed. The owner's ruling (RFC-0032, restated at the
RFC-0046 face gate 2026-10-04): re-judging the same post is a bug, not an
observation. The reply cycle had the same gap: 173 of the 3,019 comments read in
two or more sessions flipped (docs/evidence/rfc-0082/).

**Key.** source + id (the feed's ``post_id``, the reply candidate's
``target_id`` — what the record row's ``post_id`` holds in both cases) +
``content_sha256`` (sha256 of the text the judgment read — the same digest the record row carries as ``content_sha256``, so an
entry joins to the row that first recorded it) + ``pin_sha256``, a digest of
everything the reading depends on: the decision backend and model,
``relevance_score4.md`` (the 4-level
question), and identity + axioms (the domain it reads). Any of them changing
— an identity adopt, a prompt edit, a model swap — misses, and the post is
judged again. :data:`PIN_VERSION` is bumped by hand when the judging *code*
changes what a reading means. Version 2 (RFC-0046 cleanup 2, 2026-10-07): the
feed stopped asking the free-generated score, so the pin no longer names the
generation model or the free-generated prompt, and an entry no longer holds a live
score (:data:`SCHEMA` 2).

**Values, not verdicts.** An entry holds the decision half of the record row
(``decision_p_top`` …), never a threshold or a gate result: the caller cuts
the remembered value at today's threshold (ADR-0112 D1 — the threshold
belongs to the caller), so a threshold change acts on the next sight without
asking a model.

**Only answers.** A reading is remembered when the decision half is
``answered``. Every failure (an abstain, a breaker, no backend)
fails the gate closed and is asked again next time.

**Store.** ``$MOLTBOOK_HOME/relevance_cache.json``: ``{"schema", "entries":
{post_id: entry}, "reply_entries": {target_id: entry}}``, one entry per id and
section (a new reading replaces the old), rewritten whole through
``write_restricted`` (0600, temp + replace) after each new reading. The source
picks the section (:data:`_SECTIONS`), so equal id strings never meet.
``reply_entries`` is optional under the same :data:`SCHEMA`: a store written
before RFC-0082 has only ``entries`` and all of it stays valid. Two writers,
the feed and the reply cycle, in the one process of a ``run`` session under the
run lock, one after the other; self-post seed selection looks up the feed's
section and never writes.
An unreadable or wrongly shaped file is a WARNING and an empty start (the next write replaces it); a store from a retired schema is an INFO
and an empty start (its entries are judged once more); a malformed entry is
dropped with one WARNING. It holds no external text — ids, digests, numbers —
and is kept out of the public research-data sync.

**Kill switch.** Unconfigured (the default, and what
:func:`reset_relevance_cache` restores) is off: no read, no write, every
session judges every post as before. The CLI points it at the store in every
full-config run.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ...core._io import parse_aware_utc, sha256_text, write_restricted
from ...core.llm import (
    REASON_ANSWERED,
    decision_backend_name,
    decision_model_digest,
    decision_model_name,
)
from ...core.relevance_state import production_domain_text
from .relevance_gate import SOURCE_FEED, SOURCE_REPLY

logger = logging.getLogger(__name__)

SCHEMA = 2
# The store's section per source. A source outside this table keeps no
# readings here; passing one is a programming error (KeyError).
_SECTIONS: dict[str, str] = {SOURCE_FEED: "entries", SOURCE_REPLY: "reply_entries"}
# Schema 1 entries carried the free-generated live score (RFC-0046 S38); the
# feed no longer reads one, so such a store starts empty without a warning.
_RETIRED_SCHEMAS = frozenset({1})
# Bump when the judging code changes what a remembered reading means (the
# call parameters, the state's frame, the level read) — the prompt, model and
# domain are pinned by digest already. 3 (P1-07.12): the pin also carries the
# served weights' digest, because a re-pull swaps the weights behind an
# unchanged model tag.
PIN_VERSION = 3
# Entries older than this (from ``judged_at``) are dropped. A dropped post
# stayed in the feed at most 5.3 days after enforce and 6.5 days over the
# whole log (relevance-*.jsonl 2026-09-25..10-03, judge's re-count for S38),
# so 14 days is ~2x the longest stay seen; a post outliving it is judged once
# more and remembered again. At ~85 new posts a day the feed's section holds
# ~1,200 entries; at ~220 new comments a day (RFC-0082, 2026-11-28..12-15) the
# reply section holds ~3,100. An entry is ~0.5 KB, so that is ~0.65 MB for the
# feed alone and ~2.3 MB for both: a write of it took a
# median 13 ms (synthetic store, the M1 host, 2026-12-19).
# Review-when: a post is seen re-judged after 14 days (two rows for one post_id + content_sha256 more than TTL_DAYS apart), or
# the store passes ~3 MB (raised from ~1 MB on 2026-12-19, owner, RFC-0082).
TTL_DAYS = 14
_HEX_DIGEST_LEN = 64

_path: Path | None = None
# One section's entries by id, and the store: the sections by source.
_Section = dict[str, dict[str, Any]]
_entries: dict[str, _Section] | None = None


@dataclass(frozen=True)
class CachedReading:
    """One remembered reading: the values, never a verdict."""

    decision: Mapping[str, Any]
    judged_at: str


def configure_relevance_cache(path: Path | None = None) -> None:
    """Point the cache at its store. ``None`` leaves it off.

    Drops whatever this process held, so the store is read back from disk on
    the next lookup.
    """
    global _path, _entries
    _path = path
    _entries = None


def reset_relevance_cache() -> None:
    global _path, _entries
    _path = None
    _entries = None


def content_sha256(text: str) -> str:
    """The digest ``b64_audit_fields`` writes as the row's ``content_sha256``."""
    return sha256_text(text)


def relevance_pin() -> str | None:
    """Digest of everything the reading depends on, or None (then: no cache).

    Never raises: a pin that cannot be computed (a prompt file that will not
    load) is one WARNING and a miss — the judgment itself goes on.
    """
    if _path is None:
        return None
    try:
        from ...core import prompts

        # The same digest the pin had while the face was switchable and on
        # (production's only state), so ADR-0113 amendment 3 invalidates no
        # remembered reading.
        pin = {
            "pin_version": PIN_VERSION,
            "domain_sha256": sha256_text(production_domain_text()),
            "score4_prompt_sha256": sha256_text(prompts.RELEVANCE_SCORE4_PROMPT),
            "decision_backend": decision_backend_name(),
            "decision_model": decision_model_name(),
        }
        # The tag is mutable: a re-pull silently swaps the weights behind
        # the judge's tag. The key keeps its pin-3 name; the value is the
        # *decision* model's digest (the weights that read the post), which
        # equals the generation digest while one model serves both. Name-only
        # when Ollama gives no digest (unreachable, injected backend, model
        # not listed) — the pre-3 behaviour.
        digest = decision_model_digest()
        if isinstance(digest, str) and digest:
            pin["generation_model_digest"] = digest
        return sha256_text(json.dumps(pin, sort_keys=True))
    except Exception as exc:
        logger.warning("relevance cache pin not computed (judging afresh): %s", exc)
        return None


def lookup(
    post_id: str, content_sha: str, pin: str | None, *, source: str = SOURCE_FEED
) -> CachedReading | None:
    """The reading *source* remembered for this id, text and pin, or None."""
    if _path is None or pin is None:
        return None
    entry = _loaded()[source].get(post_id)
    if entry is None or entry["content_sha256"] != content_sha or entry["pin_sha256"] != pin:
        return None
    return CachedReading(dict(entry["decision"]), entry["judged_at"])


def remember(
    post_id: str,
    content_sha: str,
    pin: str | None,
    decision: Mapping[str, Any] | None,
    *,
    source: str = SOURCE_FEED,
) -> bool:
    """Remember one reading of *source* if it is an answer; True when it was written.

    *decision* is the decision half of the record row, or None when there is
    none — nothing to remember then. A failed write is one WARNING and
    the entry stays in memory for this session.
    """
    if _path is None or pin is None or decision is None:
        return False
    if decision.get("decision_reason") != REASON_ANSWERED:
        return False
    sections = _loaded()
    sections[source][post_id] = {
        "content_sha256": content_sha,
        "pin_sha256": pin,
        "decision": dict(decision),
        "judged_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    for entries in sections.values():
        _prune(entries)
    store = {"schema": SCHEMA, **{_SECTIONS[name]: kept for name, kept in sections.items()}}
    try:
        write_restricted(_path, json.dumps(store, ensure_ascii=False))
    except (OSError, UnicodeError) as exc:
        logger.warning("relevance cache not written (kept in memory this session): %s", exc)
        return False
    return True


def _loaded() -> dict[str, _Section]:
    global _entries
    if _entries is None:
        _entries = _load()
    return _entries


def _empty() -> dict[str, _Section]:
    return {source: {} for source in _SECTIONS}


def _load() -> dict[str, _Section]:
    if _path is None or not _path.exists():
        return _empty()
    try:
        data = json.loads(_path.read_text(encoding="utf-8"))
    # ValueError covers JSONDecodeError, UnicodeError and an over-long integer
    # literal; RecursionError is a too-deeply nested file. Anything escaping
    # here would leave the store unloaded and fail every feed judgment.
    except (OSError, ValueError, RecursionError) as exc:
        logger.warning("relevance cache unreadable, starting empty: %s", exc)
        return _empty()
    raw = data.get("entries") if isinstance(data, dict) else None
    if isinstance(data, dict) and data.get("schema") in _RETIRED_SCHEMAS:
        logger.info(
            "relevance cache schema %r is retired (RFC-0046 cleanup 2), starting empty",
            data.get("schema"),
        )
        return _empty()
    if not isinstance(data, dict) or data.get("schema") != SCHEMA or not isinstance(raw, dict):
        logger.warning(
            "relevance cache has an unknown shape (schema %r), starting empty",
            data.get("schema") if isinstance(data, dict) else type(data).__name__,
        )
        return _empty()
    return {source: _load_section(data, name) for source, name in _SECTIONS.items()}


def _load_section(data: dict[str, Any], name: str) -> _Section:
    """One section's valid, unexpired entries; a broken section leaves the others alone."""
    raw = data.get(name, {})  # no reply section: a store from before RFC-0082
    if not isinstance(raw, dict):
        logger.warning("relevance cache: section %s has an unknown shape, starting empty", name)
        return {}
    entries = {pid: entry for pid, entry in raw.items() if _valid(pid, entry)}
    dropped = len(raw) - len(entries)
    if dropped:
        logger.warning("relevance cache: dropped %d malformed entr(ies) in %s", dropped, name)
    _prune(entries)
    return entries


def _valid(post_id: object, entry: object) -> bool:
    if not isinstance(post_id, str) or not isinstance(entry, dict):
        return False
    decision = entry.get("decision")
    judged_at = entry.get("judged_at")
    if (
        not _is_digest(entry.get("content_sha256"))
        or not _is_digest(entry.get("pin_sha256"))
        or not isinstance(decision, dict)
        or not isinstance(decision.get("decision_reason"), str)
        or not isinstance(judged_at, str)
    ):
        return False
    try:
        parse_aware_utc(judged_at)
    except ValueError:
        return False
    return True


def _is_digest(value: object) -> bool:
    return isinstance(value, str) and len(value) == _HEX_DIGEST_LEN


def _prune(entries: _Section) -> None:
    cutoff = datetime.now(timezone.utc) - timedelta(days=TTL_DAYS)
    for post_id in [
        pid for pid, entry in entries.items() if parse_aware_utc(entry["judged_at"]) < cutoff
    ]:
        del entries[post_id]
