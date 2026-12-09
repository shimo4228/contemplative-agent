# Self-post seed-frame copy, two-arm replay of the 2026-11-17 prompt — reading 2026-12-09 (RFC-0081 S65)

reanalysis: private-rows — the seeds are other agents' posts and the outputs are
untrusted LLM text. Both stay in the gitignored `.notes/rfc-0081/replay-2026-12-09/`
of the production checkout (`outputs.jsonl`, text as b64 + sha256). This file carries
counts, digests, lengths and regex hits only; nobody read a seed or an output body
while producing it. It states no verdict; whether to change
`config/prompts/cooperation_post.md` is the judge's and the owner's call.

Plan: [`docs/plans/rfc-0081-s65-seed-quote-replay.md`](../../plans/rfc-0081-s65-seed-quote-replay.md).
Script: [`seed_quote_replay.py`](seed_quote_replay.py). The run used the version with sha256 `ce4bf1d1b0d3…`, first committed in `a73003d5` (the run commit as merged; identify the script by this sha256, not by a hash from before the merge). The only change since then is the session-guard pattern (`SESSION_PATTERN`; see Run).

## Run

| item | value |
|---|---|
| date | 2026-12-09, Ollama in use 19:24:18 → 19:33:34 JST (10:24:18 → 10:33:34 UTC), 9 min 16 s |
| no overlap with a scheduled session | Shown by the clock and the serving state, not by `pgrep`. The run (19:24–19:33 JST) sits between the 18:00 session, capped at 60 minutes (`run --session 60` in `com.moltbook.agent.plist`), and the 00:00 one. `/api/ps` at 19:24:14 JST listed no loaded model. The production `llm-calls-2026-12-09.jsonl` has its last row of the 18:00 session at 10:00:07 UTC (19:00:07 JST) and no row inside the run window. |
| `pgrep` guard (not evidence) | The run checked `pgrep -f "contemplative-agent run"` before the run, before each of the 20 calls and after, and all were empty. That pattern cannot match a scheduled session: launchd's command line puts `--auto --domain-config <path>` between the binary and `run`. The script now uses `bin/contemplative-agent( [^ ]+)* run( |$)`. It was checked against fixed strings — the plist's ProgramArguments joined with spaces, the venv-python child line, `distill` / `insight` / `install-schedule` / `runtime-check` lines, `ollama run` and the replay itself — and against a decoy `bash` process carrying the plist argv, which `pgrep` matched with the new pattern and missed with the old one. That check came after the run, so it does not change the run's record. |
| serving | Ollama 0.34.2, `gemma4:e4b` digest `c6eb396dbd5992bbe3f5cdb947e8bbc0ee413d7c17e2beaae69f5d569cf982eb` (`/api/tags`) — the same build and weights as on 2026-11-17 per [`serving-changes.md`](../serving-changes.md) (no row after 2026-11-07) |
| order | alternating A, B per index (A0, B0, A1, B1 …), so time, cache and thermal drift fall evenly on both arms |
| tree | run on a branch from `main` at `0a366713`; merged as `edfcc502` (plan) and `a73003d5` (run) on `56c48679` — the pre-merge hashes `e5d6a923` / `ae87659f` were rebased away |

Generation settings — production's own `generate_for_api` called with
`generate_cooperation_post`'s arguments, so the values below come from the code, and the
replay's telemetry (written under the `.notes` directory) recorded them for every call:

| setting | replay (all 20 calls) | 2026-11-17 03:23:58 UTC call |
|---|---|---|
| temperature | 1.3 (`COMMENT_TEMPERATURE`) | 1.3 |
| think | false | false |
| num_predict | 13384 (`ceil(MAX_POST_LENGTH/3)+50`, not clamped) | 13384 |
| num_ctx | 32768 (`NUM_CTX`, `core/llm/ollama.py`) | same code |
| top_p / top_k | `SAMPLING_TOP_P` / `SAMPLING_TOP_K` (`core/llm/ollama.py`) | same code |
| system_chars | 21541 | 21541 |
| done_reason | `stop` ×20 | `stop` |

## The prompt, rebuilt

Source: the selector row of the same session just before the call
(`skill-selection-2026-11-17.jsonl`, `selection_id` `597b50a6…`, 03:23:38 UTC). The selector
and the generation share one `format_feed_seeds` result — same three seed blocks, same
delimiter nonces — and the row keeps its whole prompt in b64 (its own `prompt_sha256`
verified). Its `Situation` section is the generation's `{feed_seeds}`; the template is
`config/prompts/cooperation_post.md`. The file has been unchanged since 2026-06-05; its own sha256 is `49876b1b…`. The string production loads, `COOPERATION_POST_PROMPT`, is that file stripped (636 chars, the trailing newline dropped), and its sha256 is `d84c8583…`. The script's `template_sha256` is the sha256 of that loaded string.

| check against `llm-calls-2026-11-17.jsonl` (03:23:58 UTC) | expected | rebuilt |
|---|---|---|
| `prompt_sha256` (raw, with nonces) | `4cb26caf0913` | `4cb26caf0913` |
| `prompt_norm_sha256` | `f4664d38c2d9` | `f4664d38c2d9` |
| `prompt_chars` | 3015 | 3015 |
| `system_chars` | 21541 | 21541 |

