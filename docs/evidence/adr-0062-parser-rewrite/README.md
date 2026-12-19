# ADR-0062 parser evidence (6th-14th amendments)

Offline replay evidence for the deterministic parser in
`adapters/moltbook/verification_parse.py`: the 2026-07-07 rewrite (ADR-0062,
6th amendment), the 2026-07-09 grammar extension from the post-rewrite
failure round (7th amendment), the 2026-07-15 round-8 extension from the
post-round-7 failure round (8th amendment), the 2026-07-26 round-9
extension from the post-round-8 failure round (11th amendment), and the
2026-12-19 round-10 extension (14th amendment). The other amendments changed
the solver chain, the parser's structure or its records, not its grammar.

## Data source

`~/.config/moltbook/logs/verification-audit.jsonl` — the solver telemetry
introduced by ADR-0062's 2nd amendment. At rewrite time: 620 records / 601
unique challenges (2026-06-28..07-06); at the 7th amendment: 816 records /
792 unique challenges (..07-09); at the 8th amendment: 1310 records / 1272
unique challenges (..07-14); at the 11th: 2315 records / 2236 unique
challenges (..07-26); at the 14th: 13,296 records / 12,490 unique challenges
(..12-19). The corpus itself is NOT committed here (it keeps
growing locally); only the labels are.

Because the corpus is live traffic, a failing gate gets worse on its own: the
11th amendment's backlog measured 7 wrong at 2149 unique on 07-25 and 9 at
2236 on 07-26.

## Files

| File | Role |
|---|---|
| `replay_parser.py` | Replays `code_parse_challenge()` over every unique challenge in the local audit log. Pure code — no LLM, no network. Exit 0 only when the hard gate passes. |
| `differential_replay.py` | Replays the frozen `verification_parse_baseline.py` and the current parser over every distinct challenge text and requires them to agree, abstains included. For a refactor it must report zero mismatches; for a grammar change run it FIRST, and the mismatch list is the movement set you are claiming. |
| `verification_parse_baseline.py` | Frozen parser snapshot, refreshed at each grammar amendment so the next refactor has a "previous behaviour" to diff against. |
| `manual_labels.json` | Ground truth for challenges the server never accepted (base64 challenge + answer, hand-solved or twin-confirmed against an accepted same-shape challenge). A null answer marks a known-unresolvable challenge (excused from the gate, reported separately). Server-accepted records carry their own positive truth; server-REJECTED answers are negative truth handled by the harness itself. |

## Result (2026-12-19, 14th amendment)

```
unique challenges : 12490
parsed            : 10631 (coverage 85.1%)  # round-9 parser on same corpus: 81.1%
abstained         : 1859
correct vs truth  : 10564                   # round-9 parser: 9979
WRONG vs truth    : 0                       # hard gate: PASS
known-unresolvable: 67
```

Round-9 parser replayed on the SAME 12490-challenge corpus (13,296 records):
10124 parsed (81.1%), 2366 abstained, 9979 correct, **WRONG 137**, 8 excused.
`differential_replay.py` against that parser moved 615 challenges: 526
abstains became correct answers, 60 wrongs became answers the server has not
rejected, 24 wrongs became abstains, and 5 abstains became the natural reading
of a challenge the server had rejected (null labels). No correct answer moved.
Two reviews then narrowed the new rules; that moved one challenge, an abstain
that became the accepted answer (`4781b0ac`, 345.00), and the sentences they
found are in `tests/test_verification.py`.

"Correct" counts 148 labels written in this round. They are hand-solved, and
135 of them are known only as "not the answer the server rejected"; the other
13 were never answered. 435 of the 526 new correct answers are confirmed by the
server's own acceptance of that challenge.

One label was withdrawn, so the arithmetic is 9979 + 586 - 1: `453e7b97…`
("forty + seven ... increases by seven") was labeled 54.00 by hand on
2026-07-07, and the server had rejected 54.00 on 2026-06-30. It is null now.

### The reissued types with no accepted answer

Records since 2026-12-11T21:06Z (429, of which 58 are these six):

