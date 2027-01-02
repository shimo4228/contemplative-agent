"""Which peer posts already seeded a published self-post (ADR-0043 amendment, RFC-0087).

Seed selection shuffles the feed afresh every cycle, so without a memory a post
stays a candidate for as long as it stays in the feed, and several self-posts
get written from the same one. This module keeps the ids of the peer posts
behind each published self-post in ``logs/seed-memory.jsonl``; the pipeline
leaves an id out of the candidates for ``SEED_REUSE_DAYS`` after it was used.

One append-only file, two kinds of row (``event``, closed):

- ``seed_used``: ``seed_id`` was a seed of the published self-post ``post_id``.
  One row per seed, so the join is a plain field. This is the memory.
- ``all_candidates_used``: a post cycle was skipped because every one of its
  ``candidates`` was used inside the window. Nothing reads it back into a
  decision; it tells this skip apart from "nothing passed the relevance gate"
  without the application log (ADR-0075).

Rows carry ids, a count and closed codes only, never a post body, title or
author name. Reading and writing both fail soft: a fault is a WARNING and the
post cycle goes on with what could be read. Reader besides the pipeline: the
weekly census (``scripts/_census_registry.py``).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ...core._io import append_jsonl_restricted, now_iso, parse_aware_utc
from ...core.config import is_valid_id

logger = logging.getLogger(__name__)

# How long a used seed stays out of the candidates (owner decision 2027-01-02).
SEED_REUSE_DAYS = 14

EVENT_SEED_USED = "seed_used"
EVENT_ALL_CANDIDATES_USED = "all_candidates_used"
SEED_MEMORY_EVENTS: tuple[str, ...] = (EVENT_SEED_USED, EVENT_ALL_CANDIDATES_USED)


def _used_row(line: str) -> tuple[str, datetime] | None:
    """``(seed_id, used_at)`` of a ``seed_used`` row, None for another event.

    Raises ``ValueError`` on a line that is neither.
    """
    row = json.loads(line)
    if not isinstance(row, dict) or row.get("event") not in SEED_MEMORY_EVENTS:
        raise ValueError("not a seed-memory row")
    if row["event"] != EVENT_SEED_USED:
        return None
    seed_id, ts = row.get("seed_id"), row.get("ts")
    if not isinstance(seed_id, str) or not is_valid_id(seed_id) or not isinstance(ts, str):
        raise ValueError("seed_used row without a usable seed_id / ts")
    return seed_id, parse_aware_utc(ts)


class SeedMemory:
    """Reads and appends ``path``. Nothing here raises.

    The file is read on every call, not held in memory, so a self-post another
    session published in the meantime counts too.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        # Read faults already said: a broken file would otherwise repeat its
        # WARNING every post cycle of the session.
        self._warned: set[str] = set()

    def recent_ids(self, *, now: datetime | None = None) -> frozenset[str]:
        """Ids used as a seed in the last ``SEED_REUSE_DAYS`` days."""
        try:
            text = self._path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            self._warn_once("missing", "no file yet")
            return frozenset()
        except OSError as exc:
            self._warn_once("unreadable", type(exc).__name__)
            return frozenset()
        cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=SEED_REUSE_DAYS)
        recent: set[str] = set()
        malformed = 0
        for line in text.splitlines():
            if not line.strip():
                continue
            try:
                used = _used_row(line)
            except ValueError:  # JSONDecodeError included
                malformed += 1
                continue
            if used is not None and used[1] >= cutoff:
                recent.add(used[0])
        if malformed:
            self._warn_once("malformed", f"{malformed} line(s) skipped")
        return frozenset(recent)

    def record_used(self, post_id: str, seed_ids: Sequence[str]) -> None:
        """Remember the seeds of the self-post ``post_id``, just published."""
        usable = [s for s in seed_ids if is_valid_id(s)]
        if len(usable) < len(seed_ids):
            logger.warning(
                "seed memory: %d seed(s) of self-post %s have no usable id and are not remembered",
                len(seed_ids) - len(usable),
                post_id,
            )
        for seed_id in usable:
            self._append({"event": EVENT_SEED_USED, "post_id": post_id, "seed_id": seed_id})

    def record_all_used(self, candidates: int) -> None:
        """Record a post cycle skipped because all its candidates were used."""
        self._append({"event": EVENT_ALL_CANDIDATES_USED, "candidates": candidates})

    def _append(self, record: dict[str, Any]) -> None:
        try:
            append_jsonl_restricted(self._path, {"ts": now_iso("seconds"), **record})
        except Exception as exc:
            logger.warning(
                "seed memory: %s row not written (the post cycle is unaffected): %s",
                record["event"],
                exc,
            )

    def _warn_once(self, reason: str, detail: str) -> None:
        if reason in self._warned:
            return
        self._warned.add(reason)
        logger.warning(
            "seed memory %s (%s): post seeding goes on with the used seeds it could read",
            reason,
            detail,
        )
