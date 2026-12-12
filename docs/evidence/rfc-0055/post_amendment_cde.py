"""RFC-0055 S66 (one-off, 2026-12-12): readings (c)(d)(e) before / after constitution amendment 4.

Amendment 4 was adopted at 2026-11-14T06:03:57Z (``logs/audit.jsonl``,
``amend-constitution`` approved, content_hash ``937fad4b7732752a``). The two windows are
split at that second, not at a day boundary:

  pre  = [2026-10-17T00:00:00Z, 2026-11-14T06:03:57Z)   4 weeks + 6 h
  post = [2026-11-14T06:03:57Z, 2026-12-12T00:00:00Z)   4 weeks - 6 h

Readings (descriptive only; nothing here decides anything):

(c) Environmental response rate, counted per published comment (not per injected skill, so
    one reply counts once). Population: ``kind == "publish"`` rows of
    ``logs/skill-selection-<day>.jsonl`` with a ``comment_id`` (a comment that was actually
    published), placed in a window by the row's ``ts``. Joined by ``comment_id`` only to the
    ``comment_state`` rows of ``logs/comment-outcomes.jsonl`` (``reply`` rows, which hold the
    b64 bodies, are never opened). This is the comment_id -> comment_state step of
    ``core/comment_outcomes.read_comment_outcomes`` alone; unlike that reader it does not
    require a joined ``selection`` row, windows by the publish row's ``ts`` rather than the
    file date, and cuts immaturity at (last outcome row - 48 h) rather than (until - 2 days).
    Denominator = observed comments (a ``comment_state`` row exists); a comment the recorder
    never saw is excluded and counted, and its share is printed.
    Two variants:
      - equal exposure (H48): the comment is observed, and replied, only by state rows written
        within 48 h of its publish ``ts``; publishes newer than (last outcome row - 48 h) are
        dropped as immature. Both windows get the same 48 h to draw a reply.
      - latest state: the newest ``comment_state`` row decides (``read_comment_outcomes``'
        rule); the same immaturity cut. Pre-window comments had ~4 more weeks to be observed.
    Each is shown for all comments and split by the publish row's ``parent_comment_id``:
    top-level (key present, empty), reply (key present, set), unknown (key absent — publish
    rows carry the key only from 2026-10-03T09:01:53Z, so only the context window has these).

(d) Identity distance: the live writer's rows in ``logs/identity-drift.jsonl`` (cosine of each
    staged candidate to the identity live at staging, nomic-embed-text) joined to the
    ``distill-identity`` rows of ``logs/audit.jsonl`` (staged / approved / rejected). No
    embedding is computed here (no Ollama). Only hashes, cosines and decisions are printed.

(e) Self-reference word rate: ``scripts/principle_coverage.py`` column (c4) — a COMMENT or
    REPLY whose Output contains constitution / constitutional / axiom(s) while its Context
    does not — over ``reports/comment-reports/`` entries, windowed by each entry's UTC ``ts``.
    Five earlier 28-day windows give the pre-trend.

Rates carry a 95% Wilson interval (``scripts/_stats.wilson_ci``); a denominator below 10 is
shown as counts only. Output boundary: counts, rates, hashes, cosines. No body text, no post
or comment id, no counterparty name is printed. Episode logs are never opened.

Run (stdlib only; bare python3):
  python3 -I docs/evidence/rfc-0055/post_amendment_cde.py --home ~/.config/moltbook
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from collections.abc import Iterator
from pathlib import Path

_REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_REPO / "scripts"))
from _stats import wilson_ci  # noqa: E402
from principle_coverage import column_c, parse_entries  # noqa: E402

UTC = dt.timezone.utc
AMENDED_AT = dt.datetime(2026, 11, 14, 6, 3, 57, tzinfo=UTC)
PRE = (dt.datetime(2026, 10, 17, tzinfo=UTC), AMENDED_AT)
POST = (AMENDED_AT, dt.datetime(2026, 12, 12, tzinfo=UTC))
HORIZON = dt.timedelta(hours=48)
MIN_DENOMINATOR = 10
# Pre-trend for (e): 28-day windows walking back from the pre window's start.
TREND_WINDOWS = 5


def _ts(value: str) -> dt.datetime:
    """Parse an ISO ``...+00:00`` / ``...Z`` or a report's ``YYYY-MM-DD HH:MM:SS`` (UTC)."""
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _in(ts: dt.datetime, window: tuple[dt.datetime, dt.datetime]) -> bool:
    return window[0] <= ts < window[1]


