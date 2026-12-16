"""Content templates and generation for Moltbook posts."""

from __future__ import annotations

import logging
from dataclasses import replace

from ...core.llm import (
    FRAME_STRIP_EMPTY,
    GenerationOutput,
    record_frame_lines_stripped,
    strip_frame_lines,
)
from ...core.memory import content_hash
from .llm_functions import generate_comment, generate_cooperation_post

logger = logging.getLogger(__name__)


def _strip_frame_lines(text: str) -> str | None:
    """The self-post body with whole frame-delimiter lines dropped (RFC-0081).

    Runs on the generation as it comes back from ``generate_for_api`` — after
    ``sanitize_output``'s ``MAX_POST_LENGTH`` slice, which lives in the shared
    generation path — and before the in-session dedup check, so every hash and
    every later stage of the self-post (novelty gate, POST, ``mark_posted``,
    episode) sees one body. A count of 1 or more is written to
    ``injection-detect-*.jsonl``; a body left with nothing but whitespace is
    not published (``None``), and the row and the WARNING say why.
    """
    stripped = strip_frame_lines(text)
    if not stripped.removed:
        return text
    body_empty = not stripped.text.strip()
    record_frame_lines_stripped("self_post", stripped.removed, body_empty=body_empty)
    if body_empty:
        logger.warning(
            "Self-post not published: reason=%s lines_removed=%d",
            FRAME_STRIP_EMPTY,
            stripped.removed,
        )
        return None
    logger.info("Self-post: reason=frame_lines_stripped lines_removed=%d", stripped.removed)
    return stripped.text


class ContentManager:
    """Manages content generation and deduplication."""

    def __init__(self) -> None:
        self._posted_hashes: set[str] = set()
        self._comment_count = 0
        self._post_count = 0

    @property
    def comment_to_post_ratio(self) -> float:
        if self._post_count == 0:
            return float(self._comment_count)
        return self._comment_count / self._post_count

    def is_duplicate(self, content: str) -> bool:
        """Read-only dedup check. Does NOT record the hash.

        Recording is deferred to ``mark_posted`` on the confirmed-and-posted
        success path, so a comment/post that is rejected by the approval gate or
        fails to publish does not poison the in-session cache and silently drop a
        legitimate same-session retry of the same text.
        """
        return content_hash(content) in self._posted_hashes

    def mark_posted(self, content: str) -> None:
        """Record content as posted, so a later identical text is deduped."""
        self._posted_hashes.add(content_hash(content))

    def create_comment(self, post_text: str, *, think: bool = False) -> GenerationOutput:
        """Generate a (deduped) comment, surfacing the reasoning trace.

        Returns a :class:`GenerationOutput`: ``.text`` is None on
        failure/duplicate (the caller's existing None-check still holds),
        ``.thinking`` carries the trace when ``think=True`` so the caller can
        persist it to the comment episode.
        """
        out = generate_comment(post_text, think=think)
        if out.text is None:
            return out
        if self.is_duplicate(out.text):
            logger.info("Duplicate comment skipped")
            return GenerationOutput(text=None)
        self._comment_count += 1
        return out

    def create_cooperation_post(
        self,
        feed_seeds: list[dict],
        *,
        own_agent_name: str = "",
        think: bool = False,
    ) -> GenerationOutput:
        """Generate a (deduped) self-post; see :meth:`create_comment`.

        ``own_agent_name`` only reaches the seed voice labels (RFC-0018);
        this manager holds no session state of its own.
        """
        out = generate_cooperation_post(feed_seeds, own_agent_name=own_agent_name, think=think)
        if out.text is None:
            return out
        body = _strip_frame_lines(out.text)
        if body is None:
            return GenerationOutput(text=None)
        if self.is_duplicate(body):
            logger.info("Duplicate cooperation post skipped")
            return GenerationOutput(text=None)
        self._post_count += 1
        return replace(out, text=body)
