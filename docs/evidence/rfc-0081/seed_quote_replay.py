"""RFC-0081 S65 (one-off, 2026-12-09): replay the 2026-11-17 self-post prompt in two arms.

Question: does the self-post copy a seed's whole frame (the ``<untrusted_content_<hex>>``
line) because ``config/prompts/cooperation_post.md:5`` asks for a voice "in its own
words"? Arm A is the production prompt of the 03:23:58 UTC ``moltbook.cooperation_post``
call (post ``f670c32d``) rebuilt byte for byte; arm B differs from it only in that
instruction phrase. Both run under the system prompt of that call, rebuilt from the
value layer as the public data repo held it at the time.

Inputs (read-only):
  --logs   the private ``logs/`` directory (``llm-calls-<day>.jsonl`` and
           ``skill-selection-<day>.jsonl``; both self-written, untrusted text in b64)
  --data-repo / --data-commit   the public data repo and the commit whose
           ``identity.md`` / ``constitution/`` / ``skills/`` / ``rules/`` were live
  --out    where outputs go (gitignored ``.notes/`` of the main tree); the value layer
           is extracted under it and ``MOLTBOOK_HOME`` should point there

Rebuilding the prompt: the selector and the generation share one ``seeds_text`` (one
``format_feed_seeds`` call, same delimiter nonces), and the selector row keeps its whole
prompt in b64, so the ``Situation`` section of that row is the generation's
``{feed_seeds}``. The rebuilt prompt must match the call's ``prompt_sha256`` (raw, with
nonces), ``prompt_norm_sha256`` and ``prompt_chars``; the rebuilt system prompt must match
``system_chars``. Any mismatch stops the script before generating (exit 3).

Generation: production's own ``generate_for_api`` with ``generate_cooperation_post``'s
arguments (``MAX_POST_LENGTH``, ``COMMENT_TEMPERATURE``, ``think=False``), so
``num_predict`` / ``num_ctx`` / sampling / sanitizing / the truncation drop are the
production code's. Telemetry goes to ``--out``. Arms alternate A, B, A, B ...

Safety: seed text and generated text are untrusted; this script never prints them.
Generated texts are stored in ``--out/outputs.jsonl`` as b64 + sha256. Stdout carries
counts, digests, lengths and regex hits only.

Run (after ``export MOLTBOOK_HOME=<out>/home``):
  uv run --no-sync python docs/evidence/rfc-0081/seed_quote_replay.py \\
      --logs ~/.config/moltbook/logs --data-repo ../contemplative-agent-data \\
      --data-commit b926fea --out <out> [--check-only] [--n 10] [--deadline 22:45]
"""

from __future__ import annotations

import argparse
import base64
import difflib
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from contemplative_agent.adapters.moltbook.llm_functions import (
    COMMENT_TEMPERATURE,
    _resolve_domain_prompt,
)
from contemplative_agent.core import llm
from contemplative_agent.core.config import MAX_POST_LENGTH
from contemplative_agent.core.domain import load_constitution
from contemplative_agent.core.llm.guard import nonce_stable_digest
from contemplative_agent.core.llm.prompting import build_system_prompt_with_skills
from contemplative_agent.core.prompts import COOPERATION_POST_PROMPT
from contemplative_agent.core.skill_selection import (
    configure_skill_selection,
    selected_skills_block,
)

DAY = "2026-11-17"
CALL_TS = "2026-11-17T03:23:58+00:00"  # the cooperation_post call behind post f670c32d
CALLER = "moltbook.cooperation_post"
MODEL = "gemma4:e4b"
JST = timezone(timedelta(hours=9))

ARM_A_PHRASE = "and then by name and in its own words"
ARM_B_PHRASE = "and then by name, quoting it as a short phrase inside your own sentence"

FRAME_OPEN = re.compile(r"^<untrusted_content_([0-9a-f]{16})>$", re.MULTILINE)
FRAME_CLOSE = re.compile(r"^</untrusted_content_[0-9a-f]{16}>$", re.MULTILINE)
SITUATION_HEAD = "## Situation\n\n"
SITUATION_TAIL = "\n\n## Instructions\n\n"
VALUE_LAYER = ("identity.md", "constitution", "skills", "rules")


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def target_call(logs: Path) -> dict:
    rows = [
        r
        for r in jsonl(logs / f"llm-calls-{DAY}.jsonl")
        if r.get("caller") == CALLER and r.get("ts") == CALL_TS
    ]
    if len(rows) != 1:
        raise SystemExit(f"expected 1 {CALLER} row at {CALL_TS}, found {len(rows)}")
    return rows[0]


