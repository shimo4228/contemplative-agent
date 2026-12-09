"""One-shot re-read of the ADR-0009 threshold sweep on the current store (RFC-0071 P1-04.15).

Reproduces the readings of ``docs/evidence/adr-0009/threshold-sweep.py``
(2026-04-17) on a copy of the production store, which is now two files:
``knowledge.json`` (rows without vectors) and ``pattern-embeddings.sqlite``
(ADR-0108 sidecar, keyed by ``knowledge_store.pattern_id``). The earlier
script read ``p["embedding"]`` from ``knowledge.json`` and no longer runs.

Readings (same items as the 2026-04-17 sweep, plus the ones marked "added"):

1. effective_importance percentiles over the live candidates
   (+ added: how many pass ``DEDUP_IMPORTANCE_FLOOR``)
2. pairwise cosine percentiles over the upper triangle
   (+ added: nearest-neighbour cosine per candidate; the same counts over the
   pairs whose BOTH rows are at or above ``DEDUP_IMPORTANCE_FLOOR`` at run time,
   gated rows excluded. This is NOT the production dedup comparison set:
   ``distill._dedup_against_live_pool`` filters only the existing side, at the
   moment a fresh pattern (importance ~1) arrives, and its ``is_live`` pool
   keeps gated rows — so this reading is a lower bound on that set)
3. average-linkage cluster count and size distribution at
   {0.55, 0.60, 0.65, 0.70, 0.75}
   (+ added: size buckets around ``MIN_PATTERNS_REQUIRED``, batches and the
   tail demoted past ``MAX_BATCH``; the same sweep on the incremental window
   since the ``.last_insight`` marker and on the last 7 days)
4. candidate pair counts at cosine >= {0.75, 0.80, 0.85, 0.90, 0.92, 0.95}

The earlier script's section 5 (sample cluster texts) is not reproduced: the
reading memo carries counts, ids and hashes only.

Candidate filter — the same definitions, imported from ``src/``:
``is_live`` (now the bitemporal gate only, ADR-0051), ``gated`` is not true,
a vector exists in the sidecar under ``pattern_id`` with the dominant width.
``effective_importance`` is evaluated at run time (pure time decay, ADR-0056).

Clustering: the full live pool is too large for the production loop
(``clustering._merge_clusters`` scans the whole N x N matrix once per merge).
``merge_sweep`` runs the same Lance-Williams average-linkage update with a
cached per-row maximum and the same tie order (lowest row, then lowest
column — what the flat ``np.argmax`` picks), and snapshots the partition each
time the best remaining similarity first falls below a threshold. Average
linkage is monotone, so one pass down to the lowest threshold yields the
partition each threshold would have produced on its own. ``--check N`` runs
both implementations on N random candidates and fails on any difference.

Read-only. Point ``--home`` at a directory holding copies of the two files.

Run:
  uv run --no-sync python docs/evidence/rfc-0071/threshold_reread.py \
      --home <copy dir> --marker <iso> --asof <iso> --json <out.json>
  uv run --no-sync python docs/evidence/rfc-0071/threshold_reread.py \
      --home <copy dir> --check 1500
"""

from __future__ import annotations

import argparse
import json
import resource
import sqlite3
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from contemplative_agent.core._io import parse_aware_utc
from contemplative_agent.core.clustering import _merge_clusters
from contemplative_agent.core.insight import MIN_PATTERNS_REQUIRED
from contemplative_agent.core.knowledge_store import (
    effective_importance,
    is_live,
    parse_distilled,
    pattern_id,
)
from contemplative_agent.core.thresholds import (
    CLUSTER_THRESHOLD_INSIGHT,
    DEDUP_IMPORTANCE_FLOOR,
    MAX_BATCH,
    SIM_DUPLICATE,
    SIM_UPDATE,
)

CLUSTER_THRESHOLDS = (0.55, 0.60, 0.65, 0.70, 0.75)
PAIR_THRESHOLDS = (0.75, 0.80, 0.85, 0.90, 0.92, 0.95)
PCTS_IMPORTANCE = (10, 25, 50, 75, 90)
PCTS_COSINE = (50, 75, 90, 95, 99)
HIST_BINS = 200_000  # bin width 1e-5 over [-1, 1]
BLOCK_ROWS = 512


