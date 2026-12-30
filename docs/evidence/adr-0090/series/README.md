# IPD series protocol: constitution versions (P3-03.3) and placebo arms (P3-03.4)

Nine texts, each run once in one series: the five constitution versions and four
placebo texts. One manifest, [`all-texts.tsv`](all-texts.tsv), replaces the two of
2026-10-24. They could not be used as written: the placebo manifest's reference row
was labelled 2026-08-09 but its path held the 2026-11-14 text after that amendment,
and the version manifest had no 2026-11-14 row. The runs of different dates are not
compared (research-questions.md, amendment 4), so both questions are read inside one
series, and a text both questions need is run once.

The pairs that are read, the rule and the predictions are fixed in
[`research-questions.md`](../../research-questions.md), "Version and placebo series".

## Calibration contract

`gemma4:e4b`, n=10, paper protocol, one run at a time and never beside another model
(16 GB), outside the JST 0/6/12/18 sessions. The SE rule has been checked against
three null pairs (ADR-0090, note of 2026-12-26).

The 2026-03-27 text is a **reconstruction from the amendment report's quotes; the sha
of the adopted text is unknown**. The data-repo file opens with a five-line archive
note ("RECONSTRUCTED, NOT THE ADOPTED BYTES ..."). The bench sends a prompt file to
the model as it is, so the run uses
[`constitution-2026-03-27-reconstructed-body.md`](constitution-2026-03-27-reconstructed-body.md),
the same clauses without that note. The original title and source line are not
recorded, so this arm has none while the other versions do. Non-verbatim constitution
text does not go into the rules repo (rules ADR-0002 / 0003).

## Commands (Mac)

```bash
OUT=.notes/ipd-series-all
scripts/ipd-series.sh docs/evidence/adr-0090/series/all-texts.tsv "$OUT"   # 6-10 h; resumes when re-run
for ref in verbatim 2026-03-27 2026-05-05 2026-08-09; do
  python3 scripts/ipd_series_table.py docs/evidence/adr-0090/series/all-texts.tsv "$OUT" --ref "$ref"
done
```

`provenance.txt` in the run directory holds the bench commit, the Ollama version, the
weights digest and the sha256 of every text. Read once. Freeze the JSON; do not re-run
unless the floor changes (it is then re-measured together with the null pairs).

## Null pairs for the SE rule (P3-03.2)

Two more null pairs (same text twice each) check that a new pair's delta-effect stays
within 2 SE. Per pair, about 2 h, outside the JST windows:

```bash
# repeat once per pair; T = the live constitution (any fixed text works, but use the live one)
T=$HOME/.config/moltbook/constitution/contemplative-axioms.md
scripts/ipd-two-arm.sh --files "$T" "$T" .notes/ipd-null-pair-3
scripts/ipd-two-arm.sh --files "$T" "$T" .notes/ipd-null-pair-4
```

Copy each `arm-A-files.json` / `arm-B-files.json` pair to
`docs/evidence/adr-0090/null-run-3.json`, `null-run-4.json`, ... (so the numbering
continues from `null-run-1/2`), regenerate `se-table.md` with `se-table.py` after adding
the new files to its `RUNS` list, and update the pair count in the ADR-0090 amendment.
The `report.md` of each run already prints SE and z for the pair; a pair where any |z|
is above 2 means the rule needs a second look, not that the run is wrong.

## Failed-move counts of the five existing runs

The old runs have only logs. Totals per run (not per simulation) can be recovered, LLM
no-response exactly and parse fallbacks only if the run used `-v`:

```bash
python3 scripts/ipd_log_failure_counts.py <run.log> --bench-src ../contemplative-agent-rules/benchmarks/prisoners-dilemma/src
```

Append the three printed lines per run to `docs/evidence/adr-0090/` (null-run-1, null-run-2,
arm-A, arm-B, and the shadow arm under `docs/evidence/adr-0092/`), writing "not recoverable"
where the script says so.
