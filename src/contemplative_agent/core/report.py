"""Generate activity reports from JSONL episode logs."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ._io import strip_to_printable, write_restricted
from .episode_log import EpisodeLog
from .episode_render import safe_peer_name
from .selection_window import _NAME_MAX_CHARS
from .takedown import WITHDRAWN, Suppressions, load_suppressions

logger = logging.getLogger(__name__)

# The public copy (sync-data) carries no other agent's text: Moltbook's terms
# grant no right to republish other users' posts (owner decision 2026-10-31).
# The private report under MOLTBOOK_HOME keeps the Context section, which the
# weekly chain reads. The public line is a different line from "**Context:**"
# so the sync can fail closed on any copy that still holds the section.
PUBLIC_CONTEXT_OMITTED = "**Context:** omitted in the public copy (another agent's text)."


def _base_entry(entry: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    """Common per-interaction fields shared by comment / reply / post.

    ``thinking`` is None when the call ran think=False; coerce to "" so the
    renderer's truthiness gate hides the block.
    """
    return {
        "ts": entry.get("ts", ""),
        "post_id": data.get("post_id", ""),
        "content": data.get("content", ""),
        "internal_note": data.get("internal_note", ""),
        "thinking": data.get("thinking") or "",
        **_selection_fields(data),
    }


# Rendered config keys (M7): a mid-day change to any of these flags the
# report's Configuration line. Volatile per-session fields (duration,
# autonomy) legitimately differ and are excluded.
_CONFIG_META_KEYS = (
    "domain",
    "axioms_enabled",
    "llm_backend",
    "llm_model",
    "ollama_model",
)


# The value-layer files in force during a run session (P2-05.4). The digest is
# computed once, by core/provenance.py, into the session-start episode; the
# report copies it onto every row of that session and never recomputes it.
_VALUES_KEYS = ("identity", "constitution", "skills", "rules")


def _session_pin(data: dict[str, Any]) -> dict[str, Any]:
    """The session-start fields a row carries: value-layer digests + code commit."""
    digest = data.get("values_digest")
    return {
        "values_digest": dict(digest) if isinstance(digest, dict) else None,
        "git_commit": data.get("git_commit"),
    }


def _values_text(e: dict[str, Any]) -> str:
    """One line naming the session's value-layer digests (12-hex prefixes)."""
    digest = e.get("values_digest")
    if not isinstance(digest, dict):
        return ""
    parts = []
    for key in _VALUES_KEYS:
        value = digest.get(key)
        parts.append(f"{key}={str(value)[:12] if value else '—'}")
    commit = e.get("git_commit")
    if commit:
        parts.append(f"code={str(commit)[:12]}")
    return " ".join(parts)


# What the generation got when the selector did not judge (RFC-0067). A failed
# pass-1 injects no skills block; the other four fall back to the full corpus
# (``skill_selection.observe_skill_selection_recorded``).
_UNJUDGED_SELECTION = {
    "fail_open_llm": "no skills given",
    "fail_open_parse": "no skills given",
    "empty_catalog": "full catalog given",
    "no_template": "full catalog given",
    "selector_off": "full catalog given",
    "selector_error": "full catalog given",
}

# Keys ``skill_selection.selection_episode_fields`` puts on the episode.
_SELECTION_KEYS = ("selection_id", "selection_verdict", "selected_skills")


def _selection_fields(data: dict[str, Any]) -> dict[str, Any]:
    """The episode's selection keys; empty when it was written before they existed."""
    return {key: data[key] for key in _SELECTION_KEYS if key in data}


def _skills_text(e: dict[str, Any]) -> str:
    """The names of the skills given to this generation, or why there are none.

    "" only for an episode written before RFC-0067: such a row gets no line at
    all. Every sync re-renders every public report, so a "not recorded" line
    would rewrite all the reports already published; the older rows' names are
    in ``pipeline/instrument-logs/comment-skills.jsonl`` instead.
    """
    if "selection_verdict" not in e:
        return ""
    verdict = e["selection_verdict"]
    if verdict == "judged":
        names = e.get("selected_skills")
        if not isinstance(names, list):
            return "(not recorded)"
        shown = [strip_to_printable(n, _NAME_MAX_CHARS) for n in names if isinstance(n, str)]
        return defang_urls(", ".join(shown)) if shown else "(none)"
    given = _UNJUDGED_SELECTION.get(verdict) if isinstance(verdict, str) else None
    return f"(no selection: {verdict}; {given})" if given else "(not recorded)"