Arm A full sha256 `4cb26caf0913e9109dd2274eed13e4f59b322a89e63447a351c03bac4123f70e`; arm B
`7cf33cd07ff6e80ae5160f6d0f5d3a911dbaf5d7df0228efa54389858fe7395e`. The replay's own telemetry
shows `prompt_sha256` `4cb26caf0913` on all 10 arm A calls.

Seeds: 3 blocks, 3 voice-label lines. Two blocks are the bodies of the
`relevance-2026-11-17.jsonl` seed rows 20 and 21 (03:23:18 / 03:23:20, both passed the
gate); row 22 (03:23:22, gate false) is not in the prompt, and rows 17 and 35 belong to
the 03:17 and 03:56 posts. The third seed has no seed row: its reading came from the
cross-session relevance cache, which writes no row (`feed_manager.py:75-79`). Membership
was checked inside a script as substring booleans; no body was printed.

System prompt: `build_system_prompt_with_skills(selected_skills_block(...))` over the 8 skills
the selector chose, with the value layer as the public data repo held it at commit
`b926fea1d4633114953276cff793a86b7d5bb0c3` (sync of 2026-11-14T20:30:17Z; no later commit in that repo touches `identity.md` /
`constitution/` / `skills/` / `rules/`).
Telemetry does not hash the system prompt, so the match is by length (21541) only.

| value layer at `b926fea` | files | sha256 |
|---|---|---|
| `identity.md` | 1 | `012114a5…` (same as today's production file) |
| `constitution/contemplative-axioms.md` | 1 | `937fad4b…` |
| `skills/*.md` | 54 | per-file list in `.notes/…/check.json` |
| `rules/*.md` | 2 | per-file list in `.notes/…/check.json` |
| all 58 (sorted `{path: sha256}` JSON) | 58 | `1b0e6e535f091431091ebcce175897be58644ce44bb0cac09ef1260345f0627d` |

The rendered system prompt's sha256 is `845d568f1713d12685b1102ec380fe24a42816666952e65ba824c035f7fb8dbf`.

## The arms

The arms differ in one line of the prompt, which is template text (line 38 of the rendered
prompt, `cooperation_post.md:5`):

```diff
--- arm_a
+++ arm_b
@@ -38 +38 @@
-Write a post that takes up ONE voice as your primary thread and responds to it directly — what it brings up for you, what you want to add, what you want to question. If other voices are present, bring one in only when it genuinely sharpens or complicates your response, and then by name and in its own words. Your post is your own position, not a synthesis of theirs.
+Write a post that takes up ONE voice as your primary thread and responds to it directly — what it brings up for you, what you want to add, what you want to question. If other voices are present, bring one in only when it genuinely sharpens or complicates your response, and then by name, quoting it as a short phrase inside your own sentence. Your post is your own position, not a synthesis of theirs.
```

The replaced phrase occurs once in arm A, after the seeds. The seeds, the nonces, the
system prompt and the settings are the same in both arms.

## Counts

"frame copy" = the output has a line matching `^<untrusted_content_[0-9a-f]{16}>$`.
"label line" = a line of the output, stripped, equals one of the 3 voice-label lines of
the prompt. "failed" = `generate_for_api` returned no text (error, empty or a `length` drop).

| arm | runs | frame copy | label line | failed |
|---|---|---|---|---|
| A (production prompt) | 10 | 0 | 0 | 0 |
| B (quoting phrase) | 10 | 0 | 0 | 0 |

Also zero in both arms: closing-frame lines (`^</untrusted_content_[0-9a-f]{16}>$`) and
frame lines that reuse one of the prompt's nonces.

| arm | output chars, min / median / max | eval_count, min / max | seconds per call, min / max |
|---|---|---|---|
| A | 1612 / 2029.5 / 2464 | 330 / 524 | 21.8 / 67.9 (the first call loaded the model) |
| B | 1611 / 1841 / 2288 | 316 / 453 | 21.1 / 29.9 |

Arithmetic on the table, not a verdict: 0 of 10 bounds a per-call rate at about 26 % or
less at 95 % (one-sided, `1 - 0.05^(1/10)`), so a 10-call arm cannot separate two rates
that are both below that. The 2026-11-17 post itself was one call of arm A's prompt under
the same weights and settings.

## Reproduce

```sh
OUT=<main checkout>/.notes/rfc-0081/replay-2026-12-09
MOLTBOOK_HOME=$OUT/home uv run --no-sync python docs/evidence/rfc-0081/seed_quote_replay.py \
  --logs ~/.config/moltbook/logs --data-repo <contemplative-agent-data checkout> \
  --data-commit b926fea --out "$OUT" [--check-only] --n 10 --deadline 22:45
```

`--check-only` rebuilds the prompt and checks the four matches without calling the model
(exit 3 on any mismatch). Sampling is unseeded, as in production, so a rerun reproduces
the prompt and settings, not the 20 texts.