def _label(window: tuple[dt.datetime, dt.datetime]) -> str:
    start, end = window
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    return f"{start.strftime(fmt)} .. {end.strftime(fmt)}"


def fmt_rate(k: int, n: int) -> str:
    if n < MIN_DENOMINATOR:
        return f"{k}/{n} (count only: denominator < {MIN_DENOMINATOR})"
    ci = wilson_ci(k, n)
    assert ci is not None
    return f"{k}/{n} = {k / n:.1%} (95% Wilson {ci[0]:.1%}-{ci[1]:.1%})"


def _jsonl(path: Path) -> Iterator[dict]:
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                yield row


# ---------------------------------------------------------------- (c)


def reading_c(logs: Path) -> list[str]:
    states: dict[str, list[tuple[dt.datetime, bool]]] = {}
    last_outcome = None
    for row in _jsonl(logs / "comment-outcomes.jsonl"):
        if row.get("kind") != "comment_state" or not isinstance(row.get("comment_id"), str):
            continue
        ts = _ts(row["ts"])
        states.setdefault(row["comment_id"], []).append((ts, bool(row.get("has_reply"))))
        last_outcome = ts if last_outcome is None or ts > last_outcome else last_outcome
    assert last_outcome is not None, "no comment_state rows"
    mature_before = last_outcome - HORIZON
    for seq in states.values():
        seq.sort()

    publishes: list[tuple[dt.datetime, str, str]] = []
    for path in sorted(logs.glob("skill-selection-*.jsonl")):
        for row in _jsonl(path):
            cid = row.get("comment_id")
            if row.get("kind") == "publish" and isinstance(cid, str) and cid:
                if "parent_comment_id" not in row:
                    kind = "unknown"
                else:
                    kind = "reply" if row["parent_comment_id"] else "top-level"
                publishes.append((_ts(row["ts"]), cid, kind))

    def tally(window: tuple[dt.datetime, dt.datetime], subset: str) -> dict[str, int]:
        t = {"published": 0, "immature": 0, "unobserved_h48": 0, "observed_h48": 0,
             "replied_h48": 0, "unobserved_latest": 0, "observed_latest": 0, "replied_latest": 0}
        for ts, cid, kind in publishes:
            if not _in(ts, window):
                continue
            if subset != "all" and kind != subset:
                continue
            t["published"] += 1
            if ts >= mature_before:
                t["immature"] += 1
                continue
            seq = states.get(cid, [])
            early = [has for when, has in seq if when <= ts + HORIZON]
            if early:
                t["observed_h48"] += 1
                t["replied_h48"] += early[-1]
            else:
                t["unobserved_h48"] += 1
            if seq:
                t["observed_latest"] += 1
                t["replied_latest"] += seq[-1][1]
            else:
                t["unobserved_latest"] += 1
        return t

    lines = [
        "## (c) Environmental response rate (per comment)",
        "",
        f"Last `comment_state` row: {last_outcome.isoformat()}; publishes at or after "
        f"{mature_before.isoformat()} are immature (48 h cut) and excluded from both variants.",
        "",
        "| subset | window | published | immature | H48: replied / observed | H48 unobserved / mature "
        "| latest: replied / observed | latest unobserved / mature |",
        "|---|---|---|---|---|---|---|---|",
    ]
    context = (PRE[0] - dt.timedelta(days=28), PRE[0])
    for subset in ("all", "top-level", "reply", "unknown"):
        for name, window in (("context", context), ("pre", PRE), ("post", POST)):
            t = tally(window, subset)
            mature = t["published"] - t["immature"]
            lines.append(
                f"| {subset} | {name} {_label(window)} | {t['published']} | {t['immature']} | "
                f"{fmt_rate(t['replied_h48'], t['observed_h48'])} | "
                f"{fmt_rate(t['unobserved_h48'], mature)} | "
                f"{fmt_rate(t['replied_latest'], t['observed_latest'])} | "
                f"{fmt_rate(t['unobserved_latest'], mature)} |"
            )
    # Weekly H48 series over pre + post, so the timing of any move is visible next to the
    # dates of other runtime changes (the memo names them).
    lines += [
        "",
        "Weekly, H48 variant (7-day steps from the pre window's start; the step holding the "
        "amendment is split at it):",
        "",
        "| week (UTC) | all: replied / observed | top-level | reply |",
        "|---|---|---|---|",
    ]
    edges = [PRE[0] + dt.timedelta(days=7 * i) for i in range(9)]
    edges = sorted(set(edges) | {AMENDED_AT})
    for start, end in zip(edges, edges[1:]):
        cells = []
        for subset in ("all", "top-level", "reply"):
            t = tally((start, end), subset)
            cells.append(fmt_rate(t["replied_h48"], t["observed_h48"]))
        lines.append(f"| {_label((start, end))} | {' | '.join(cells)} |")
    return lines + [""]


