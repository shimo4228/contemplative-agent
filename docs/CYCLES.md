<!--
FRESHNESS
  generated: 2026-10-31
  source-commit: 235153cc
  source-commit-note: main when the tables were re-verified (a commit cannot name its own hash); `git log 235153cc..HEAD -- config/launchd src/contemplative_agent/cli/schedule.py scripts/weekly-pipeline.sh` lists what changed since
  method: hand-authored from graph.jsonld (concept layer) + launchd plists (`config/launchd/`) + `cli/schedule.py` defaults + weekly/daily driver scripts + harness role contracts + sibling-repo DOIs; north-star section is a pointer only (canonical: ADR-0080; operative summary: CLAUDE.md § 北極星, moved 2026-08-26)
  columns-added: 2026-10-24 — Approver / Record / Public? master-table columns and the GOVERNANCE.md pointer (P1-12.7); the rows themselves were not re-verified. 2026-10-31 — AKC phase column (P1-13.7), names checked against graph.jsonld's Phase nodes by tests/test_akc_phase_mapping.py
  rows-verified: 2026-10-31 — the scheduled-jobs table against `config/launchd/`, the `cli/schedule.py` defaults and the owner's installed `~/Library/LaunchAgents/com.moltbook.*` (all eight present with the listed times; `sync-data` is the `install-schedule --sync-data` copy installed 2026-10-29, 05:30; `ollama-restart` is the only hand-installed one)
  refresh: re-verify the master table rows, the scheduled-jobs table and the operating model against live assets (see "Sources & verification" at the bottom) after any change to schedules, pipelines, orchestration contracts, or the research-program repo set
-->

# Driving Cycles — Contemplative Agent Research Program

This document maps **how the project is driven forward**, not what the code looks like.
File-level structure is derived from code on demand (LSP / `grimp`, [ADR-0102](decision-history/0102-retire-codemaps.md)); for the concept-level
relationship graph see [../graph.jsonld](../graph.jsonld); for design decisions see [adr/](decision-history/README.md).

The program is **not a single repository**. It is a spiral of **nine interlocking cycles** that
span several repos and external channels. The backbone is:

> **operate → reflect + metabolize → develop → crystallize → diffuse**, with **research intake**
> feeding the top of the spiral.

A key property: **the automated legs run on their own (heartbeats), and the human gate sits almost
entirely on the *promotion edges*** — the step where a note, report, or candidate becomes a durable,
citable artifact (an ADR, a code change, a deposit, a publication). Machines produce the raw material
on a cadence; a human decides what is promoted.

The "shared workspace" is **the repositories themselves** — their domain docs plus the rules /
CLAUDE.md that route each working session to the right context. A terminal multiplexer (e.g. herdr)
only decides *where panes run*; the shared context lives in the repos.

---

## Operating model — persistent contracts, replaceable workers

Two different agent layers must not be conflated:

- The **runtime agent** is the Contemplative Agent product: it operates in Cycle #3, metabolizes
  experience into knowledge and value-layer candidates in Cycle #4, and becomes the subject of
  observation and diagnosis in Cycle #5.
- The **program workers** are the Claude Code / Codex sessions and scheduled scripts that operate
  the research program. A worker is replaceable: it may start with a fresh context, run one bounded
  role, write or review an artifact, and exit.

Program-level continuity therefore belongs to contracts and artifacts, not to a named worker's
private persona or conversation memory:

| Persistent concern | Canonical home | Operating consequence |
|---|---|---|
| Role identity | `CLAUDE.md`, rules, skills, and agent definitions | A different session or engine can perform the same role without redefining it |
| Compounding memory | reports, ADRs, task ledgers, and audit records | Later workers inherit durable artifacts rather than another worker's private recollection |
| Coordination | explicit input/output artifacts between cycles | The handoff survives the session that produced it |
| Review independence | author/reviewer separation in the development, writing, and paper chains | Review runs in a separate context; high-stakes paths add cross-model review where specified |
| Authority | the human admission point below ([ADR-0080, Amendment 2026-12-19](decision-history/0080-north-star-layered-end-state.md)) | Workers propose, diagnose, implement, and review; a human admits; the judge role merges and pushes what was admitted, and asks for a separate word on the classes that amendment lists |