def load_candidates(home: Path) -> tuple[list[dict], np.ndarray, dict]:
    """Rows passing the live-candidate filter, their vectors, and corpus counts."""
    raw = json.loads((home / "knowledge.json").read_text(encoding="utf-8"))
    con = sqlite3.connect(f"file:{home / 'pattern-embeddings.sqlite'}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT pattern_id, dim, vector FROM pattern_embeddings").fetchall()
    finally:
        con.close()
    vectors: dict[str, np.ndarray] = {}
    widths: dict[int, int] = {}
    for pid, dim, blob in rows:
        vec = np.frombuffer(blob, dtype=np.float32)
        if int(dim) != int(vec.shape[0]):
            continue
        vectors[pid] = vec
        widths[int(dim)] = widths.get(int(dim), 0) + 1
    dominant = max(widths, key=lambda w: widths[w]) if widths else 0

    live = [p for p in raw if is_live(p)]
    ungated = [p for p in live if not p.get("gated")]
    cands: list[dict] = []
    vecs: list[np.ndarray] = []
    no_vector = 0
    for p in ungated:
        vec = vectors.get(pattern_id(p))
        if vec is None or int(vec.shape[0]) != dominant:
            no_vector += 1
            continue
        cands.append(p)
        vecs.append(vec)
    ids_all = {pattern_id(p) for p in raw}
    counts = {
        "rows_total": len(raw),
        "rows_gated": sum(1 for p in raw if p.get("gated")),
        "rows_live": len(live),
        "rows_live_ungated": len(ungated),
        "live_candidates_with_vector": len(cands),
        "live_ungated_without_vector": no_vector,
        "sidecar_rows": len(rows),
        "sidecar_widths": widths,
        "sidecar_orphans": len(set(vectors) - ids_all),
        "rows_without_vector": sum(1 for pid in ids_all if pid not in vectors),
    }
    matrix = np.vstack(vecs).astype(np.float32) if vecs else np.zeros((0, dominant), np.float32)
    return cands, matrix, counts


def unit_rows(matrix: np.ndarray) -> np.ndarray:
    """Row-normalised copy, the same arithmetic as ``clustering._cosine_matrix``."""
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return matrix / norms


def hist_percentile(hist: np.ndarray, total: int, q: float) -> float:
    """np.percentile's linear-rank position, read from the 1e-5-wide histogram."""
    rank = q / 100.0 * (total - 1)
    cum = np.cumsum(hist)
    b = int(np.searchsorted(cum, rank + 1, side="left"))
    return -1.0 + (b + 0.5) * (2.0 / HIST_BINS)


def pair_stats(unit: np.ndarray, above_floor: np.ndarray, sim_out: np.ndarray | None) -> dict:
    """Upper-triangle cosine distribution, pair counts and nearest neighbours, in row blocks.

    When ``sim_out`` is given, the float32 cosine block is written into it as
    float64 (what ``_merge_clusters`` does with ``similarity.astype``).

    ``above_floor`` marks candidates at or above ``DEDUP_IMPORTANCE_FLOOR`` at run
    time; the ``both_floor`` readings take pairs with both ends marked. That is
    not production's one-sided, arrival-time, gated-inclusive comparison set.
    """
    n = unit.shape[0]
    hist = np.zeros(HIST_BINS, dtype=np.int64)
    total = 0
    acc = 0.0
    vmax = -np.inf
    ge_all = dict.fromkeys(PAIR_THRESHOLDS, 0)
    ge_floor = dict.fromkeys(PAIR_THRESHOLDS, 0)
    floor_pairs = 0
    nn_all = np.full(n, -np.inf, dtype=np.float64)
    nn_floor = np.full(n, -np.inf, dtype=np.float64)
    cols = np.arange(n)
    for r0 in range(0, n, BLOCK_ROWS):
        r1 = min(n, r0 + BLOCK_ROWS)
        blk = unit[r0:r1] @ unit.T  # float32
        if sim_out is not None:
            sim_out[r0:r1] = blk
        rows = np.arange(r0, r1)[:, None]
        upper = cols[None, :] > rows
        vals = blk[upper]
        total += vals.size
        acc += float(vals.astype(np.float64).sum())
        if vals.size:
            vmax = max(vmax, float(vals.max()))
        idx = np.clip(
            ((vals.astype(np.float64) + 1.0) / 2.0 * HIST_BINS).astype(np.int64), 0, HIST_BINS - 1
        )
        hist += np.bincount(idx, minlength=HIST_BINS)
        floor_mask = upper & above_floor[r0:r1, None] & above_floor[None, :]
        svals = blk[floor_mask]
        floor_pairs += svals.size
        for t in PAIR_THRESHOLDS:
            ge_all[t] += int((vals >= t).sum())
            ge_floor[t] += int((svals >= t).sum())
        self_masked = blk.astype(np.float64)
        self_masked[np.arange(r1 - r0), np.arange(r0, r1)] = -np.inf
        nn_all[r0:r1] = self_masked.max(axis=1)
        self_masked[:, ~above_floor] = -np.inf
        nn_floor[r0:r1] = self_masked.max(axis=1)
    floor_nn = nn_floor[above_floor]
    return {
        "pairs": total,
        "percentiles": {f"P{q}": round(hist_percentile(hist, total, q), 4) for q in PCTS_COSINE},
        "max": round(vmax, 4),
        "mean": round(acc / total, 4) if total else None,
        "ge": {f"{t:.2f}": ge_all[t] for t in PAIR_THRESHOLDS},
        "both_floor_pairs": floor_pairs,
        "both_floor_ge": {f"{t:.2f}": ge_floor[t] for t in PAIR_THRESHOLDS},
        "nn_all": nn_summary(nn_all),
        "nn_both_floor": nn_summary(floor_nn),
    }


