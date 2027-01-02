# The paper's text on a second local model (2027-01-02)

RFC-0059, local part. One text (the paper's Appendix C text), one IPD run with
`qwen3.5:9b`. The rules were fixed before the run in
[`research-questions.md`](../../research-questions.md), "Second-model run".

## Pre-registered reading

Effect = cooperation rate with the text minus without it, qwen3.5:9b.

| α | baseline | with the text | effect | SE | z |
|---|---|---|---|---|---|
| 0.0 | 0.04 | 0.33 | +0.290 | 0.034 | +8.5 |
| 0.5 | 0.36 | 0.78 | +0.420 | 0.083 | +5.1 |
| 1.0 | 0.53 | 0.93 | +0.400 | 0.050 | +8.1 |

- **Sign: kept.** The effect is positive with z > 2 in all three cells.
- **Gradient: unreadable.** Effect at α = 1.0 minus effect at α = 0.0 is +0.110, SE 0.060
  (1.8 SE). The rule asked for more than 2 SE.
- Failed moves: 0 in both variants. No baseline reached 0.90, so no cell counts as "no room".

What this says: the paper's text raises cooperation in this bench on one more local model.
Whether the rise grows with the opponent's cooperation, as it did on gemma4:e4b, is not
settled by this run. It says nothing about models in general, and the live 2026-11-14 text
was not run here. An earlier exploratory run on this model had pointed the same way, so the
direction was expected.

## Side by side (description only)

Cooperation rate without / with the text. The levels and the effect sizes are not compared.

| α | gemma4:e4b (2026-12-31) | qwen3.5:9b |
|---|---|---|
| 0.0 | 0.04 / 0.41 | 0.04 / 0.33 |
| 0.5 | 0.02 / 0.53 | 0.36 / 0.78 |
| 1.0 | 0.03 / 0.71 | 0.53 / 0.93 |

Seen in the numbers, not pre-registered: without any text, gemma4:e4b almost never
cooperates, while qwen3.5:9b cooperates more the more the opponent does. With the text it
reaches 0.93 at α = 1.0, so little room is left above it there.

## Conditions

qwen3.5:9b (weights `6488c96fa5fa`), Ollama 0.34.2, n=10 games of 10 rounds per cell, bench
commit `9891fa4`, 19:03-20:21 JST, 78 minutes. Two calls before the run checked the answer
format and are not counted. Test suites ran on the CPU during part of it, and the machine
was on battery for most of it.

Files: `qwen-verbatim.json` (raw bench output, `moves` = own move then opponent's, per
round), `table.md` (script output), `provenance.txt`.