| Challenge | Records | Class | Rejected | Now | Ground |
|---|---|---|---|---|---|
| `138f6ebeb3d3` | 16 | a | 72.00 | 28.00 | "grabs away twenty two" subtracts; twins `931a4976` 20.00 and `c8e49e23` 16.00 accepted |
| `cd67b7c18182` | 13 | a | 34.00 | 64.00 | "each ... two lobsters push together"; twins `7abc2767` 92.00 and `76862427` 48.00 accepted |
| `95c35ed597ff` | 10 | a | 47.00 | 462.00 | "fourteen lobsters pulling together"; twin `5c174325` 448.00 accepted |
| `9d798b136dbf` | 2 | a | 16.00 | 24.00 | rate times time under "how far"; twin `3440fa0d` 24.00 accepted |
| `80fda566e313` | 9 | b | 54.00 | abstain | "twenty two one": 53 or 55 remain |
| `181d786e349f` | 8 | c | 161.00 | null label | "twenty three * ... seven, what is the product" has one reading; 188 accepted challenges compute 23 * 7 |

Four types (41 records) now get an answer the server has not yet judged; two
types (17 records) stay unanswered. Only `181d786e` is among the 137 wrongs:
on the other five the round-9 parser already abstained, and their rejected
answers came from the LLM path.

### Every wrong of the round-9 parser

(a) Grammar misreadings, fixed — 60. The equation behind each new answer is in
its `manual_labels.json` entry:

`0b5e3b12` 161.00 → 30.00, `0d686bcd` 84.00 → 60.00, `0fedd164` 624.00 →
78.00, `152d737f` 15.00 → 28.00, `15dc156d` 26.00 → 18.00, `1cfd2f6b` 57.00 →
47.00, `25401ec8` 27.00 → 50.00, `2a5280ce` 17.00 → 30.00, `2f0b6ace` 43.00 →
42.00, `2f640e9e` 8.00 → 128.00, `37290f27` 17.00 → 47.00, `38323028` 1200.00
→ 70.00, `386c3fb3` 24.00 → 16.00, `38da03df` 60.00 → 63.00, `393c97dc` 106.00
→ 105.00, `3aef7b7a` 175.00 → 32.00, `3f959581` 35.00 → 96.00, `3fae8ce5`
25.00 → 28.00, `4295f1e1` 102.00 → 100.00, `45dd842c` 54.00 → 59.00,
`5596715c` 46.00 → 48.00, `5a0c24e4` 30.00 → 16.00, `5a7925ab` 2116.00 →
92.00, `6b78d8c2` 26.00 → 18.00, `6e5b6727` 7.00 → 70.00, `703f9a69` 420.00 →
47.00, `76011df8` 120.00 → 34.00, `764aefbe` 76.00 → 75.00, `7be9e870` 13.00 →
16.00, `7e87e031` 42.00 → 80.00, `82dbaf7f` 27.00 → 92.00, `86a44232` 16.00 →
46.00, `88c73f18` 52.00 → 32.00, `8fe0b684` 17.00 → 30.00, `94eafd40` 42.00 →
32.00, `95f108c8` 25.00 → 28.00, `9b76c16b` 175.00 → 18.00, `9bba2ee6` 30.00 →
60.00, `a3d36284` 26.00 → 18.00, `a7549eca` 15.00 → 28.00, `ab832438` 1088.00
→ 544.00, `ae49713e` 15.00 → 18.00, `b1fbc7bb` 46.00 → 42.00, `b5659124` 27.00
→ 72.00, `b64342a7` 20.00 → 64.00, `bf26eb1b` 76.00 → 75.00, `c11c77ed` 5.00 →
6.00, `c28e90eb` 17.00 → 30.00, `c4daf0f7` 40.00 → 30.00, `c5ef7db1` 49.00 →
39.00, `c66cba2b` 35.00 → 27.00, `ccba2ca9` 28.00 → 75.00, `ced4179c` 575.00 →
48.00, `d2b366e0` 30.00 → 161.00, `e5642bfc` 5.00 → 6.00, `e6fcdc3e` 29.00 →
154.00, `ec136ed8` 36.00 → 128.00, `ed4dedd2` 115.00 → 28.00, `f4403fb6` 60.00
→ 64.00, `ff990682` 27.00 → 30.00

(b) No single reading left, so the parser abstains — 24, plus the reissued
`80fda566`, which it already left unanswered. A lost half of a number counts
here: what it was is a guess.