Cycle #5 is the clearest example. The unattended Saturday chain (`scripts/weekly-pipeline.sh`,
ADR-0085 / ADR-0098) runs **one** headless session (`/weekly-report`): the observation-only
instrument document (six sections, deviation-driven, RFC-0010 — the operator reads decisions
through the gate's per-item explanations rather than the document itself), then diagnosis
producing F1/F2/F3 findings from its Deviations + Exceptions, then draft filing into the task
ledger — no repairs, no patches. Repairs travel through the task-triage loop (premise
verification → owner digest → worktree dispatch → merge by the judge role or the owner, ADR-0115 and the ADR-0080 amendment of 2026-12-19), and the value-layer decisions
happen in the Saturday `/weekly-gate` session over the findings and the per-week instrument
JSONs. Diagnostician, triage judge, implementer, and promoter remain distinct responsibilities;
the independence that used to live on session boundaries now lives on the ledger boundary
(findings are advisory; triage re-verifies premises before anything is built).

Two kinds of Claude Code involvement are kept apart (ADR-0080 amendment 2026-10-24, D-P2-02-1 = A,
provisional): interactive repair / judgement sessions are the load the completion condition drives
toward zero; the one unattended weekly `claude -p` session is part of the mechanism layer — it needs
a Claude Code subscription to reproduce, its writer model is recorded, and it is counted in the
operator-load series instead of assumed to be zero.

This model deliberately keeps execution identity lightweight. A session's useful result compounds
only after it lands in the appropriate shared artifact; the session itself is not an additional
source of truth.

### Task-triage loop contract

The loop that stands behind Cycle #5's "independent verification layer" ([ADR-0098](decision-history/0098-weekly-single-session-and-triage-delegation.md)) is run by a harness skill ([task-triage](https://github.com/shimo4228/claude-harness/blob/main/skills/task-triage/SKILL.md)); this section is the repository-side contract it is held to.

| Item | Contract |
|---|---|
| Input | `rfcs/*.md` frontmatter (`state:`, links) and body; the week's findings the diagnosis filed as `state: draft` |
| Output | one appended section per RFC examined, in the form fixed in [rfcs/README.md](../rfcs/README.md) (a 照合 heading carrying a `by:` marker, and a `verdict:` line from a closed vocabulary), and a digest for the owner |
| State the unattended cycle may change | only non-terminal moves, in practice blocked↔accepted when a recorded reopen condition is met and accepted/in_progress→blocked (owner to confirm that this is the intended scope). It appends 照合 sections and verifies premises; admission from `draft` and every terminal transition (`done`, `withdrawn`, `rejected`) are the owner's answer at the digest ([ADR-0115](decision-history/0115-judge-merge-authority-and-human-admission-and-push.md)) |
| Cadence | Wed 17:07, a scheduled thread of the owner's Claude project (first run 2026-12-16; the `triage-ca` launchd tick is no longer loaded), and Saturday inside the `/weekly-gate` session, after its Step 7. That session is started the same way, Sat 10:00, from 2026-12-26 (the `weekly-gate-ca` launchd tick is no longer loaded) |
| Check | `scripts/docs_consistency_scan.py` (`rfc_reconcile` finding) reads the section form weekly |

---

## North star (pointer)

Canonical: [ADR-0080](decision-history/0080-north-star-layered-end-state.md) (amended 2026-08-26 —
autonomous metabolism and metabolic quality; amended 2026-10-24 — no optimization target, the
north star is not getting stuck; what "frozen" means; ending design: review events; two kinds of Claude Code involvement; amended 2026-10-31 — the three points of the human word; amended 2026-11-28 — reading the load series together; amended 2026-12-19 — Q4, and what the judge may merge and push). Operative summary: `CLAUDE.md` § 北極星
(loaded every session; synced in the same PR as any ADR-0080 amendment).

---

## Master table

| # | Cycle | Cadence / trigger | Agent / automated leg | AKC phase | Human gate (promotion edge) | Main artifacts | Home | Driver | Approver | Record | Public? |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **Research intake** | daily 05:00 — `com.shimomoto.daily-research` | source discovery → Vault notes + graph | — | surfaced candidate (e.g. via `wiki-harvest`) → ADR / graph / code | `daily-research/` notes, `wiki/concept/` | sibling repo `daily-research/` | owner-private | Accountable operator, at promotion | Vault notes (private) | No |
| 2 | **Wiki refresh** | weekly Mon 09:00 — `com.shimo.wiki-refresh` | wiki maintenance / re-synthesis | — | — | Obsidian Vault `wiki/` | Vault | owner-private | — | Vault `wiki/` | No |
| 3 | **Product operation** | every 6h, 00/06/12/18 JST — `com.moltbook.agent` | live sessions → episode logs / comment-reports | Research | — | `logs/`, `reports/comment-reports/` | CA runtime (`MOLTBOOK_HOME`) | public | — (no promotion) | `logs/` (`episodes/`, `api-audit.jsonl`), comment-reports | Reports yes; `logs/` never |
| 4 | **Product metabolism (AKC)** | distill daily; insight weekly (staged) — `com.moltbook.distill` / `com.moltbook.insight`; identity monthly (staged by cycle 5's chain, ADR-0091); constitution amendment on due-reading, human-initiated (ADR-0090/0091; shadow readings as third gate material, ADR-0092) | distill → patterns; insight → staged skills; identity / amendment drafts | Extract · Curate · Promote | `adopt-staged` (approval gate, ADR-0012) | `knowledge.json`, identity / skills / rules / constitution | CA + data repo | public | Accountable operator, signed (ADR-0116) | `audit.jsonl` row, `.rejected/`, snapshot | Value layer yes; `.rejected/`, `.archive/`, `.staged/` no |
| 5 | **Weekly reflection → dev** | weekly Sat 09:00 — `com.moltbook.weekly-pipeline` (+ `com.moltbook.watchdog`, ADR-0085 / ADR-0098) | unattended chain: materials → one `/weekly-report` session (instrument document + diagnosis + draft filing, RFC-0010) → value-layer due check (+ monthly identity staging, ADR-0091) → dead-code scan → docs-consistency scan (ADR-0093) → never-selected reading (the materials also carry the relevance face reading: Ollama version, the window around an identity adopt — ADR-0113 amendment 6) | Measure · Maintain | `/weekly-gate` Saturday session (`adopt-staged`, dead code, retirement) + task-triage loop for the filed candidates | `reports/analysis/weekly-*.md`, `-findings.md`, per-week instrument JSONs, `PIPELINE-STATUS.md` | CA | public | Accountable operator, at `/weekly-gate` | `pipeline-metrics.jsonl` (`gate_item`, `gate_record`), `audit.jsonl` | Reports after the owner promotes each one at `/weekly-gate` Step 6d (ADR-0010); metrics logs no |
| 6 | **Development chain** | per change, on demand | planner → TDD → parallel reviewers (incl. codex-review) → doc-sync → verify | — | admission: owner; merge and push: owner, or the task-triage judge role for an admitted task, with a separate word from the owner on the listed classes ([ADR-0080, Amendment 2026-12-19](decision-history/0080-north-star-layered-end-state.md)) | code, tests, ADR; face ledger re-derived by `config/prompts/*.md` × callers, its temperature / failure-direction / truth-judge columns in [docs/evidence/rfc-0047/face-ledger-columns.md](evidence/rfc-0047/face-ledger-columns.md) | CA | public | Accountable operator, by admission, and by diff approval on the listed classes (see [GOVERNANCE.md](GOVERNANCE.md)) | git commit with trailers | Yes |
| 7 | **Crystallization → papers** | on demand | essays → position-paper drafting → independent parallel review → citation gate | — | deposit (human) | position papers (DOI-registered) — index in [hub](https://github.com/shimo4228/shimo4228#papers); what the papers must answer: [research questions, ADR-0124](decision-history/0124-research-questions-operational-definitions.md) | AKC / AAP repos | public | Accountable operator, at deposit | DOI record | Yes |
| 8 | **Diffusion (publishing)** | on demand | collect-context → article-writing → editor / reviewer / fact-check → ja-to-en → substack | — | publish (human) | Zenn (ja) / Dev.to (en) / Substack essays | `writing/` | owner-private | Accountable operator, at publish | the published piece | Yes |
| 9 | **Machine-reference-sphere optimization** | periodic / on demand | citation-sync / release-doi (procedure: [docs/runbooks/release.md](runbooks/release.md)) / hf-sync / `contemplative-agent sync-data` (daily `install-schedule --sync-data` job, ADR-0114) | — | deposit / DOI minting approval | DOI, SWHID, HF mirrors, graph citation edges | all repos | public (`sync-data`, CLI) + owner-private (skills) | Accountable operator, at deposit / DOI | DOI, SWHID, HF mirrors | Yes |

**Cycle 6 sub-loop — the face-improvement loop** (promoted from [RFC-0047](../rfcs/0047-face-eval-loop.md), D-P1-02-2 = B; the frozen ledger snapshot, tier table and birth-certificate template are in [docs/evidence/rfc-0047/](evidence/rfc-0047/README.md)). One judgment call = one *face* (prompt file, `DECISION_FACES` entry, threshold, record series and weekly reading share that grain). A face moves through Observation (a production reading shows a defect) → Measurement (a frozen, labelled set scored offline; the lab metric is kept only after it is shown to correlate row-by-row with the production reading, otherwise it is dropped) → Implementation (behind a seam and an env kill switch: *tier L*, where the error direction is shrinking and reversible, is enforce-first with the old path run in parallel and both recorded; *tier H* is shadow-first) → Validation (the clock is rows, not weekdays: n is derived from a pre-registered question, and when it is reached a ten-minute face gate says enforce / kill / retire, any weekday; a face that cannot fill n in 14 days is decided, not extended) → Ratcheting (deterministic checks block in `verify.sh`; the LLM eval is a merge condition for PRs that touch the face's prompt or code, never a commit gate) → Continuation (next face). Labels are bought once and scored many times, pinned by identity / prompt / model sha. Comment outcomes are never the dependent variable. Every face needs a birth certificate in its owning ADR's `Review-when > Consumption plan` (ADR-0101), and the loop itself dissolves when every face is either "no divergence" or "unmeasured, not started". It adds no machinery and does not change the Saturday gate, which stays value-layer only.

**Scheduled jobs.** The `com.moltbook.*` set below is exactly the set of `config/launchd/` templates
(`tests/test_cycles_doc.py` compares the two). Cadences are the `install-schedule` defaults in
`src/contemplative_agent/cli/schedule.py`; the day and hour of the weekly jobs are flags there.

| Label | Cadence (default) | Installed by | Cycle |
|---|---|---|---|
| `com.moltbook.agent` | every 6 h at 00:00 / 06:00 / 12:00 / 18:00, 60-minute sessions | `install-schedule` | #3 |
| `com.moltbook.distill` | daily 03:30 | `install-schedule` (`--no-distill` skips) | #4 |
| `com.moltbook.insight` | Sat 08:00 | `--weekly-insight` | #4 |
| `com.moltbook.weekly-pipeline` | Sat 09:00 | `--weekly-pipeline` | #5 |
| `com.moltbook.watchdog` | daily 04:30, Sat 12:30 / 13:30, Mon 11:00 | `--watchdog` | #5 |
| `com.moltbook.sync-data` | daily 05:30 | `--sync-data` | #9 |
| `com.moltbook.backup` | Mon 10:00 | `--weekly-backup` | runtime backup (private mirror) |
| `com.moltbook.ollama-restart` | daily 23:55 | by hand via `launchctl` (reference template only) | #3 (daemon upkeep) |

`contemplative-agent sync-data` (Cycle #9) runs daily at 05:30 from `com.moltbook.sync-data`, which
`install-schedule --sync-data` installs and a run without the flag removes (ADR-0114, superseding the
hand-installed job of ADR-0010's 2026-10-15 note); it can also be run by hand at any time. The same
sentence stands in `README.md` ("What it will not do").

---

## The spiral (how the cycles connect)

```mermaid
flowchart TB
    subgraph intake["Intake heartbeats"]
        C1["#1 Research intake<br/>daily 05:00"]
        C2["#2 Wiki refresh<br/>Mon 09:00"]
    end
    subgraph operate["Operate + reflect + metabolize"]
        C3["#3 Product operation<br/>every 6h"]
        C4["#4 Product metabolism / AKC<br/>distill daily, insight weekly"]
        C5["#5 Weekly reflection to dev<br/>Sat 09:00"]
    end
    C6["#6 Development chain<br/>per change"]
    C7["#7 Crystallization to papers"]
    subgraph diffuse["Diffuse"]
        C8["#8 Publishing<br/>Zenn / Dev.to / Substack"]
        C9["#9 Machine-reference-sphere<br/>DOI / SWHID / HF / graph"]
    end

    C1 --> C2 --> C6
    C1 -. inspiration .-> C6
    C3 --> C4
    C3 --> C5
    C4 -->|adopt-staged| C6
    C5 -->|F-findings| C6
    C6 --> C7
    C6 --> C8
    C7 --> C9
    C8 --> C9
    C9 -. LLM-mediated re-discovery .-> C1
```

Read the dotted edges as the two loops that close the spiral: intake **inspires** new development,
and diffusion into the machine-reference sphere makes the work **re-discoverable** by the next
research-intake pass (LLM-mediated).

---

## Human gates = the promotion edges

Automated and on-demand agent legs produce and review the candidate artifacts; a human owns each of
these promotions:

- **#1** research candidate (including a `wiki-harvest` ledger candidate) → `docs/decision-history/`,
  `graph.jsonld`, `glossary.md`, or code
- **#4** staged insight → identity / skills / rules / constitution (`adopt-staged`, ADR-0012)
- **#5** weekly F1/F2/F3 findings → ADR / task ledger (`rfcs/`) / code change
- **#6** implemented diff → commit (after the Verify gate); merge and push by the judge role for an admitted task, with a separate word from the owner on the listed classes (ADR-0080, Amendment 2026-12-19)

For Cycle #5, edge #4 is exercised in the Saturday `/weekly-gate` session over the findings
and instrument JSONs (ADR-0098 retired the decision packet), while edges #5–#6 travel through
the task-triage loop: the diagnosis files candidates, the owner admits them at the triage
digest, and the judge role merges and pushes the accepted diff. It asks for a separate word on
the value-layer templates, `config/prompts/`, `.claude/` and CI, the weekly chain, weakened
boundary assertions, new ADRs and changed Decisions, and the documents that state authority.
Admission stays with the owner
([ADR-0080, Amendment 2026-12-19](decision-history/0080-north-star-layered-end-state.md)).

- **#7** drafted paper → Zenodo / SSRN deposit
- **#8** reviewed article → Zenn / Dev.to / Substack publish
- **#9** release → DOI minting; new external citations → `.zenodo.json` + graph edges

This is why adding driver-level automation rarely means "add a scheduler": the schedulers already
exist. The leverage is on how promotion decisions are surfaced, reviewed, and recorded.

---

## Shared substrate (the actual "shared room")

The cycles cohere because they read and write a common, layered context:

- **`graph.jsonld`** (concept layer) — the Research Program Hub federates the research lines and
  encodes the AKC Phase 1–6 → Contemplative Agent mapping (canonical: its six `Phase` nodes; the
  master table's AKC phase column and the ADR index tags follow them), the 4 axioms, the 3 memory
  layers, the ADR catalog, Concepts, and ExternalReference citation edges.
- **code + LSP** (file layer, derived — nothing stored) + **`docs/decision-history/`** (decision layer) + **CLAUDE.md / rules** (routing layer).

Any working session — in whatever pane it runs — picks up its domain's context from these files.
The session's private context is disposable and never authoritative: a conclusion that must survive
is written to the artifact layer appropriate to its role. That routing and artifact layer, not a
third-party workspace product, is what makes separate sessions a team.

---

## Papers & DOIs (pointer — not duplicated here)

The canonical index of the program's position papers, and every research line's concept DOI, lives
in the **hub repo**, which exists precisely to keep those citation pointers in one place. Copying
titles/DOIs into this file would go stale, so this doc only points:

- Papers → [shimo4228 research hub — **Papers**](https://github.com/shimo4228/shimo4228#papers)
- Per-line concept DOIs → the hub's ecosystem table ([shimo4228/shimo4228](https://github.com/shimo4228/shimo4228#readme))

Cycle #7 deposits into that index; Cycle #9 keeps the pointers in sync.

---

## Intake → development landing modes

The two intake paths close their loops with different degrees of procedural specificity:

- **Cycle #5 (weekly reflection → dev) has a fixed chain**: materials collection → one
  unattended `/weekly-report` session (instrument document + diagnosis + draft filing) → task-triage loop
  for repairs, `/weekly-gate` for value-layer promotion (ADR-0085 / ADR-0098), with a visible trail in ADRs
  (e.g. ADR-0040 created the diagnosis skill; several later ADRs cite a specific weekly report as
  their trigger — grep `docs/decision-history/` for `weekly` to regenerate the current list rather than
  freezing it here).
- **Cycle #1 (research intake → dev) is intentionally method-flexible**. `wiki-harvest` already
  provides one structured route from the read-only research wiki to a repo-local candidate ledger,
  but it is not the required or exclusive route. Direct consultation of the wiki, primary-source
  reading, or another research workflow may surface the same kind of candidate. The invariant is
  the landing discipline: trace the claim to a primary source, name a concrete repo destination,
  and leave promotion into ADR / graph / code to the human gate.

The fixed part is the evidence and promotion contract, not the tool used to surface a candidate.

---

## Sources & verification

Each master-table row corresponds to a live asset. To re-verify after changes:

- Schedules: `config/launchd/*.plist` (the scheduled-jobs table is checked against it by `tests/test_cycles_doc.py`) and the defaults in `src/contemplative_agent/cli/schedule.py`; on the owner's machine `ls ~/Library/LaunchAgents/com.moltbook.*` shows what is actually loaded (Cycles #1 / #2 are owner-private and are not verified from this repo)
- Cycle #5 driver: `scripts/weekly-pipeline.sh` (wraps `scripts/weekly-analysis.sh` as its
  materials collector), `scripts/pipeline_watchdog.sh`,
  `scripts/docs_consistency_scan.py` (ADR-0093),
  `config/prompts/weekly-analysis.md` / `principles.md`,
  `.claude/skills/weekly-report/SKILL.md`, `.claude/skills/weekly-gate/SKILL.md`;
  materials in `~/.config/moltbook/logs/weekly-pipeline/<run_id>/materials.md`, outputs in
  `~/.config/moltbook/reports/analysis/` (+ `PIPELINE-STATUS.md`,
  `logs/pipeline-metrics.jsonl`)
- What lives outside this repository (taken in / documented / owner-private) and what a clone
  without the harness can run: [`HARNESS.md`](HARNESS.md)
- Roles, artifact classes × approvers, and where each record lives: [GOVERNANCE.md](GOVERNANCE.md).
  Program-worker role and review contracts: `~/.claude/rules/common/agents.md`,
  `~/.claude/rules/common/planning.md`, and the `writing-ecosystem` / `paper-ecosystem` skills
- Cycle #1 driver: `daily-research/scripts/daily-research.sh`; consumers
  `~/.claude/skills/wiki-harvest/`, `~/.claude/skills/wiki-query/`
- Papers / DOIs (canonical index): [hub `## Papers`](https://github.com/shimo4228/shimo4228#papers); per-repo `CITATION.cff` + `.zenodo.json`
- Concept layer: [`../graph.jsonld`](../graph.jsonld)
- Cycle #3/#4 mechanism map (episode → patterns → skills / identity / constitution → prompt): [`diagrams/`](diagrams/README.md) — Archify JSON is canonical, HTML is the rendered output