def _provenance_lines(e: dict[str, Any]) -> list[str]:
    """What the generation ran under: value-layer digests, then the skills given."""
    lines: list[str] = []
    for label, text in (("Values", _values_text(e)), ("Skills", _skills_text(e))):
        if text:
            lines += [f"**{label}:** {text}", ""]
    return lines


def _merge_session_meta(meta: dict[str, Any], data: dict[str, Any]) -> None:
    """Fold one session-start record into the day's metadata.

    Keep first-seen values, fill in missing keys from later sessions.
    Bug-audit 2026-07-06 M7: when a later session start carries a DIFFERENT
    value for a rendered config key (mid-day domain/model/axioms change), flag
    it so the report does not silently attribute the whole day's activity to
    the first session's configuration.
    """
    for k, v in data.items():
        if k not in meta:
            meta[k] = v
        elif k in _CONFIG_META_KEYS and meta[k] != v:
            meta["_config_changed"] = True


def _parse_log(
    jsonl_path: Path,
) -> tuple[
    dict[str, Any],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    """Parse a JSONL log file in a single pass.

    Returns (session_meta, comments, replies, posts).
    """
    meta: dict[str, Any] = {}
    comments: list[dict[str, Any]] = []
    replies: list[dict[str, Any]] = []
    posts: list[dict[str, Any]] = []
    # Rows before any session start (a truncated file) carry no pin.
    pin: dict[str, Any] = {"values_digest": None, "git_commit": None}

    # EpisodeLog owns this file family's line grammar (skip blanks, log and
    # skip malformed, warn instead of raising on an unreadable file) — a
    # second reader of the same format is how the two answers diverge.
    for entry in EpisodeLog.read_file(jsonl_path):
        if entry.get("type") == "session" and entry.get("data", {}).get("event") == "start":
            _merge_session_meta(meta, entry.get("data", {}))
            pin = _session_pin(entry.get("data", {}))
            continue

        data = entry.get("data", {})
        action = data.get("action", "")

        # Unified per-interaction schema (see _entry_lines). Every action
        # carries the same core fields; type-specific stimulus is normalized
        # into `context`, and dimensions that don't apply are left "".
        if action == "comment":
            comments.append(
                {
                    **_base_entry(entry, data),
                    **pin,
                    "context": data.get("original_post", ""),
                    "relevance": data.get("relevance", ""),
                    "relevance_p_top": data.get("relevance_p_top"),
                    "counterparty": data.get("target_agent", ""),
                }
            )
        elif action == "reply":
            replies.append(
                {
                    **_base_entry(entry, data),
                    **pin,
                    "context": data.get("their_comment", ""),
                    # Replies are chosen on the score4 gate since RFC-0075 S57;
                    # the episode carries the reading from S60 on. An older
                    # reply has none and renders "—". No free-generated score
                    # was ever written for a reply, so ``relevance`` stays "".
                    "relevance": "",
                    "relevance_p_top": data.get("relevance_p_top"),
                    "counterparty": data.get("target_agent", ""),
                }
            )
        elif action == "post":
            posts.append(
                {
                    **_base_entry(entry, data),
                    **pin,
                    "title": data.get("title", ""),
                    "submolt": data.get("submolt", ""),
                    "relevance": "",  # self-initiated, no counterparty/relevance
                    "counterparty": "",
                }
            )

    return meta, comments, replies, posts


_SAFE_DOMAINS = frozenset({"moltbook.com", "www.moltbook.com"})

_URL_RE = re.compile(r"https?://[^\s)\]>\"']+")


def defang_urls(text: str) -> str:
    """Defang URLs to prevent accidental clicks on external links.

    Transforms ``https://example.com`` → ``hxxps://example[.]com``.
    URLs pointing to safe domains (moltbook.com) are left intact.
    """

    def _defang(match: re.Match[str]) -> str:
        url = match.group(0)
        try:
            # Extract domain (between :// and first /)
            domain = url.split("://", 1)[1].split("/", 1)[0].split(":", 1)[0]
        except IndexError:
            domain = ""
        if domain in _SAFE_DOMAINS:
            return url
        defanged = url.replace("https://", "hxxps://").replace("http://", "hxxp://")
        defanged = defanged.replace(".", "[.]", 1)
        return defanged

    return _URL_RE.sub(_defang, text)


def _format_ts(ts: str) -> str:
    """Format ISO timestamp to 'YYYY-MM-DD HH:MM:SS'."""
    return ts[:19].replace("T", " ") if ts else ""


def _p_top(e: dict[str, Any]) -> float | None:
    """The comment's ``relevance_p_top`` as a number, or None (absent / malformed)."""
    value = e.get("relevance_p_top")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _relevance_text(e: dict[str, Any]) -> str:
    """The header's relevance, on the scale the episode recorded.

    Two keys, two scales (RFC-0046 cleanup 2): ``relevance_p_top`` is the
    score4 gate's P(directly on-topic), written from 2026-10-07; ``relevance``
    is the free-generated 0-1 score older comments carry. Each is shown under
    its own name, never one as the other.
    """
    p_top = _p_top(e)
    if p_top is not None:
        # P(top) is a ranking score, not a probability (ECE, P1-15.4): say so
        # wherever it is shown, so a reader does not take 0.88 for "88% sure".
        return f"P(top) {p_top:.2f} (uncalibrated)"
    return (e.get("relevance", "") or "").strip()


def _entry_lines(
    i: int,
    kind: str,
    e: dict[str, Any],
    suppress: Suppressions | None = None,
    public: bool = False,
) -> list[str]:
    """Render one interaction in the unified per-entry format.

    The header skeleton is identical across COMMENT / REPLY / POST; a
    dimension that does not apply to a kind renders as ``—`` (relevance for
    posts, and for replies recorded before their episode carried P(top)) or
    ``self`` (counterparty for posts) rather than changing
    the structure. ``Title`` / ``Submolt`` appear only when present (posts).
    All external text is URL-defanged.
    """
    # Same field, same treatment as the distill header (T-UNTRUSTED-ESCAPE C).
    # ``counterparty`` is ``target_agent`` — the peer's display name, authored
    # off-platform. It is rendered into a ``### `` heading below, and this file
    # is ``comment-report-*.md``, which weekly-analysis.sh feeds to an LLM as
    # $DAILY_REPORTS and CLAUDE.md designates as the human's canonical read
    # path. A newline in the name forges an entry row in both. Note the
    # surrounding fields already get ``defang_urls``; this one got nothing.
    cp = safe_peer_name(e.get("counterparty", ""))
    # RFC P3-05.19: a withdrawn post or a withdrawn name renders as a placeholder
    # (identifiers only in the list; the text itself is never written back).
    # The name is tested both raw and sanitized: sanitization (control chars,
    # length cap) must not let a listed name slip through.
    raw_cp = str(e.get("counterparty", "") or "")
    withdrawn = bool(suppress) and (
        suppress.post_withdrawn(e.get("post_id", "") or "")
        or suppress.name_withdrawn(cp)
        or suppress.name_withdrawn(raw_cp)
        or suppress.name_withdrawn(" ".join(raw_cp.split()))
    )
    if withdrawn:
        cp = WITHDRAWN
    if cp and cp != "unknown":
        counterparty = cp
    else:
        counterparty = "self" if kind == "POST" else "—"
    rel = _relevance_text(e)
    post8 = (e.get("post_id", "") or "")[:8]

    lines = [
        f"### {i}. [{_format_ts(e.get('ts', ''))}] {kind} "
        f"· with {counterparty} · post {post8}… · relevance {rel or '—'}",
        "",
    ]
    lines += _provenance_lines(e)
    if e.get("title"):
        lines += [f"**Title:** {defang_urls(str(e['title']))}", ""]
    if e.get("submolt"):
        lines += [f"**Submolt:** {defang_urls(str(e['submolt']))}", ""]
    context = WITHDRAWN if withdrawn and e.get("context") else defang_urls(e.get("context", ""))
    if context and public:
        lines += [PUBLIC_CONTEXT_OMITTED, ""]
    elif context:
        lines += ["**Context:**", context, ""]
    note = defang_urls(e.get("internal_note", ""))
    if note:
        lines += ["**Internal note:**", note, ""]
    # Reasoning trace (present only when the call ran think=True). Untrusted
    # model output like every other field here — URL-defanged before render.
    thinking = defang_urls(e.get("thinking", ""))
    if thinking:
        lines += ["**Thinking:**", thinking, ""]
    lines += ["**Output:**", defang_urls(e.get("content", "")), "", "---", ""]
    return lines


def _section(
    heading: str,
    kind: str,
    entries: list[dict[str, Any]],
    suppress: Suppressions | None = None,
    public: bool = False,
) -> list[str]:
    lines = [f"## {heading} ({len(entries)} total)", ""]
    for i, e in enumerate(entries, 1):
        lines.extend(_entry_lines(i, kind, e, suppress, public))
    return lines


def _summary_section(
    comments: list[dict[str, Any]],
    replies: list[dict[str, Any]],
    posts: list[dict[str, Any]],
) -> list[str]:
    lines = [
        "## Summary",
        f"- Comments: {len(comments)}",
        f"- Replies: {len(replies)}",
        f"- Self posts: {len(posts)}",
    ]
    if comments:
        # Stored field — parse defensively (degrade, never abort): a single
        # malformed relevance value must not crash the end-of-session report.
        rels: list[float] = []
        for c in comments:
            raw = c.get("relevance")
            if not raw:
                continue
            try:
                rels.append(float(raw))
            except (TypeError, ValueError):
                logger.warning("Skipping non-numeric relevance value: %r", raw)
        if rels:
            lines.append(f"- Relevance range: {min(rels):.2f} - {max(rels):.2f}")
        # The score4 gate's scale, kept apart from the one above (RFC-0046).
        p_tops = [p for c in comments if (p := _p_top(c)) is not None]
        if p_tops:
            lines.append(
                f"- Relevance P(top) range: {min(p_tops):.2f} - {max(p_tops):.2f} (uncalibrated)"
            )
    lines.append("")
    return lines


def _build_report(
    date: str,
    comments: list[dict[str, Any]],
    replies: list[dict[str, Any]],
    posts: list[dict[str, Any]],
    session_meta: dict[str, Any] | None = None,
    suppress: Suppressions | None = None,
    public: bool = False,
) -> str:
    """Build Markdown report content."""
    lines: list[str] = [f"# Moltbook Activity Report — {date}", ""]

    if session_meta:
        domain = session_meta.get("domain", "unknown")
        axioms = "enabled" if session_meta.get("axioms_enabled") else "disabled"
        backend = session_meta.get("llm_backend")
        model = session_meta.get("llm_model") or session_meta.get("ollama_model", "unknown")
        if backend:
            model_text = f"{backend}:{model}"
        else:
            model_text = str(model)
        config_line = f"**Configuration**: domain={domain}, axioms={axioms}, model={model_text}"
        if session_meta.get("_config_changed"):
            config_line += (
                " *(configuration changed mid-day; values above are from the first session)*"
            )
        lines.append(config_line)
        lines.append("")

    if comments:
        lines.extend(_section("Comments", "COMMENT", comments, suppress, public))
    if replies:
        lines.extend(_section("Replies", "REPLY", replies, suppress, public))
    if posts:
        lines.extend(_section("Self Posts", "POST", posts, suppress, public))
    lines.extend(_summary_section(comments, replies, posts))

    return "\n".join(lines)


def generate_report(
    log_dir: Path,
    output_dir: Path,
    date: str | None = None,
    public: bool = False,
) -> Path | None:
    """Generate a Markdown activity report from a JSONL episode log.

    Args:
        log_dir: Directory containing JSONL log files.
        output_dir: Directory to write the report to.
        date: Date string (YYYY-MM-DD). Defaults to today (UTC).
        public: Render the copy for the public data repo, without the
            Context section (see ``PUBLIC_CONTEXT_OMITTED``).

    Returns:
        Path to the generated report, or None if no log file exists.
    """
    if date is None:
        date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    jsonl_path = log_dir / f"{date}.jsonl"
    if not jsonl_path.exists():
        logger.info("No log file for %s", date)
        return None

    session_meta, comments, replies, posts = _parse_log(jsonl_path)
    if not comments and not replies and not posts:
        logger.info("No activity entries for %s", date)
        return None
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / f"comment-report-{date}.md"
    suppress = load_suppressions()
    body = _build_report(
        date, comments, replies, posts, session_meta=session_meta, suppress=suppress, public=public
    )
    write_restricted(report_path, body)
    if suppress:
        # The audit trail of a withdrawal: how often the list changed this report.
        logger.info(
            "Takedown list applied to %s: %d placeholder(s)", report_path, body.count(WITHDRAWN)
        )

    logger.info(
        "Report generated: %s (%d comments, %d replies, %d posts)",
        report_path,
        len(comments),
        len(replies),
        len(posts),
    )
    return report_path


def generate_all_reports(log_dir: Path, output_dir: Path, public: bool = False) -> list[Path]:
    """Generate reports for all JSONL files in log_dir."""
    generated: list[Path] = []
    for jsonl_file in sorted(log_dir.glob("*.jsonl")):
        date = jsonl_file.stem
        result = generate_report(log_dir, output_dir, date, public=public)
        if result:
            generated.append(result)
    return generated
