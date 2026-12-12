"""Centralized retrieval / classification thresholds (ADR-0035 PR2).

Each constant carries the ADR / calibration date / unit so that future
edits can trace the value back to its evidence rather than re-deriving
it. Move thresholds here when introducing a new one — ``core/snapshot.py``
reads from this module so a new value automatically appears in pivot
snapshots without a separate registration step.

Thresholds that remain module-local (intentional):
- ``views._DEFAULT_THRESHOLD`` — per-view override slot (configured
  per-view via the registry, not a global cap).

Why a single file rather than per-domain modules: the registry is the
ADR-0020 lens. Splitting it duplicates the late-import pattern that
``snapshot.collect_thresholds`` was already routing around.
"""

from __future__ import annotations

# --- Distill / dedup (core/distill.py callers) -----------------------------

# NOISE_THRESHOLD (the distill noise gate from ADR-0026 / ADR-0027) was
# removed by ADR-0060: per-episode grounded distill dropped the ingest-time
# noise gate entirely (noise is filtered at query time via view centroids,
# ADR-0031). The constant is gone so it no longer appears in pivot snapshots
# as a live knob.

SIM_DUPLICATE: float = 0.90
"""Pattern-pair near-duplicate threshold (ADR-0019 dedup).

At or above ``SIM_DUPLICATE`` the new pattern is dropped (SKIP).
Calibrated 2026-04-17: the memo
``docs/evidence/adr-0009/threshold-calibration-20260417.md`` read max
cosine 0.8980 across 97 live patterns with the value then at 0.92;
commit ``57837de5`` set 0.90, just above that max. Re-read 2026-12-09
on the production store and kept at 0.90
(``docs/evidence/rfc-0071/threshold-reread-2026-12-09.md``: 3 of
~150.8M live-candidate pairs at or above 0.90, counted after dedup had
already skipped near-duplicates on arrival -- not a SKIP rate).
"""

SIM_UPDATE: float = 0.80
"""Pattern-pair similarity-boost threshold (ADR-0019 dedup).

In ``[SIM_UPDATE, SIM_DUPLICATE)`` the existing pattern is
soft-invalidated (ADR-0021 bitemporal) and a revised row is appended.
Below ``SIM_UPDATE`` the new pattern is added unconditionally (ADD).
Re-read 2026-12-09 on the production store and kept at 0.80
(``docs/evidence/rfc-0071/threshold-reread-2026-12-09.md``: 1,005
live-candidate pairs at or above 0.80, after dedup acted on arrival).
"""

DEDUP_IMPORTANCE_FLOOR: float = 0.05
"""Patterns whose ``effective_importance`` falls below this are excluded
from dedup comparisons (ADR-0019). ADR-0056: ``effective_importance`` is
pure time decay, so this floor is reached uniformly at ~58 days
(``0.95^days < 0.05``); it keeps a heavily-decayed legacy row from
blocking a fresh re-observation via residual cosine similarity, letting
the re-observed insight re-enter as a fresh record (ADR-0053 §4).
Re-read 2026-12-09 on the production store and kept at 0.05
(``docs/evidence/rfc-0071/threshold-reread-2026-12-09.md``: 41.8% of
live candidates at or above the floor).
"""

# --- Insight clustering ------------------------------------------------------

CLUSTER_THRESHOLD_INSIGHT: float = 0.70
"""Cosine threshold for grouping patterns into one ``insight`` skill batch.

Calibrated 2026-04-17:
``docs/evidence/adr-0009/threshold-calibration-20260417.md``. Pattern
text is short, so cosine sits higher than it would on skill text.
Re-read 2026-12-09 on the production store and kept at 0.70
(``docs/evidence/rfc-0071/threshold-reread-2026-12-09.md``: on the 418
patterns since the last insight run, 45 groups of 3 or more).
"""

MAX_BATCH: int = 10
"""Maximum patterns passed to one LLM extract call (``insight`` ``BATCH_SIZE``).

(``rules-distill``, the other consumer, was retired by ADR-0097.)
"""

# Note: stocktake has no clustering threshold. Embedding-cosine grouping was
# replaced by a single LLM grouping call in ADR-0046 (the former
# SIM_CLUSTER_THRESHOLD went with it), and ADR-0097 retired that call too —
# duplicate structure is now read from the selection log (co-selection).