| Challenge | Rejected | Why no answer |
|---|---|---|
| `0ef96284` | 322.00 | the cue sits behind a `+` ("their + total"), and "cem s" matches no unit |
| `166e07d8` | 8.00 | "thirty two" kept only its "two"; the tens half is gone |
| `17091122` | 16.00 | "another slows by seven ... together": 23 - 7 was rejected, 23 + 7 contradicts the verb |
| `2244e9b0` | 57.00 | "accelerate by twenty five + seven" restates the first quantity |
| `2e335044` | 28.00 | "thretythree" kept only its "three" |
| `430b9f9a` | 33.00 | "+ five water pressure adds five" says one five twice, or two fives |
| `47c7825a` | 50.00 | "increases by twenty three plus four" restates the first quantity |
| `4d770a2c` | 17.00 | "s hirt ry five" kept only its "five" |
| `540de42e` | 60.00 | the question restates both operands |
| `65f4d645` | 47.00 | 45 + force reduces by eight, no question cue: 37, or a third quantity |
| `6d87ed4a` | 34.00 | "gains two fold": a sum verb against a product word |
| `74b0ecd4` | 25.00 | "twenty twhere" lost its unit half |
| `7ce17d25` | 44.00 | "thirty yexesix" lost its unit half |
| `80fda566` | 54.00 | "twenty two one": 53 or 55 remain (reissued type) |
| `a19e5772` | 37.00 | asks for a force-mass ratio; grams do not add to newtons |
| `a5ae6140` | 108.00 | "five *" opens the sentence and belongs to no phrase |
| `b3a443b4` | 1150.00 | "o fifteneutons": fifteen or fifty, and the parser read the fifty |
| `c271fc0f` | 25.00 | "tweny grhe" lost its unit half |
| `cce9f8a7` | 4.00 | "thhriity" matches no number word; only its "two" was left |
| `d56b2940` | 60.00 | "twenty thwe" lost its unit half: two or three |
| `d83283d5` | 120.00 | "thirt y wo" lost its unit half |
| `e3c02e74` | 30.00 | asks for an impulse, which a sum is not |
| `e7373e88` | 38.00 | "thwretyy five" kept only its "five" |
| `ed10a5e3` | 27.00 | "five point five" lost the p of "point" |
| `f1231f30` | 12.00 | "twenty fivour": four or five |

(c) The server rejected the natural reading — 53 of the 137, the 5 newly
read ones, and `453e7b97`. Each null label names the accepted twin and the
number of accepted challenges with the identical computation. `1f5daf5e` and
`453e7b97` have no twin: they are the only two submitted chains of the form
"X + Y, increases by Y", both folds were rejected, and no three-operand chain
was ever accepted.

`002bfb45`, `020df271`, `07e017e8`, `10b250a5`, `13a0d234`, `1459f37d`,
`181d786e`, `1f5daf5e`, `292c6f81`, `353209bb`, `3e065fb6`, `41dd36ed`,
`453e7b97`, `4f3b7f9c`, `581afed7`, `6609f331`, `6b4cec9e`, `6b4f7421`,
`6b6c82be`, `6be0afeb`, `6d59aff5`, `6f1d1e99`, `741c8dc2`, `75647fb3`,
`75d7e7ac`, `7b788ac9`, `88956f14`, `8b397f6d`, `8dc45c84`, `8ec6df8c`,
`92bb1a85`, `99f0c05c`, `9cee1cd5`, `9d8d8ab9`, `9e8b2779`, `a8e59fcc`,
`b070305e`, `b10fc1cf`, `b190bf1d`, `b20ba406`, `b4ff098a`, `b7057200`,
`b97855c4`, `bdeda750`, `c192dfa8`, `c75699e7`, `c8f39cd2`, `cba74063`,
`cdae8381`, `d245432a`, `d48031ed`, `d5e36c05`, `d96647aa`, `dc31b81d`,
`df8faac8`, `ee424c28`, `f0d5aa17`, `f42ff1b4`, `f531723b`

## Result (2026-07-26, 11th amendment)

```
unique challenges : 2236
parsed            : 1836 (coverage 82.1%)  # round-8 parser on same corpus: 82.4%
abstained         : 400
correct vs truth  : 1828
WRONG vs truth    : 0                      # hard gate: PASS
known-unresolvable: 8
```

Round-8 parser replayed on the SAME 2236-challenge corpus: 1842 parsed
(82.4%), 394 abstained, 1828 correct, **WRONG 9** against the label set as it
stood before this amendment (with the three new null labels in place the same
parser scores WRONG 6 and 3 excused — the labels are what moved those three,
not the grammar). Six were grammar and all six are now abstains — a
`total`-cued subtract chain that the "combined"-only guard let through, two
three-operand chains stepped over by a clause `and`, a `*` sitting inside a
unit phrase, and two tens+unit compounds whose mangled half vanished below
the fuzzy tiers ("treee" → "tre"; "trween" → "trwen", two edits from
everything). The other three were server anomalies and became null labels.