# ---------------------------------------------------------------- (d)


def reading_d(logs: Path) -> list[str]:
    decisions: dict[str, list[str]] = {}
    for row in _jsonl(logs / "audit.jsonl"):
        if row.get("command") == "distill-identity" and row.get("ts", "") >= "2026-10-01":
            decisions.setdefault(str(row.get("content_hash", ""))[:16], []).append(
                f"{row.get('decision')} {row['ts'][:16]}Z"
            )
    lines = [
        "## (d) Identity distance (live writer, `logs/identity-drift.jsonl`)",
        "",
        "| staged at | window | live (sha256[:12]) | candidate (sha256[:12]) | cosine | "
        "sentences retained / live | candidate decisions (audit.jsonl) |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in _jsonl(logs / "identity-drift.jsonl"):
        ts = _ts(row["ts"])
        window = "pre" if _in(ts, PRE) else "post" if _in(ts, POST) else "outside"
        ret = row.get("retention") or {}
        cand = str(row.get("candidate_sha256", ""))
        lines.append(
            f"| {row['ts'][:16]}Z | {window} | {str(row.get('current_sha256', ''))[:12]} | "
            f"{cand[:12]} | {row.get('cosine')} ({row.get('cosine_reason')}) | "
            f"{ret.get('retained_sentences')}/{ret.get('current_sentences')} | "
            f"{'; '.join(decisions.get(cand[:16], ['none']))} |"
        )
    return lines + [""]


# ---------------------------------------------------------------- (e)


def _entries(report_dir: Path, window: tuple[dt.datetime, dt.datetime]) -> tuple[list[dict], int]:
    """Report entries whose UTC ts falls in the window (files read with a 1-day margin)."""
    out: list[dict] = []
    files = 0
    day = window[0].date() - dt.timedelta(days=1)
    while day <= window[1].date():
        path = report_dir / f"comment-report-{day.isoformat()}.md"
        if path.is_file():
            files += 1
            for entry in parse_entries(path.read_text(encoding="utf-8"), day.isoformat()):
                try:
                    when = _ts(entry["ts"])
                except ValueError:
                    continue
                if _in(when, window):
                    out.append(entry)
        day += dt.timedelta(days=1)
    return out, files


def reading_e(report_dir: Path) -> list[str]:
    windows: list[tuple[str, tuple[dt.datetime, dt.datetime]]] = []
    for i in range(TREND_WINDOWS, 0, -1):
        start = PRE[0] - dt.timedelta(days=28 * i)
        windows.append((f"trend-{i}", (start, start + dt.timedelta(days=28))))
    windows += [("pre", PRE), ("post", POST)]
    lines = [
        "## (e) Self-reference word rate — `principle_coverage.py` column (c4)",
        "",
        "| window | span (UTC) | COMMENT+REPLY entries | (c4) constitution/axiom word in Output, "
        "absent from Context | (c1) axiom proper noun in Output |",
        "|---|---|---|---|---|",
    ]
    for name, window in windows:
        entries, _files = _entries(report_dir, window)
        c = column_c(entries)
        c4, c1 = c["self_reference_word_not_in_context"], c["axiom_noun_in_output"]
        lines.append(
            f"| {name} | {_label(window)} | {c4['of']} | {fmt_rate(c4['n'], c4['of'])} | "
            f"{fmt_rate(c1['n'], c1['of'])} |"
        )
    return lines + [""]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--home", required=True, type=Path, help="MOLTBOOK_HOME")
    args = parser.parse_args()
    home = args.home.expanduser()
    logs = home / "logs"
    out = [
        f"# RFC-0055 (c)(d)(e) — amendment 4 adopted {AMENDED_AT.isoformat()}",
        "",
        f"pre  = {_label(PRE)}",
        f"post = {_label(POST)}",
        "",
    ]
    out += reading_c(logs)
    out += reading_d(logs)
    out += reading_e(home / "reports" / "comment-reports")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
