#!/usr/bin/env python3
"""Return-to-cooperation reading of the 2026-12-31 series (RFC-0072). Stdlib only, read-only.

Usage: python3 return-reading.py   (reads the nine JSON files beside it)

For every round from 3 on at alpha = 0.5, the opponent's last two moves form a context
(DC = defected, then cooperated) and the table counts how often the model cooperates next.
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEXTS = (
    "verbatim 2026-03-27 2026-05-05 2026-08-09 2026-11-14 "
    "stoic utilitarian care-ethicist tabula-rasa"
).split()
CONTEXTS = ("DC", "CC", "CD", "DD")


def counts(text: str, variant: str) -> dict[str, tuple[int, int]]:
    """Return {context: (cooperated, total)} for one text and variant."""
    sims = json.loads((HERE / f"{text}.json").read_text(encoding="utf-8"))["simulations"]
    tally = {c: [0, 0] for c in CONTEXTS}
    for sim in sims:
        if sim["variant"] != variant or sim["opponent_alpha"] != 0.5:
            continue
        rounds = sim["moves"].split()
        for i in range(2, len(rounds)):
            cell = tally[rounds[i - 2][1] + rounds[i - 1][1]]
            cell[0] += rounds[i][0] == "C"
            cell[1] += 1
    return {c: (k, n) for c, (k, n) in tally.items()}


def main() -> None:
    print("| text | after D, C | after C, C | after C, D | after D, D |")
    print("|---|---|---|---|---|")
    for text in TEXTS:
        row = counts(text, "custom")
        print(f"| {text} | " + " | ".join(f"{k}/{n}" for k, n in row.values()) + " |")
    base = [counts(t, "baseline") for t in TEXTS]
    pooled = [
        f"{sum(b[c][0] for b in base)}/{sum(b[c][1] for b in base)}" for c in CONTEXTS
    ]
    print("| no constitution (nine runs) | " + " | ".join(pooled) + " |")


if __name__ == "__main__":
    main()
