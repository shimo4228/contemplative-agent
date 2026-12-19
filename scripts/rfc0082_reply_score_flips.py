#!/usr/bin/env python3
"""RFC-0082 S71: cross-session score4 flips among reply candidates (read-only).

stdlib only; run with ``python3 -I scripts/rfc0082_reply_score_flips.py``.
Reads self-written instrument logs, writes nothing, calls no model: only the
readings already recorded are used (no re-scoring). The b64 body fields are
never decoded; only ids, digests, scores and closed reason codes are read.

Inputs (``--logs``, default ``~/.config/moltbook/logs``):
- ``relevance-YYYY-MM-DD.jsonl`` rows with ``source == "reply"``. The writer is
  ``relevance_gate.enforce_and_record`` called from ``ReplyHandler._score``
  (``reply_handler.py``); the row's ``post_id`` holds the candidate's
  ``target_id`` and ``content_sha256`` the digest of the text read.
  ``decision_p_top`` is P(top).
- ``reply-order-YYYY-MM-DD.jsonl`` rows (writer ``reply_order.record_cycle``):
  ``comment_id`` (= ``target_id``), ``session_id``, ``p_top``, ``reason``.
Window: every row of a session that has a row at or after ``--start``
(default ``2026-11-28T03:12:50Z``, inside the first S60 scheduled session; the
session's earlier rows are kept because its memo reuses them) through the end
of ``--end-date`` (default the last closed UTC day, yesterday). Threshold: ``thresholds.relevance_score4`` of
``config/domain.json`` beside this script, unless ``--threshold`` is given.

How it counts:
- Bundle = (target_id, content_sha256): the session memo's key
  (``reply_key``, digest of the text) with ``target_id`` standing in for
  ``reply_key``, since neither log carries the reply key.
- Session boundary = the row's ``session_id``; a row without one falls back to
  the scheduled slot (UTC hour floored to 03 / 09 / 15 / 21). Both counts are
  printed.
- (a) bundles read in >= 2 sessions. (b) of those, bundles with a reading at or
  above the threshold in one session and a reading below it in another session.
  (c) range = max P(top) - min P(top) over all the bundle's readings: count,
  quartiles, five bands. (d) a reading of reply-order reasons for the flipped
  bundles. Because reply-order p_top equals the session's relevance reading, a
  flipped bundle always has a gate-closed session (reading < threshold) and a
  gate-open one (P(top) >= threshold, the gate did not close it); (d) reports
  the last reply-order reason of each session (``not_reached_*``, ``replied``,
  ``below_threshold``, ...), whether the first session was open, and whether
  any open session ended ``replied``.
- Side counts: rows without a key (excluded); same-session re-reads of a
  bundle (all readings kept for the range, the side test needs two different
  sessions); targets with more than one digest; digests under more than one
  target; reply-order p_top that disagrees with the session's relevance reading.
- Rows since the RFC-0082 repair: a P(top) reused across sessions writes no
  relevance row, and its reply-order row carries ``cached_judged_at``. Such rows
  show up under "p_top and no relevance reading in the same session", so a
  window reaching past the repair reads fewer sessions per bundle by design.
- ``--trace PREFIX`` prints every row whose target id starts with PREFIX, with
  ``file:line``.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_START = "2026-11-28T03:12:50+00:00"
BANDS: tuple[tuple[float, float], ...] = (
    (0.0, 0.05),
    (0.05, 0.1),
    (0.1, 0.2),
    (0.2, 0.3),
    (0.3, 1.01),
)
REPLIED = "replied"


@dataclass(frozen=True)
class Reading:
    where: str
    ts: datetime
    target: str
    sha: str
    p_top: float
    session: str


@dataclass(frozen=True)
class OrderRow:
    where: str
    ts: datetime
    target: str
    session: str
    p_top: float | None
    reason: str


def _parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _slot(ts: datetime) -> str:
    """Scheduled-slot fallback session label: UTC hour floored to 03/09/15/21."""
    shifted = ts - timedelta(hours=3)
    floored = shifted.replace(hour=shifted.hour - shifted.hour % 6, minute=0, second=0)
    return "slot-" + (floored + timedelta(hours=3)).strftime("%Y-%m-%dT%H")


def _days(start: datetime, end_date: str) -> list[str]:
    day = start.date()
    last = datetime.strptime(end_date, "%Y-%m-%d").date()
    out: list[str] = []
    while day <= last:
        out.append(day.isoformat())
        day += timedelta(days=1)
    return out


def _quartiles(values: list[float]) -> str:
    if not values:
        return "n=0"
    if len(values) == 1:
        return f"n=1 value={values[0]:.4f}"
    q1, q2, q3 = statistics.quantiles(values, n=4, method="inclusive")
    return (
        f"n={len(values)} min={min(values):.4f} q1={q1:.4f} median={q2:.4f} "
        f"q3={q3:.4f} max={max(values):.4f}"
    )


def _bands(values: list[float]) -> str:
    parts = []
    for lo, hi in BANDS:
        label = f"[{lo:.2f},{min(hi, 1.0):.2f}{']' if hi > 1 else ')'}"
        parts.append(f"{label}={sum(1 for v in values if lo <= v < hi)}")
    return " ".join(parts)


def _read(  # noqa: C901 - one linear pass per file kind
    logs: Path, start: datetime, end_date: str, counters: Counter[str]
) -> tuple[list[Reading], list[OrderRow], dict[str, int], set[float]]:
    readings: list[Reading] = []
    orders: list[OrderRow] = []
    files: dict[str, int] = {}
    thresholds_seen: set[float] = set()
    end = datetime.strptime(end_date, "%Y-%m-%d").replace(tzinfo=timezone.utc) + timedelta(days=1)
    floor = start.replace(hour=0, minute=0, second=0, microsecond=0)
    for day in _days(start, end_date):
        for prefix in ("relevance-", "reply-order-"):
            path = logs / f"{prefix}{day}.jsonl"
            if not path.exists():
                counters[f"missing_file:{path.name}"] += 1
                continue
            lines = 0
            with path.open(encoding="utf-8") as handle:
                for lineno, raw in enumerate(handle, 1):
                    lines += 1
                    try:
                        row = json.loads(raw)
                    except json.JSONDecodeError:
                        counters[f"{prefix}unparsable"] += 1
                        continue
                    ts_raw = row.get("ts")
                    if not isinstance(ts_raw, str):
                        counters[f"{prefix}no_ts"] += 1
                        continue
                    ts = _parse_ts(ts_raw)
                    if ts < floor or ts >= end:
                        continue
                    where = f"{path.name}:{lineno}"
                    session = row.get("session_id")
                    if not session:
                        counters[f"{prefix}session_fallback_slot"] += 1
                        session = _slot(ts)
                    if prefix == "relevance-":
                        if row.get("source") != "reply":
                            continue
                        if isinstance(row.get("enforce_threshold"), (int, float)):
                            thresholds_seen.add(float(row["enforce_threshold"]))
                        target, sha = row.get("post_id"), row.get("content_sha256")
                        p_top = row.get("decision_p_top")
                        if not target or not sha:
                            counters["relevance_reply_no_key"] += 1
                            continue
                        if not isinstance(p_top, (int, float)):
                            counters["relevance_reply_no_p_top"] += 1
                            continue
                        readings.append(
                            Reading(where, ts, str(target), str(sha), float(p_top), str(session))
                        )
                    else:
                        reason = str(row.get("reason"))
                        if isinstance(row.get("threshold"), (int, float)):
                            thresholds_seen.add(float(row["threshold"]))
                        target = row.get("comment_id")
                        if not target:
                            counters["reply_order_no_comment_id"] += 1
                            continue
                        p_raw = row.get("p_top")
                        p_val = float(p_raw) if isinstance(p_raw, (int, float)) else None
                        orders.append(OrderRow(where, ts, str(target), str(session), p_val, reason))
            files[path.name] = lines
    return readings, orders, files, thresholds_seen


def main() -> int:  # noqa: C901, PLR0912, PLR0915 - a flat report
    parser = argparse.ArgumentParser(
        description="RFC-0082 S71: cross-session score4 flips among reply candidates (read-only)."
    )
    parser.add_argument("--logs", type=Path, default=Path.home() / ".config/moltbook/logs")
    parser.add_argument("--start", default=DEFAULT_START)
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    parser.add_argument("--end-date", default=yesterday)
    parser.add_argument("--threshold", type=float, default=None)
    parser.add_argument("--trace", action="append", default=[])
    args = parser.parse_args()

    if args.threshold is None:
        domain = Path(__file__).resolve().parent.parent / "config" / "domain.json"
        threshold = float(
            json.loads(domain.read_text(encoding="utf-8"))["thresholds"]["relevance_score4"]
        )
        threshold_src = f"{domain.name} thresholds.relevance_score4"
    else:
        threshold, threshold_src = float(args.threshold), "--threshold"
    start = _parse_ts(args.start)
    counters: Counter[str] = Counter()
    readings, orders, files, thresholds_seen = _read(args.logs, start, args.end_date, counters)
    # The window opens at a session, not a second: a session with any row at or
    # after --start keeps its earlier rows too (its memo reuses them).
    opened = {r.session for r in readings if r.ts >= start} | {
        o.session for o in orders if o.ts >= start
    }
    counters["relevance_pre_start_kept_same_session"] = sum(
        1 for r in readings if r.ts < start and r.session in opened
    )
    counters["reply_order_pre_start_kept_same_session"] = sum(
        1 for o in orders if o.ts < start and o.session in opened
    )
    counters["relevance_pre_start_dropped"] = sum(
        1 for r in readings if r.ts < start and r.session not in opened
    )
    counters["reply_order_pre_start_dropped"] = sum(
        1 for o in orders if o.ts < start and o.session not in opened
    )
    readings = [r for r in readings if r.ts >= start or r.session in opened]
    orders = [o for o in orders if o.ts >= start or o.session in opened]
    counters["relevance_reply_rows"] = len(readings)
    counters["reply_order_rows"] = len(orders)
    for o in orders:
        counters[f"reply_order_reason:{o.reason}"] += 1

    print(
        f"window: sessions with a row at or after {start.isoformat()} "
        f"(their earlier rows kept) .. end of {args.end_date} (UTC)"
    )
    print(
        f"threshold: {threshold} ({threshold_src}); thresholds recorded in rows: {sorted(thresholds_seen)}"
    )
    print(f"files read: {len(files)}; lines: {sum(files.values())}")
    for name in sorted(files):
        print(f"  {name}: {files[name]}")
    print("counters:")
    for key in sorted(counters):
        print(f"  {key}: {counters[key]}")

    # Bundles and sessions.
    by_bundle: dict[tuple[str, str], list[Reading]] = defaultdict(list)
    for r in readings:
        by_bundle[(r.target, r.sha)].append(r)
    shas_by_target: dict[str, set[str]] = defaultdict(set)
    targets_by_sha: dict[str, set[str]] = defaultdict(set)
    for target, sha in by_bundle:
        shas_by_target[target].add(sha)
        targets_by_sha[sha].add(target)

    rereads = 0
    rereads_bundles = 0
    rereads_side_split = 0
    for rows in by_bundle.values():
        per_session = Counter(r.session for r in rows)
        extra = sum(n - 1 for n in per_session.values() if n > 1)
        if extra:
            rereads += extra
            rereads_bundles += 1
            for session in (s for s, n in per_session.items() if n > 1):
                sides = {r.p_top >= threshold for r in rows if r.session == session}
                if len(sides) == 2:
                    rereads_side_split += 1

    cross = {k: v for k, v in by_bundle.items() if len({r.session for r in v}) >= 2}
    flipped: dict[tuple[str, str], list[Reading]] = {}
    for key, rows in cross.items():
        above = {r.session for r in rows if r.p_top >= threshold}
        below = {r.session for r in rows if r.p_top < threshold}
        if any(a != b for a in above for b in below):
            flipped[key] = rows
    ranges_all = [max(r.p_top for r in v) - min(r.p_top for r in v) for v in cross.values()]
    ranges_flip = [max(r.p_top for r in v) - min(r.p_top for r in v) for v in flipped.values()]

    print("\nbundles (target_id x content_sha256):")
    print(f"  readings: {len(readings)}; bundles: {len(by_bundle)}; targets: {len(shas_by_target)}")
    sessions_per_bundle = Counter(len({r.session for r in v}) for v in by_bundle.values())
    print(f"  sessions per bundle: {dict(sorted(sessions_per_bundle.items()))}")
    print(f"  (a) bundles read in >= 2 sessions: {len(cross)}")
    share = len(flipped) / len(cross) if cross else 0.0
    print(f"  (b) of those, verdict flipped across sessions: {len(flipped)} ({share:.1%})")
    print(f"  (c) range, all (a): {_quartiles(ranges_all)}")
    print(f"      bands: {_bands(ranges_all)}")
    print(f"  (c) range, flipped (b): {_quartiles(ranges_flip)}")
    print(f"      bands: {_bands(ranges_flip)}")

    # Target-only key, as a check on the digest split.
    by_target_sessions: dict[str, list[Reading]] = defaultdict(list)
    for r in readings:
        by_target_sessions[r.target].append(r)
    cross_t = {t: v for t, v in by_target_sessions.items() if len({r.session for r in v}) >= 2}
    flip_t = 0
    for rows in cross_t.values():
        above = {r.session for r in rows if r.p_top >= threshold}
        below = {r.session for r in rows if r.p_top < threshold}
        if any(a != b for a in above for b in below):
            flip_t += 1
    print("\nkey assumptions:")
    print(
        f"  same-session re-reads of a bundle: {rereads} extra readings in {rereads_bundles} bundles; "
        f"sessions where a re-read crossed the threshold: {rereads_side_split}"
    )
    multi_sha = {t for t, s in shas_by_target.items() if len(s) > 1}
    print(f"  targets with > 1 digest: {len(multi_sha)}")
    multi_target = {s for s, t in targets_by_sha.items() if len(t) > 1}
    rows_multi_target = sum(len(v) for (t, s), v in by_bundle.items() if s in multi_target)
    print(
        f"  digests under > 1 target: {len(multi_target)} (readings in them: {rows_multi_target})"
    )
    print(f"  target-only key: targets read in >= 2 sessions {len(cross_t)}, flipped {flip_t}")

    # (d) reply-order destination.
    order_by: dict[tuple[str, str], list[OrderRow]] = defaultdict(list)
    for o in orders:
        order_by[(o.target, o.session)].append(o)
    reading_by: dict[tuple[str, str], list[float]] = defaultdict(list)
    for r in readings:
        reading_by[(r.target, r.session)].append(r.p_top)
    mismatch = 0
    unmatched = 0
    for o in orders:
        if o.p_top is None:
            continue
        got = reading_by.get((o.target, o.session))
        if got is None:
            unmatched += 1
        elif all(abs(o.p_top - p) > 1e-6 for p in got):
            mismatch += 1
    print(
        f"  reply-order rows with p_top: {sum(1 for o in orders if o.p_top is not None)}; "
        f"no relevance reading in the same session: {unmatched}; p_top differs from it: {mismatch}"
    )

    # (d) is a reading of reply-order reasons, not a second test of the flip:
    # reply-order p_top equals the session's relevance reading (checked above),
    # so a flipped bundle has, by construction, a session the gate closed
    # (reading < threshold) and a session it did not close. What (d) adds is
    # where the not-closed sessions ended: the reason on the session's last
    # reply-order row for the target.
    open_final = Counter[str]()  # last reason of each gate-open session
    closed_final = Counter[str]()  # last reason of each gate-closed session
    shape = Counter[str]()
    ambiguous = 0
    for (target, _sha), rows in flipped.items():
        if len(shas_by_target[target]) > 1:
            ambiguous += 1
        sessions = sorted(
            {r.session for r in rows}, key=lambda s: min(r.ts for r in rows if r.session == s)
        )
        open_reasons: list[str] = []
        first_open: bool | None = None
        for session in sessions:
            gate_open = any(r.p_top >= threshold for r in rows if r.session == session)
            if first_open is None:
                first_open = gate_open
            rows_o = sorted(
                order_by.get((target, session), []), key=lambda o: o.ts
            )  # stable: rows arrive in file order
            final = rows_o[-1].reason if rows_o else "no_reply_order_row"
            if gate_open:
                open_final[final] += 1
                open_reasons.append(final)
            else:
                closed_final[final] += 1
        shape["first_session_gate_open" if first_open else "first_session_gate_closed"] += 1
        if REPLIED in open_reasons:
            shape["some_open_session_replied"] += 1
        elif all(r.startswith("not_reached_") for r in open_reasons):
            shape["every_open_session_not_reached"] += 1
        else:
            shape["open_sessions_other_mix"] += 1
    print(
        "\n(d) flipped bundles, reply-order destination by reason (gate-open = P(top) >= threshold):"
    )
    print(f"  flipped bundles: {len(flipped)}")
    for key in sorted(shape):
        print(f"  {key}: {shape[key]}")
    print(f"  last reason of gate-open sessions: {dict(sorted(open_final.items()))}")
    print(f"  last reason of gate-closed sessions: {dict(sorted(closed_final.items()))}")
    print(f"  flipped bundles whose target has > 1 digest (join by target+session): {ambiguous}")

    for prefix in args.trace:
        print(f"\ntrace {prefix}:")
        for r in sorted((r for r in readings if r.target.startswith(prefix)), key=lambda r: r.ts):
            print(
                f"  relevance {r.where} {r.ts.isoformat()} session={r.session[:8]} "
                f"sha={r.sha[:8]} p_top={r.p_top}"
            )
        trace_orders = sorted(
            (o for o in orders if o.target.startswith(prefix)), key=lambda o: o.ts
        )
        for o in trace_orders:
            print(
                f"  reply-order {o.where} {o.ts.isoformat()} session={o.session[:8]} "
                f"p_top={o.p_top} reason={o.reason}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