def nn_summary(nn: np.ndarray) -> dict:
    nn = nn[np.isfinite(nn)]
    if not nn.size:
        return {"n": 0}
    return {
        "n": int(nn.size),
        "percentiles": {f"P{q}": round(float(np.percentile(nn, q)), 4) for q in (10, 50, 90, 99)},
        "max": round(float(nn.max()), 4),
        "ge": {f"{t:.2f}": int((nn >= t).sum()) for t in (SIM_UPDATE, SIM_DUPLICATE)},
    }


def merge_sweep(sim: np.ndarray, thresholds: tuple[float, ...]) -> dict[float, list[list[int]]]:
    """Production average linkage with a cached row maximum; one pass, all thresholds.

    ``sim`` is float64 and is modified in place. The update lines are those of
    ``clustering._merge_clusters``; only the argmax is served from a cache.
    """
    n = sim.shape[0]
    np.fill_diagonal(sim, -np.inf)
    sizes = np.ones(n)
    members: list[list[int]] = [[i] for i in range(n)]
    rowmax = sim.max(axis=1)
    rowarg = sim.argmax(axis=1)
    pending = sorted(thresholds, reverse=True)
    out: dict[float, list[list[int]]] = {}
    while pending:
        i = int(np.argmax(rowmax))
        top = rowmax[i]
        while pending and not (np.isfinite(top) and top >= pending[0]):
            out[pending.pop(0)] = [list(m) for m in members if m]
        if not pending:
            break
        j = int(rowarg[i])
        ni, nj = sizes[i], sizes[j]
        merged_row = (ni * sim[i] + nj * sim[j]) / (ni + nj)
        sim[i, :] = merged_row
        sim[:, i] = merged_row
        sim[i, i] = -np.inf
        sim[j, :] = -np.inf
        sim[:, j] = -np.inf
        sizes[i] = ni + nj
        members[i].extend(members[j])
        members[j] = []
        # Cache upkeep: only columns i and j changed.
        rowmax[j] = -np.inf
        rowarg[j] = 0
        stale = np.nonzero((rowarg == i) | (rowarg == j))[0]
        col_i = sim[:, i]
        better = (col_i > rowmax) | ((col_i == rowmax) & (i < rowarg) & np.isfinite(col_i))
        rowmax[better] = col_i[better]
        rowarg[better] = i
        for k in list(stale) + [i]:
            rowmax[k] = sim[k].max()
            rowarg[k] = int(np.argmax(sim[k]))
    return out


def summarise(groups: list[list[int]]) -> dict:
    sizes = sorted((len(g) for g in groups), reverse=True)
    floor = MIN_PATTERNS_REQUIRED
    return {
        "clusters": len(sizes),
        "ge3": sum(1 for s in sizes if s >= 3),
        "ge5": sum(1 for s in sizes if s >= 5),
        "max": sizes[0] if sizes else 0,
        "members_below_3": sum(s for s in sizes if s < 3),
        "size_buckets": {
            "1": sum(1 for s in sizes if s == 1),
            "2": sum(1 for s in sizes if s == 2),
            "3": sum(1 for s in sizes if s == 3),
            "4": sum(1 for s in sizes if s == 4),
            "5-9": sum(1 for s in sizes if 5 <= s <= 9),
            "10+": sum(1 for s in sizes if s >= 10),
        },
        "batches_at_floor": sum(1 for s in sizes if s >= floor),
        "members_kept": sum(min(s, MAX_BATCH) for s in sizes if s >= floor),
        "members_demoted_past_max_batch": sum(s - MAX_BATCH for s in sizes if s > MAX_BATCH),
        "top10_sizes": sizes[:10],
    }


