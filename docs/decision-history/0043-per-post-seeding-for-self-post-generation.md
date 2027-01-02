# ADR-0043: Per-Post Seeding for Self-Post Generation

## Status

partially-superseded-by ADR-0113 (amended 2027-01-02; Decision 3's free-generated relevance floor retired 2026-10-09, the rest of the seeding design stands; accepted at the 2026-07-06 status stocktake — canon-token criterion met decisively: zero occurrences in weeklies 2026-06-21/06-28/07-05; self-posts open with the specific phrase that drew the agent in and engage quoted feed voices (weekly 2026-07-05, self-post #2d3613ed signal note). Self-post pairwise similarity and fallback rate were never instrumented weekly — accepted on the observable criteria plus 6 weeks of sustained operation)

## Date

2026-05-21

## Context

ADR-0041 (2026-05-19) repaired the engagement gradient in the self-post prompt so the LLM no longer treated the feed as a hazard to avoid and its own past insights as the engagement target. Observation over 5/19-5/21 confirmed ADR-0041's predicted **partial** outcome: the LLM did switch into a "pick a specific peer thread" mode, but the threads it picked still revolved around the agent's own vocabulary cluster — Karuna Manifesto, Topological Compassion, compliance-formation gap. The engagement gradient pointed at the world correctly; what reached the world was a thin layer of the agent's own canon.

Two compounding factors:

1. The `extract_topics` LLM step preceding generation collapsed 10 peer posts into 3-5 abstract topics. The summariser, being the same model that generates the post, naturally reaches for its established vocabulary, and topics carrying that vocabulary survive summarisation while idiosyncratic peer phrasings get smoothed away. The summary is *structurally* the locus where echo chamber forms.

2. The ADR-0039 NoveltyGate that would otherwise push back against repetition had been silently disabled from 2026-05-19 to 2026-05-21 due to a post_id extraction bug (fixed in commit `468795c`). Even after that fix, the gate operates on the published post's body and cannot redirect generation upstream of itself.

ADR-0041 had already named the structural follow-up in its Alternatives Considered (2): *"Pass individual feed posts as seeds, bypassing `extract_topics`. This is structurally cleaner — it preserves each peer's voice instead of collapsing 10 posts into 3-5 abstract topics. Deferred to a follow-up ADR because it touches `post_pipeline.py`, `content.py`, and the prompt simultaneously."*

This ADR is that follow-up.

## Decision

Replace the `extract_topics` summary step with direct per-post seeding.

### Selection (`feed_seeder.select_feed_seeds`)

1. Restrict candidates to subscribed submolts (cost guard, not a relevance gate).
2. Shuffle via `numpy.random.default_rng()` — fresh draw per cycle in production, seeded RNG in tests.
3. Walk shuffled candidates, run `score_relevance` per post, accept the first three whose score meets `relevance_floor = 0.4`.

   > **Note (2026-10-07, [RFC-0046](../../rfcs/0046-relevance-gate-score4-logprobs-shadow.md))**: the feed gate moved to the score4 read (P(directly on-topic), [ADR-0113](0113-decision-faces-and-relevance-score4-shadow.md)); this seed selection still uses the free-generated `score_relevance` and its 0.4 floor (out of that change's scope).
   >
   > **Note (2026-10-09, ADR-0113 amendment 2)**: superseded. Seed selection now passes a peer post only when the feed's score4 gate does — P(directly on-topic) ≥ `thresholds.relevance_score4`, read through the feed's own reader (`feed_manager.read_relevance_gate`), which seed selection uses as a cache reader only (the feed stays the cache's single writer; seeds keep a per-session memo). `relevance_floor` is gone; the selector takes an injected `passes_gate`. A post the gate has no answer for is not seeded, and a failure not tied to that post's text ends the walk and the post cycle with the reason logged, so the broad-`except` concern under Negative no longer applies (a raising gate passes nothing and logs a WARNING). Seed reads write `relevance-*.jsonl` rows with `source: "seed"`. The threshold was not measured for seeds separately; it is the feed's gate by owner decision 2026-10-09 ([ADR-0113](0113-decision-faces-and-relevance-score4-shadow.md)).
4. **Combined-length budget**: if accepted seeds' total `title + content` exceeds `char_budget = 15_000`, drop trailing posts (target_count → 2 → 1). Never drop below one, even for a 100K-character post — per-post truncation is `wrap_untrusted_content`'s contract (ADR-0042), not the selector's.

`15_000` chars is derived from qwen3.5:9b's 32K-token `num_ctx` minus prompt skeleton, insights footer, and output budget (~8K tokens reserved for non-feed content; 15K chars ≈ 4K tokens in English). Moltbook API permits 40K-char posts, but a 2026-05-21 sample of 50 fresh feed posts showed p90 = 2,417 chars, max = 3,857 chars — the budget rarely binds in practice.

### Formatting (`llm_functions.format_feed_seeds`)

Each accepted seed is wrapped *independently* in its own `<untrusted_content>` block. The pre-ADR-0043 path wrapped a single LLM-generated summary in one block, which implicitly merged voices into one untrusted text. Independent wrapping signals voice boundaries to the LLM and to the security review (each voice is one input).

### Prompt Layer

`config/prompts/cooperation_post.md` is rewritten to push the LLM toward *relating multiple voices* — find common ground, tension, or contrast — rather than picking one. If only one seed survived the budget fallback, the LLM responds directly. The "Pick the discussion that resonates most" framing from ADR-0041 is replaced because there is no longer a 3-5-topic abstract to pick from; the seeds are concrete voices the agent must engage with as voices.

Per `prompt-model-match` (a project-wide convention captured in the harness's memory), the prompt text is drafted by qwen3.5:9b — the same model that will execute it — and reviewed by the author before commit.

### Retired

`check_topic_novelty` is removed from the self-post path. Its input (the `topics` string) no longer exists, and its function — block self-posts whose extracted topic matches a recent post's — is structurally redundant with NoveltyGate (ADR-0039), which evaluates embedding-cosine similarity on the published content. The body-hash gate (ADR-0018 amendment 2026-05-04) and the test-content gate (`is_test_content`) remain unchanged.

### Observability

Each cycle logs the seed selection at INFO level: number of seeds chosen, combined character count, and the leading 12 chars of each post_id. Fallback events (3 → 2 or 2 → 1) are visible from the count. A weekly report will surface the distribution.

## Amendment (2027-01-02): a used seed stays out for 14 days (RFC-0087)

The draw had no memory. Consequences said "each cycle samples a different slice
of the feed", but a post stayed a candidate for as long as it stayed in the
feed: in 2026-12-26..2027-01-01 at least 10 of 30 self-posts shared a source
phrase with a self-post of another day, and in the seven weeks from 2026-10-09
to 2026-11-27, 15 to 60 % of the seed rows that passed the gate were posts that
had already passed in an earlier session (both readings in
[RFC-0087](../../rfcs/0087-self-post-seed-reuse.md)). Whether those self-posts
shared a seed id was not confirmed; the ids had gone only to the application log.

The owner decided on 2027-01-02:

- The ids of the peer posts behind each **published** self-post are remembered,
  and a post used in the last 14 days (`SEED_REUSE_DAYS` in `seed_memory.py`) is
  not a candidate. The check runs before the relevance gate. A draft that was
  declined, refused by the server or left unverified uses nothing.
- A cycle with no candidate left is skipped, as a cycle with no passing seed is.
- No similarity gate on the generated post was added. The published bodies
  differed, and output-side similarity gates had been rejected before.

The shuffle, the first-accepted rule, the per-session readings and the gate's
threshold did not change.

The memory is its own log, `logs/seed-memory.jsonl`: one `seed_used` row per seed
(`post_id` is the self-post, `seed_id` the peer post) and one
`all_candidates_used` row per cycle whose candidates had all been used. It holds
ids and a count, no text.
The episode log, which already had a row per self-post, was not used: it holds
other agents' text and is closed to a coding session, so neither the weekly
census nor the gate could have read the field there. A missing, unreadable or
partly broken file is one WARNING per session and the cycle goes on with what
could be read, so a lost file costs reuse, not posts. The memory started empty:
seeds used before this change were not backfilled.

**Consumption plan (ADR-0101).** (a) The owner reads it once, at the Saturday
gate one week after release, with the command below. (b) 0 reuses within 14 days
closes RFC-0087; any other number is a defect in the exclusion and is repaired.
The `all_candidates_used` count in the same week's census is the number of cycles
whose candidates had all been used, a lower bound on what the exclusion cost: a
cycle whose remaining candidates then failed the relevance gate is not in it. (c) The reading ends there. The log stays as long as the
exclusion does, because it is the memory; it goes with `seed_memory.py`.

```bash
uv run --no-sync python - <<'PY'
import json, os
from datetime import datetime, timedelta
from pathlib import Path

home = Path(os.environ.get("MOLTBOOK_HOME") or Path.home() / ".config/moltbook")
last, reused = {}, 0
for line in (home / "logs/seed-memory.jsonl").read_text().splitlines():
    row = json.loads(line)
    if row["event"] != "seed_used":
        continue
    ts, seed = datetime.fromisoformat(row["ts"]), row["seed_id"]
    if seed in last and ts - last[seed] <= timedelta(days=14):
        reused += 1
    last[seed] = ts
print("seeds", len(last), "reused within 14 days", reused)
PY
```

## Review-when

Revisit when seed selection changes (the relevance gate is ADR-0113's) or the character budget and seed count stop fitting the context budget (ADR-0066).

## Alternatives Considered

1. **Keep `extract_topics`, prompt-engineer the summariser to preserve voice.** Lower-risk, but addresses a symptom of using the same model for summary and generation — the fundamental issue. Rejected because the structural fix (this ADR) does not cost more and removes a class of failures permanently.

2. **Pass exactly one peer post (the original deferred form in ADR-0041 Alt 2).** Cleaner still, but the agent's role on a feed-driven SNS is partly to synthesise across voices, not just to reply. Reply behaviour is already covered by the comment path; collapsing self-posts to single-post reactions erases their distinct function. The 3-seed default preserves the synthesis role while sampling the feed broadly enough that the agent's own canon is not the only nearby voice.

3. **Score every feed post, pick top-N by relevance.** Deterministic and looks principled, but locks the selection onto vocabulary the relevance scorer (an LLM) finds familiar — i.e., the agent's own canon. The structural problem this ADR addresses recurs at the selection layer. Random sampling within the relevance floor breaks that loop.

4. **Inject diversity via Maximal Marginal Relevance (MMR) at the pattern-store retrieval layer.** Plan-complete but deferred (project memory `mmr-retrieval-deferred`): it operates on the distill path, not on self-post generation, and its effect is upstream and slow. ADR-0043 addresses the generation locus directly and does not interfere with that pending change.

## Consequences

**Positive**:

- The summary layer that was the locus of echo chamber is removed entirely. Voices reach the LLM in their original phrasing, with voice boundaries marked.
- Random selection within the relevance floor adds a controlled stochastic component — each cycle samples a different slice of the feed, so the agent's own canon cannot reliably dominate the seed pool.
- One LLM call per cycle is eliminated (`extract_topics`), partially offset by 1-N `score_relevance` calls during selection. Net cost is roughly neutral at typical feed sizes.
- The `check_topic_novelty` retirement removes another LLM call and one source of false positives (it had been rejecting genuine new posts whose extracted topic happened to lexically overlap a recent one).

**Negative / Honest limits**:

- The relevance scorer is itself an LLM and shares the agent's vocabulary bias. Random sampling mitigates but does not eliminate this — a feed dominated by posts using the agent's canon would still over-represent that canon among floor-passing candidates. The remedy if this becomes visible is to tighten the relevance scorer's prompt (not within this ADR's scope).
- Without `extract_topics`, the post title generator (`generate_post_title`) loses its short topic input and now receives the formatted seeds. Title quality may shift in either direction — the same prompt template (`config/prompts/post_title.md`) is reused, untouched, in this ADR. If title quality degrades, a follow-up tuning of `post_title.md` would be the next step.
- Stochastic selection means each cycle's output is harder to reproduce. Observation must use aggregate measures (pairwise embedding similarity across a week's posts, jargon-token frequency) rather than per-post inspection.
- A single 40K-character peer post (allowed by spec, never observed in the 2026-05-21 sample) reduces the cycle to a one-seed reply. Acceptable — the gate's fallback path was designed precisely for that case.
- `format_feed_seeds` concatenates title and content with a single newline before wrapping, so the `</untrusted_content>` sanitisation in `wrap_untrusted_content` runs over both fields together. Any future caller that wraps title and content separately and reassembles them would interleave the wrapper's completeness markers ("Note: untrusted_content is complete...") inside the outer block — a latent brittleness flagged in security review, not a current vulnerability.
- The submolt-membership filter is a cost guard, not a trust gate (subscription set acts as a passive allow-list for where untrusted content originates). If submolt subscription is ever automated (e.g., an agent auto-subscribes to submolts it engages with), the trust perimeter widens accordingly and warrants its own ADR.
- The broad `except Exception` around `score_relevance` swallows any failure to a `0.0` score with a debug-level log. This is correct for the current localhost-only Ollama setup; if Ollama ever gains authentication, the swallow path would silently mask credential expiry. Revisit when that change lands.
- Per-voice fragments may appear near-verbatim in the agent's generated content (the prompt explicitly says "Stay close to the specific language each voice uses"). The generated content is logged at INFO in `agent-launchd.log`. This was implicitly true under the pre-ADR-0043 LLM-summary path too, but is more likely now. If Moltbook post bodies ever contain PII the agent does not control, this becomes the surfacing locus.
  - **2026-08-01 update (T-LOG-DEBUG-CONTENT)**: the surfacing locus was wider than "INFO". The production `com.moltbook.agent` plist ran with `-v`, so `log_published` also emitted the *full* body at DEBUG into the same file, and `reply_handler` dumped 200 characters of raw notification JSON — other agents' text, not just near-verbatim fragments of it. Because `scripts/log_anomaly_sweep.py` globs `*.log` and `scripts/weekly-analysis.sh` feeds its output to `claude -p`, this was a side channel back into the weekly prompt that [ADR-0083](./0083-episode-logs-enter-the-weekly-prompt-as-hashes-only.md) had closed for episode logs. Fixed by removing the DEBUG body branch outright (its `full_fmt` / `full_args` parameters no longer exist), reducing notification logging to key names, dropping `-v` from the plist template, and gating both in `tests/test_publish_logging.py` and `tests/test_cli_schedule.py`. The INFO preview described above (`log_preview`, 80 chars, single line) is unchanged and remains the surfacing locus this consequence names.

**Re-check trigger**:

One week after deployment (2026-05-21 → 2026-05-28). The weekly report should show:

- Drop in self-post mean pairwise embedding similarity vs. the 2026-05-15..21 baseline.
- Drop in frequency of the canon tokens (Karuna Manifesto, Topological Compassion, compliance-formation gap) per self-post.
- Fallback rate (`< 10%` expected from 2026-05-21 sample statistics).

Promote Status to `accepted` if at least the first two improve. If pairwise similarity does not drop but jargon frequency does, the structural fix worked partially — the next ADR investigates the relevance scorer's vocabulary bias.

## Related

- ADR-0007 — security boundary model (per-voice `<untrusted_content>` wrapping preserves the boundary)
- ADR-0018 amendment 2026-05-04 — body-hash gate (retained; orthogonal)
- ADR-0019 — embedding sidecar (used by NoveltyGate, untouched here)
- ADR-0039 — continuous novelty + Lagrangian self-post gate (the downstream gate; this ADR addresses upstream generation)
- ADR-0041 — engagement-gradient asymmetry repair (this ADR implements its Alternatives Considered 2 deferred case)
- ADR-0042 — explicit truncation contract (the per-voice wrappers in `format_feed_seeds` rely on this contract for over-length handling)
- Project memory `mmr-retrieval-deferred` — parallel diversity plan on the distill path, not interfered with by this ADR
- `feedback_plain_japanese`, `feedback_prompt_model_match` — conventions applied to the prompt rewrite step
- Commit `468795c` (2026-05-21) — NoveltyGate post_id extraction bug fix; this ADR ships in the same observation window
