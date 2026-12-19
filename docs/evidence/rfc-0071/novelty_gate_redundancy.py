"""One-shot: what do the later insight stages do with clusters the novelty gate covered?

RFC-0071 P1-04.13, packet S76. The weekly run of 2026-12-18T23:00Z clustered its
window into 165 groups and the pre-extraction gate marked 157 ``covered``. This
script takes a seeded sample of 30 of those 157 and sends each through the stages
production runs after the gate: naming -> body / description / name -> duplicate
judge -> (or) revision of a store skill -> staging.

One difference from production: the gate's verdict is not applied. Everything
else is production code, called rather than copied — ``insight._gather_batches``,
``StoreIndex.build``, ``insight._extract_one_batch``, ``insight._write_revisions``,
``staging._stage_results`` — with the run's own store snapshot, marker and
knowledge store in a scratch home.

``--home`` must be a scratch copy (never the live home):

    knowledge.json, pattern-embeddings.sqlite   as of the run
    skills/                                     the run's pivot snapshot
    skills/.last_insight                        the marker the run read
    reference/insight-novelty.jsonl             copies of the two audit logs
    reference/insight-stages.jsonl

Steps, each needing the one before (``--out`` holds the rows; private, not
committed: it carries pattern ids and candidate texts):

    verify     rebuild the clusters and the 17 judge prompts; compare sha256 with
               the log; freeze the sample
    control    all 8 clusters that passed the gate through naming, three of them
               through the whole path; compare with the log. Exits 1 on a mismatch
    run        the 30 clusters, then the revisions, then staging. Resumable: rows
               already written are skipped. Exit 3 = stopped at a session window
               or at the time budget
    summarize  counts only (no text) -> ``--json``

Seconds are wall clock on a shared machine; token counts come from the llm-calls
telemetry the same calls wrote.

    uv run --no-sync python docs/evidence/rfc-0071/novelty_gate_redundancy.py \
        --home <scratch> --out <private dir> verify
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import random
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

RUN_ID = "fbb590e09e67439b961c66f99b5e7c4f"
SEED = 20261219
SAMPLE_N = 30
BUDGET_S = 3 * 3600
# Production pooled 52 / 113 / 122 into one revision, so only clusters that were
# alone on their target can reproduce a whole path one by one. 125 is the one
# reconfirm of that run.
CONTROL_FULL = ("cluster-124", "cluster-125", "cluster-141")
# JST minutes of day in which Ollama is left to the scheduled sessions.
QUIET = ((17 * 60 + 40, 19 * 60 + 15), (23 * 60 + 40, 24 * 60), (0, 75))


def _rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _append(path: Path, row: dict) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _num(topic: str) -> int:
    return int(topic.rsplit("-", 1)[1])


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Replay:
    def __init__(self, home: Path, out: Path) -> None:
        live = Path("~/.config/moltbook").expanduser().resolve()
        if home.resolve() == live or live in home.resolve().parents:
            sys.exit("refusing the live home: --home must be a scratch copy")
        os.environ["MOLTBOOK_HOME"] = str(home)  # before any package import
        self.home, self.out = home, out
        out.mkdir(parents=True, exist_ok=True)

        from contemplative_agent.adapters.moltbook import config
        from contemplative_agent.cli import runtime
        from contemplative_agent.core import insight
        from contemplative_agent.core.knowledge_store import pattern_id
        from contemplative_agent.core.memory import KnowledgeStore

        assert config.MOLTBOOK_DATA_DIR.resolve() == home.resolve()
        runtime._setup_logging()
        runtime._configure_llm_runtime()
        self.insight = insight
        self.skills = config.SKILLS_DIR
        self.stage_log = home / "logs" / "insight-stages.jsonl"
        gathered = insight._gather_batches(
            KnowledgeStore(path=config.KNOWLEDGE_PATH), self.skills, False, None
        )
        if isinstance(gathered, str):
            sys.exit(gathered)
        patterns, batches = gathered
        self.n_patterns = len(patterns)
        self.by_id = {pattern_id(p): p for p in patterns}
        self.batches = {b[0]: b for b in batches}
        self.index = None

    # --- production's record of the run ---------------------------------

    def logged(self, name: str) -> list[dict]:
        return [r for r in _rows(self.home / "reference" / name) if r.get("run_id") == RUN_ID]

    def covered(self) -> list[str]:
        rows = self.logged("insight-novelty.jsonl")
        return sorted({t for r in rows for t in r["covered"]}, key=_num)

    def novel(self) -> list[str]:
        rows = self.logged("insight-novelty.jsonl")
        shown = {t for r in rows for t in r["clusters"]}
        return sorted(shown - set(self.covered()), key=_num)

    # --- telemetry -------------------------------------------------------

    def calls(self) -> list[dict]:
        return [
            r for f in sorted((self.home / "logs").rglob("llm-calls-*.jsonl")) for r in _rows(f)
        ]

    def timed(self, fn):
        before, start = len(self.calls()), time.monotonic()
        value = fn()
        wall = round(time.monotonic() - start, 1)
        calls = [
            {
                k: r.get(k)
                for k in (
                    "caller",
                    "duration_ms",
                    "outcome",
                    "prompt_eval_count",
                    "eval_count",
                    "num_predict",
                    "temperature",
                    "think",
                    "system_chars",
                    "prompt_sha256",
                )
            }
            for r in self.calls()[before:]
        ]
        return value, wall, calls

    # --- the path after the gate -------------------------------------------

    def store_index(self):
        if self.index is None:
            from contemplative_agent.core.skill_projection import StoreIndex

            self.index = StoreIndex.build(self.skills)
            if self.index is None:
                sys.exit("store index unavailable (embedding failed)")
        return self.index

    def cluster(self, topic: str) -> dict:
        _topic, texts, pids = self.batches[topic]
        seen = len(_rows(self.stage_log))
        result, wall, calls = self.timed(
            lambda: self.insight._extract_one_batch(
                topic,
                texts,
                pids,
                0,
                1,
                self.skills,
                self.by_id,
                store_index=self.store_index(),
                stage_audit_path=self.stage_log,
            )
        )
        audit = {r["kind"]: r for r in _rows(self.stage_log)[seen:]}
        naming = audit.get("insight_naming", {})
        duplicate = audit.get("insight_duplicate", {})
        row = {
            "topic": topic,
            "at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "size": len(texts),
            "naming": naming.get("verdict"),
            "naming_fail": naming.get("reason"),
            "target_skill": naming.get("target_skill"),
            "naming_prompt_sha256": naming.get("prompt_sha256"),
            "naming_output_sha256": naming.get("output_sha256"),
            "duplicate": duplicate.get("verdict"),
            "duplicate_fail": duplicate.get("reason"),
            "duplicate_nearest": duplicate.get("nearest"),
            "wall_s": wall,
            "calls": calls,
        }
        if isinstance(result, str):
            row |= {"end": "stopped", "reason": result}
        elif isinstance(result, self.insight._RevisionRequest):
            row |= {
                "end": "revision_requested",
                "reason": "revise",
                "request": {
                    "topic": result.topic,
                    "target_skill": result.target_skill,
                    "change_reason": result.change_reason,
                    "evidence_ids": list(result.evidence_ids),
                    "batch_pids": list(result.batch_pids),
                },
            }
        else:
            row |= {"end": "new_skill", "reason": None, "document": self._document(result)}
        return row

    def _document(self, r) -> dict:
        return {
            "filename": r.filename,
            "text": r.text,
            "pattern_ids": list(r.pattern_ids),
            "revises": r.revises.filename if r.revises else None,
        }

    def revision(self, target: str, requests: list[dict]) -> dict:
        group = [
            self.insight._RevisionRequest(
                topic=q["topic"],
                target_skill=q["target_skill"],
                change_reason=q["change_reason"],
                evidence_ids=tuple(q["evidence_ids"]),
                batch_pids=tuple(q["batch_pids"]),
            )
            for q in requests
        ]
        (written, abstained), wall, calls = self.timed(
            lambda: self.insight._write_revisions(group, self.skills, self.by_id, self.stage_log)
        )
        audit = _rows(self.stage_log)[-1]
        return {
            "target_skill": target,
            "topics": [q["topic"] for q in requests],
            "written": bool(written),
            "reason": next(iter(abstained), None),
            "prompt_sha256": audit["prompt_sha256"],
            "document": self._document(written[0]) if written else None,
            "wall_s": wall,
            "calls": calls,
        }


def cmd_verify(rp: Replay) -> int:
    from contemplative_agent.core import insight_novelty as nov
    from contemplative_agent.core.prompts import INSIGHT_NOVELTY_PROMPT

    logged = sorted(rp.logged("insight-novelty.jsonl"), key=lambda r: r["batch_index"])
    batches = list(rp.batches.values())
    themes = nov._load_known_themes(rp.skills, None)
    chunks, over = nov._pack_novelty_chunks(
        batches, themes, nov._rank_known_for_batches(batches, themes)
    )
    prompts = [
        INSIGHT_NOVELTY_PROMPT.format(
            known=nov._render_known_lines(known), clusters="\n\n".join(blocks)
        )
        for _b, blocks, known in chunks
    ]
    same = [_sha(p) == r["prompt_sha256"] for p, r in zip(prompts, logged, strict=False)]
    # Independent of retrieval: every rebuilt cluster block is in a logged prompt.
    text = "\n".join(base64.b64decode(r["prompt_b64"]).decode() for r in logged)
    blocks = sum(nov._cluster_block(t, p) + "\n" in text + "\n" for t, p, _ in batches)
    sample_path = rp.out / "sample.json"
    sample = sorted(random.Random(SEED).sample(rp.covered(), SAMPLE_N), key=_num)
    reading = {
        "patterns_in_window": rp.n_patterns,
        "clusters_rebuilt": len(batches),
        "clusters_logged": len({t for r in logged for t in r["clusters"]}),
        "covered_logged": len(rp.covered()),
        "inventory_rebuilt": len(themes),
        "inventory_logged": logged[0]["inventory_count"],
        "judge_prompts_identical": f"{sum(same)}/{len(logged)}",
        "cluster_blocks_found_in_logged_prompts": f"{blocks}/{len(batches)}",
        "unbudgetable": len(over),
    }
    print(json.dumps(reading, indent=1))
    ok = len(prompts) == len(logged) and all(same) and blocks == len(batches)
    if not ok:
        return 1
    if not sample_path.exists():
        sample_path.write_text(
            json.dumps(
                {
                    "frozen_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "seed": SEED,
                    "population": len(rp.covered()),
                    "sample": sample,
                    "verify": reading,
                },
                indent=1,
            )
        )
    print(sample_path.read_text())
    return 0


def cmd_control(rp: Replay) -> int:
    path = rp.out / "control.jsonl"
    path.unlink(missing_ok=True)
    logged = {r["topic"]: r for r in rp.logged("insight-stages.jsonl") if "topic" in r}
    logged_rev = {
        t: r
        for r in rp.logged("insight-stages.jsonl")
        if r["kind"] == "insight_revision"
        for t in r["topics"]
    }
    ok = True
    for topic in rp.novel():
        row, want = rp.cluster(topic), logged[topic]
        row["matches"] = {
            "naming_prompt": row["naming_prompt_sha256"] == want["prompt_sha256"],
            "naming_verdict": row["naming"] == want["verdict"],
            "target_skill": row["target_skill"] == want["target_skill"],
            "naming_output": row["naming_output_sha256"] == want["output_sha256"],
        }
        if topic in CONTROL_FULL and row["end"] == "revision_requested":
            rev = rp.revision(row["target_skill"], [row["request"]])
            row["revision"] = rev
            row["matches"] |= {
                "revision_prompt": rev["prompt_sha256"] == logged_rev[topic]["prompt_sha256"],
                "revision_written": rev["written"] == (logged_rev[topic]["verdict"] == "revised"),
            }
        _append(path, row)
        print(topic, row["end"], row["reason"], row["matches"], row["wall_s"], flush=True)
        m = row["matches"]
        ok = ok and all(v for k, v in m.items() if k != "naming_output")
    return 0 if ok else 1


def _pause(spent: float) -> str | None:
    now = datetime.now()
    minute = now.hour * 60 + now.minute
    if any(a <= minute < b for a, b in QUIET):
        return "session window"
    return "time budget" if spent >= BUDGET_S else None


def cmd_run(rp: Replay) -> int:
    from contemplative_agent.cli import staging

    sample = json.loads((rp.out / "sample.json").read_text())["sample"]
    cluster_path, rev_path = rp.out / "clusters.jsonl", rp.out / "revisions.jsonl"
    done = {r["topic"]: r for r in _rows(cluster_path)}
    revised = {r["target_skill"]: r for r in _rows(rev_path)}

    def spent() -> float:
        return sum(r["wall_s"] for r in [*done.values(), *revised.values()])

    for topic in sample:
        if topic in done:
            continue
        if why := _pause(spent()):
            print(f"stopped: {why}")
            return 3
        done[topic] = row = rp.cluster(topic)
        _append(cluster_path, row)
        print(topic, row["naming"], row["duplicate"], row["end"], row["wall_s"], flush=True)

    # One rewrite per target, as production groups them (over these 30 only).
    groups: dict[str, list[dict]] = defaultdict(list)
    for topic in sample:
        if "request" in done[topic]:
            groups[done[topic]["target_skill"]].append(done[topic]["request"])
    for target, requests in groups.items():
        if target in revised:
            continue
        if why := _pause(spent()):
            print(f"stopped: {why}")
            return 3
        revised[target] = row = rp.revision(target, requests)
        _append(rev_path, row)
        print(target, row["topics"], row["written"], row["reason"], row["wall_s"], flush=True)

    documents = [done[t]["document"] for t in sample if "document" in done[t]]
    documents += [r["document"] for r in revised.values() if r["document"]]
    if documents and not any((rp.home / ".staged").glob("*.meta.json")):
        staging._stage_results(
            [
                staging.StageItem(
                    d["filename"],
                    d["text"],
                    rp.skills / d["filename"],
                    source_ids=d["pattern_ids"],
                )
                for d in documents
            ],
            command="insight",
        )
    staged = sorted(p.name for p in (rp.home / ".staged").glob("*.md"))
    (rp.out / "staged.json").write_text(json.dumps(staged, indent=1))
    texts = rp.out / "candidates"
    texts.mkdir(exist_ok=True)
    for name in staged:
        (texts / name).write_text((rp.home / ".staged" / name).read_text(encoding="utf-8"))
    print(f"done: {len(staged)} staged, {spent():.0f} s")
    return 0


def _cost(rows: list[dict]) -> dict:
    calls = [c for r in rows for c in r["calls"]]
    gen = [c for c in calls if c["caller"] != "embed"]
    return {
        "wall_s": round(sum(r["wall_s"] for r in rows), 1),
        "generation_calls": len(gen),
        "generation_calls_by_caller": dict(Counter(c["caller"] for c in gen)),
        "generation_s": round(sum(c["duration_ms"] for c in gen) / 1000, 1),
        "prompt_tokens": sum(c["prompt_eval_count"] or 0 for c in gen),
        "output_tokens": sum(c["eval_count"] or 0 for c in gen),
    }


def cmd_summarize(rp: Replay, json_path: Path) -> int:
    sample = json.loads((rp.out / "sample.json").read_text())
    rows = {r["topic"]: r for r in _rows(rp.out / "clusters.jsonl")}
    revs = _rows(rp.out / "revisions.jsonl")
    staged = set(json.loads((rp.out / "staged.json").read_text()))
    rev_of = {t: r for r in revs for t in r["topics"]}
    per_group = []
    for topic in sample["sample"]:
        if topic not in rows:
            per_group.append({"topic": topic, "end": "not_measured"})
            continue
        r = rows[topic]
        out = {k: r[k] for k in ("topic", "size", "naming", "naming_fail", "target_skill")} | {
            "duplicate": r["duplicate"],
            "duplicate_fail": r["duplicate_fail"],
        }
        doc, rev = r.get("document"), rev_of.get(topic)
        if doc:
            end, stage, reason = "staged_new", "staging", None
        elif rev and rev["written"]:
            doc, end, stage, reason = rev["document"], "staged_revision", "staging", None
        elif rev:
            end, stage, reason = "stopped", "revision", rev["reason"]
        else:
            stage = {
                "duplicate": "duplicate judge",
                "reconfirm": "naming",
                "insufficient": "naming",
                "revise": "naming",
            }.get(r["reason"], "body")
            end, reason = "stopped", r["reason"]
        if doc and doc["filename"] not in staged:
            end, stage, reason = "stopped", "staging", "not_in_staging_dir"
        per_group.append(
            out
            | {
                "end": end,
                "stage": stage,
                "reason": reason,
                "calls": sum(c["caller"] != "embed" for c in r["calls"]),
                "wall_s": r["wall_s"],
            }
        )
    novelty = [
        c
        for f in (rp.home / "reference").glob("llm-calls-*.jsonl")
        for c in _rows(f)
        if c.get("run_id") == RUN_ID and c["caller"] == "insight.novelty"
    ]
    control = _rows(rp.out / "control.jsonl")
    ends = Counter(g["end"] for g in per_group)
    result = {
        "reanalysis": "private-rows",
        "run_id": RUN_ID,
        "sample": {k: sample[k] for k in ("frozen_at", "seed", "population", "sample")},
        "verify": sample["verify"],
        "control": [
            {k: c[k] for k in ("topic", "naming", "target_skill", "end", "matches")}
            for c in control
        ],
        "counts": {
            "groups": len(per_group),
            "staged_new": ends["staged_new"],
            "staged_revision_groups": ends["staged_revision"],
            "staged_revision_documents": sum(r["written"] for r in revs),
            "not_staged": ends["stopped"],
            "not_measured": ends["not_measured"],
            "naming": dict(Counter(g.get("naming") for g in per_group)),
            "duplicate": dict(Counter(g.get("duplicate") for g in per_group)),
            "not_staged_by_reason": dict(
                Counter(g["reason"] for g in per_group if g["end"] == "stopped")
            ),
        },
        "cost": {
            "clusters": _cost(list(rows.values())),
            "revisions": _cost(revs),
            "gate_in_production": {
                "generation_calls": len(novelty),
                "generation_s": round(sum(c["duration_ms"] for c in novelty) / 1000, 1),
                "prompt_tokens": sum(c["prompt_eval_count"] for c in novelty),
                "output_tokens": sum(c["eval_count"] for c in novelty),
            },
        },
        "revisions": [
            {k: r[k] for k in ("target_skill", "topics", "written", "reason", "wall_s")}
            for r in revs
        ],
        "per_group": per_group,
    }
    json_path.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: result[k] for k in ("counts", "cost")}, indent=1))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--home", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--json", type=Path)
    ap.add_argument("step", choices=("verify", "control", "run", "summarize"))
    args = ap.parse_args()
    rp = Replay(args.home.expanduser(), args.out.expanduser())
    if args.step == "summarize":
        if args.json is None:
            ap.error("summarize needs --json")
        return cmd_summarize(rp, args.json)
    if why := _pause(0.0):
        print(f"not started: {why}")
        return 3
    return {"verify": cmd_verify, "control": cmd_control, "run": cmd_run}[args.step](rp)


if __name__ == "__main__":
    sys.exit(main())