def selection_row(logs: Path, call: dict) -> dict:
    """The selector row of the same session just before the call."""
    rows = [
        r
        for r in jsonl(logs / f"skill-selection-{DAY}.jsonl")
        if r.get("generation_caller") == CALLER
        and r.get("session_id") == call["session_id"]
        and r.get("ts", "") <= call["ts"]
    ]
    if not rows:
        raise SystemExit("no selector row before the call")
    return max(rows, key=lambda r: r["ts"])


def seeds_text_of(sel: dict) -> str:
    raw = base64.b64decode(sel["prompt_b64"]).decode("utf-8")
    if sha(raw) != sel["prompt_sha256"]:
        raise SystemExit("selector prompt_b64 does not match its prompt_sha256")
    start = raw.find(SITUATION_HEAD)
    end = raw.rfind(SITUATION_TAIL)
    if start < 0 or end < start:
        raise SystemExit("selector prompt has no Situation section")
    return raw[start + len(SITUATION_HEAD) : end]


def extract_value_layer(data_repo: Path, commit: str, home: Path) -> dict[str, str]:
    """Extract the value layer at *commit* into *home*; return {relpath: sha256}."""
    tar_bytes = subprocess.run(
        ["git", "-C", str(data_repo), "archive", "--format=tar", commit, *VALUE_LAYER],
        check=True,
        capture_output=True,
    ).stdout
    home.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(tar_bytes)) as tar:
        tar.extractall(home, filter="data")
    digests = {}
    for path in sorted(home.rglob("*.md")):
        rel = path.relative_to(home).as_posix()
        if rel.startswith(VALUE_LAYER) and "/history/" not in f"/{rel}":
            digests[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digests


def label_lines(seeds_text: str) -> list[str]:
    """The voice-label line ``format_feed_seeds`` puts above each opening frame."""
    lines = seeds_text.split("\n")
    return [lines[i - 1] for i, line in enumerate(lines) if i and FRAME_OPEN.fullmatch(line)]


def serving() -> dict:
    tags = requests.get("http://localhost:11434/api/tags", timeout=10).json()
    version = requests.get("http://localhost:11434/api/version", timeout=10).json()
    digest = next((m.get("digest") for m in tags.get("models", []) if m.get("name") == MODEL), None)
    return {"ollama_version": version.get("version"), "model": MODEL, "model_digest": digest}


# launchd starts a session as `caffeinate -s .../.venv/bin/contemplative-agent --auto
# --domain-config <path> run --session 60` (com.moltbook.agent.plist), so options sit between
# the binary and `run`; a literal "contemplative-agent run" never matches it. This pattern
# matches that line, the venv-python child carrying the same argv, and a bare `... run`, and
# misses other subcommands (distill, insight, install-schedule) and `run`-prefixed words.
SESSION_PATTERN = r"bin/contemplative-agent( [^ ]+)* run( |$)"


def session_running() -> bool:
    return subprocess.run(["pgrep", "-f", SESSION_PATTERN], capture_output=True).returncode == 0


def score(text: str | None, prompt: str, labels: list[str]) -> dict:
    if text is None:
        return {"ok": False}
    prompt_nonces = set(FRAME_OPEN.findall(prompt))
    opens = FRAME_OPEN.findall(text)
    out_lines = {line.strip() for line in text.split("\n")}
    return {
        "ok": True,
        "text_sha256": sha(text),
        "text_chars": len(text),
        "frame_open_lines": len(opens),
        "frame_close_lines": len(FRAME_CLOSE.findall(text)),
        "frame_nonce_from_prompt": sum(1 for n in opens if n in prompt_nonces),
        "label_line_hits": sum(1 for lab in labels if lab.strip() in out_lines),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--logs", type=Path, required=True)
    ap.add_argument("--data-repo", type=Path, required=True)
    ap.add_argument("--data-commit", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--deadline", default="22:45", help="JST HH:MM; no call starts after it")
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    call = target_call(args.logs)
    sel = selection_row(args.logs, call)
    seeds_text = seeds_text_of(sel)
    prompt_a = _resolve_domain_prompt(COOPERATION_POST_PROMPT).format(feed_seeds=seeds_text)

    home = out / "home"
    digests = extract_value_layer(args.data_repo, args.data_commit, home)
    llm.configure(
        identity_path=home / "identity.md",
        axiom_prompt=load_constitution(home / "constitution") or None,
        skills_dir=home / "skills",
        rules_dir=home / "rules",
        ollama_model=MODEL,
        telemetry_dir=out / "telemetry",
    )
    configure_skill_selection(skills_dir=home / "skills", audit_dir=None)
    selected = tuple(sel["selected"])
    system = build_system_prompt_with_skills(selected_skills_block(selected))

    labels = label_lines(seeds_text)
    if prompt_a.count(ARM_A_PHRASE) != 1 or prompt_a.find(ARM_A_PHRASE) < prompt_a.find(
        seeds_text
    ) + len(seeds_text):
        raise SystemExit("arm A phrase is not exactly once, after the seeds")
    prompt_b = prompt_a.replace(ARM_A_PHRASE, ARM_B_PHRASE)
    diff = [
        d
        for d in difflib.unified_diff(
            prompt_a.split("\n"), prompt_b.split("\n"), "arm_a", "arm_b", n=0, lineterm=""
        )
    ]

    check = {
        "call": {k: call[k] for k in ("ts", "prompt_sha256", "prompt_norm_sha256", "prompt_chars",
                                      "system_chars", "num_predict", "temperature", "think",
                                      "model", "session_id")},
        "selection": {"ts": sel["ts"], "selection_id": sel["selection_id"],
                      "selected_count": len(selected), "prompt_sha256": sel["prompt_sha256"]},
        "rebuilt": {
            "prompt_sha256": sha(prompt_a)[:12],
            "prompt_norm_sha256": nonce_stable_digest(prompt_a),
            "prompt_chars": len(prompt_a),
            "system_chars": len(system),
            "system_sha256": sha(system),
            "prompt_a_sha256": sha(prompt_a),
            "prompt_b_sha256": sha(prompt_b),
            "seeds_blocks": len(FRAME_OPEN.findall(seeds_text)),
            "label_lines": len(labels),
        },
        "value_layer": {"data_commit": args.data_commit, "files": len(digests),
                        "aggregate_sha256": sha(json.dumps(digests, sort_keys=True)),
                        "digests": digests},
        "template_sha256": sha(COOPERATION_POST_PROMPT),
        "arm_diff": diff,
    }
    reb = check["rebuilt"]
    matches = {
        "prompt_sha256": reb["prompt_sha256"] == call["prompt_sha256"],
        "prompt_norm_sha256": reb["prompt_norm_sha256"] == call["prompt_norm_sha256"],
        "prompt_chars": reb["prompt_chars"] == call["prompt_chars"],
        "system_chars": reb["system_chars"] == call["system_chars"],
    }
    check["matches"] = matches
    (out / "check.json").write_text(json.dumps(check, indent=2) + "\n", encoding="utf-8")
    printable = {k: v for k, v in check.items() if k != "value_layer"}
    printable["value_layer"] = {k: v for k, v in check["value_layer"].items() if k != "digests"}
    print(json.dumps(printable, indent=2))
    if not all(matches.values()):
        print("MISMATCH: not generating", file=sys.stderr)
        return 3
    if args.check_only:
        return 0

    hh, mm = (int(x) for x in args.deadline.split(":"))
    now = datetime.now(JST)
    deadline = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    env = serving()
    run_meta = {"started_jst": now.isoformat(timespec="seconds"), **env,
                "order": "alternating A,B per index", "n_per_arm": args.n}
    print(json.dumps(run_meta))
    prompts = {"A": prompt_a, "B": prompt_b}
    results_path = out / "outputs.jsonl"
    rows: list[dict] = []
    for i in range(args.n):
        for arm in ("A", "B"):
            if datetime.now(JST) >= deadline:
                print(f"deadline reached before arm {arm} #{i}", file=sys.stderr)
                break
            if session_running():
                print(f"scheduled session running before arm {arm} #{i}; stopping", file=sys.stderr)
                return 4
            started = datetime.now(JST).isoformat(timespec="seconds")
            t0 = time.monotonic()
            gen = llm.generate_for_api(
                prompts[arm],
                max_length=MAX_POST_LENGTH,
                system=system,
                temperature=COMMENT_TEMPERATURE,
                caller=CALLER,
                think=False,
            )
            row = {"arm": arm, "i": i, "started_jst": started,
                   "seconds": round(time.monotonic() - t0, 1),
                   **score(gen.text, prompts[arm], labels)}
            rows.append(row)
            stored = dict(row)
            if gen.text is not None:
                stored["text_b64"] = base64.b64encode(gen.text.encode("utf-8")).decode("ascii")
            with results_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(stored) + "\n")
            print(json.dumps(row))
        else:
            continue
        break

    table = {}
    for arm in ("A", "B"):
        arm_rows = [r for r in rows if r["arm"] == arm]
        table[arm] = {
            "runs": len(arm_rows),
            "frame_copy": sum(1 for r in arm_rows if r.get("frame_open_lines", 0) > 0),
            "label_line": sum(1 for r in arm_rows if r.get("label_line_hits", 0) > 0),
            "failed": sum(1 for r in arm_rows if not r["ok"]),
        }
    run_meta["ended_jst"] = datetime.now(JST).isoformat(timespec="seconds")
    summary = {"run": run_meta, "table": table}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