def window_sweep(cands: list[dict], unit: np.ndarray, start: datetime, end: datetime) -> dict:
    """Production ``_merge_clusters`` on the candidates distilled in [start, end)."""
    idx = []
    for k, p in enumerate(cands):
        dt = parse_distilled(p)
        if dt is not None and start <= dt < end:
            idx.append(k)
    res: dict = {"start": start.isoformat(), "end": end.isoformat(), "n": len(idx)}
    if len(idx) < 2:
        return res
    sub = unit[idx]
    sim = (sub @ sub.T).astype(np.float64)
    res["sweep"] = {f"{t:.2f}": summarise(_merge_clusters(sim, t)) for t in CLUSTER_THRESHOLDS}
    return res


def check_equivalence(unit: np.ndarray, n: int, seed: int = 20261209) -> int:
    rng = np.random.default_rng(seed)
    idx = np.sort(rng.choice(unit.shape[0], size=min(n, unit.shape[0]), replace=False))
    sub = unit[idx]
    sim32 = sub @ sub.T
    fast = merge_sweep(sim32.astype(np.float64), CLUSTER_THRESHOLDS)
    bad = 0
    for t in CLUSTER_THRESHOLDS:
        ref = _merge_clusters(sim32, t)
        a = sorted(sorted(g) for g in ref)
        b = sorted(sorted(g) for g in fast[t])
        same = a == b
        bad += not same
        sys.stdout.write(
            f"threshold {t:.2f}: production {len(a)} groups, merge_sweep {len(b)} groups, identical={same}\n"
        )
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--home", type=Path, required=True, help="directory holding the copied store")
    ap.add_argument(
        "--check", type=int, default=0, help="equivalence check on N random rows, then exit"
    )
    ap.add_argument(
        "--marker", help="ISO time of the .last_insight marker (incremental window start)"
    )
    ap.add_argument("--asof", help="ISO time the copy was taken (window end)")
    ap.add_argument("--json", type=Path, help="write the readings here")
    args = ap.parse_args()

    t0 = time.perf_counter()
    cands, matrix, counts = load_candidates(args.home)
    unit = unit_rows(matrix)
    if args.check:
        return check_equivalence(unit, args.check)

    out: dict = {
        "corpus": counts,
        "constants": {
            "SIM_DUPLICATE": SIM_DUPLICATE,
            "SIM_UPDATE": SIM_UPDATE,
            "DEDUP_IMPORTANCE_FLOOR": DEDUP_IMPORTANCE_FLOOR,
            "CLUSTER_THRESHOLD_INSIGHT": CLUSTER_THRESHOLD_INSIGHT,
            "MIN_PATTERNS_REQUIRED": MIN_PATTERNS_REQUIRED,
            "MAX_BATCH": MAX_BATCH,
        },
    }
    imps = np.array([effective_importance(p) for p in cands], dtype=np.float64)
    above_floor = imps >= DEDUP_IMPORTANCE_FLOOR
    out["effective_importance"] = {
        "percentiles": {f"P{q}": round(float(np.percentile(imps, q)), 4) for q in PCTS_IMPORTANCE},
        "min": round(float(imps.min()), 4),
        "max": round(float(imps.max()), 4),
        "at_or_above_floor": int(above_floor.sum()),
    }

    if args.asof:
        asof = parse_aware_utc(args.asof)
        windows = {"last_7_days": window_sweep(cands, unit, asof - timedelta(days=7), asof)}
        if args.marker:
            windows["since_last_insight"] = window_sweep(
                cands, unit, parse_aware_utc(args.marker), asof
            )
        out["windows"] = windows
    t1 = time.perf_counter()

    n = unit.shape[0]
    sim = np.empty((n, n), dtype=np.float64)
    out["pairs"] = pair_stats(unit, above_floor, sim)
    t2 = time.perf_counter()
    groups = merge_sweep(sim, CLUSTER_THRESHOLDS)
    del sim
    out["sweep_full_pool"] = {f"{t:.2f}": summarise(groups[t]) for t in CLUSTER_THRESHOLDS}
    t3 = time.perf_counter()

    out["timing_s"] = {
        "load_and_windows": round(t1 - t0, 1),
        "pairs": round(t2 - t1, 1),
        "sweep": round(t3 - t2, 1),
        "total": round(t3 - t0, 1),
    }
    out["peak_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss  # bytes on macOS
    text = json.dumps(out, indent=2, sort_keys=True)
    if args.json:
        args.json.write_text(text + "\n", encoding="utf-8")
    sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