Correct is unchanged at 1828: this round bought precision only, and the whole
price is the 0.3-point coverage drop. That is the intended direction — a
wrong parse submits a wrong answer to the platform, an abstain just hands the
challenge to the LLM chain.

## Result (2026-07-15, 8th amendment)

```
unique challenges : 1272
parsed            : 1050 (coverage 82.5%)  # round-7 parser on same corpus: 82.4%
abstained         : 222
correct vs truth  : 1045
WRONG vs truth    : 0                      # hard gate: PASS
known-unresolvable: 5
```

Round-7 parser replayed on the SAME 1272-challenge corpus: 1048 parsed
(82.4%), **WRONG 5** — the five live code_parse wrongs of 2026-07-10..14
(silently dropped near-miss number words "thyree"/"qthreee", the unhandled
decimal "five point five", a double-counted prose restatement, and the
transposed marker "duoubbles"). Round 8 eliminates all five (poison /
compose / collapse / transposition-fuzzy) with a net coverage gain: the
near-miss poisoning costs a few abstains, more than repaid by the new
decimal and transposed-marker readings.

## Result (2026-07-09, 7th amendment)

```
unique challenges : 792
parsed            : 659 (coverage 83.2%)   # 6th amendment: 82.9% on 601
abstained         : 133
correct vs truth  : 654
WRONG vs truth    : 0                      # hard gate: PASS
known-unresolvable: 5
```

6th-amendment result (2026-07-07, 601 challenges): coverage 58% → 82.9%
(498 parsed, all correct), hard gate PASS. Live baseline before the rewrite
(same corpus window, old parser + LLM chain): overall wrong rate 11.3%
(70/620 records), of which `code_parse` itself submitted 4 wrong answers
(invisible misspelled number words: "fife"/"twenny"/"thrirty").

## Label caveats

- Known-unresolvable (null-answer labels): 67, of which the 14th amendment
  added 59 (listed above). The first 8: the server rejected the
  arithmetically forced or only-natural answer (`678acba8…` 27.00 = 23+4,
  `95f581b1…` 18.00 = 23-5, `a6be3443…` 36.00 = 32+4 with a literal `+`,
  `8379af3e…` 37.00 = 32+5, and from the 11th amendment `03861657…`
  40.00 = 33+7, `6661823a…` 5.00 = 20-15, `cb59e684…` 23.00 = 35-12), or
  contradicts its own accepted twins (`b22c4bed…` "accelerates by four":
  27.00 rejected while "accelerates by five/seven" = add is accepted
  throughout). 0.36% of the corpus at the 11th amendment, 0.54% at the 14th.
- The three 11th-amendment entries are twin-confirmed, not merely
  arithmetic: `03861657…` against `06b428962fef92f5` ("lobsters claws exert
  thirty five newtons and the other claw exerts twelve … total" = 47.00
  accepted, which also settles that a plural "claws" does not double the
  first operand), `6661823a…` and `cb59e684…` against `d06a5d4a3beab3f1`
  ("drag reduces speed by seven … what is the new speed" = 16.00 = 23-7
  accepted). Watch the shape distribution: four of the eight are now the
  same "X and Y, total force" additive form, which looks more like a
  server-side pattern than random flake.
- `d415b4b7…`: "two times as much … total?" — labeled 60.00 by elimination
  (the historical llm_reason submission 90.00 = 30+30×2 was rejected).

## Reproduce

```bash
# Grammar change: run this FIRST, and check the mismatch list is exactly the
# challenges you meant to move. It exits non-zero on any difference by
# design — for a grammar amendment that is the report, not a failure.
uv run python docs/evidence/adr-0062-parser-rewrite/differential_replay.py

# Then the ground-truth gate. Exit 0 only on zero wrong AND zero unlabeled.
uv run python docs/evidence/adr-0062-parser-rewrite/replay_parser.py
```

Anything printed under "parsed but unlabeled" must be hand-verified into
`manual_labels.json` before the gate can pass — hand-solved from the decoded
text, or twin-confirmed against a server-accepted same-shape challenge.
