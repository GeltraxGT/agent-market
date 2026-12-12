"""Benchmark: reputation-weighted market vs central planner (Slice B).

Runs both allocation modes at cheater fractions 0, 0.25 and 0.5 with the
same seed, task count and seller count, writes benchmarks/results.json and
prints a comparison table.

Usage: python3 benchmarks/bench.py [--seed N] [--tasks N] [--sellers N]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Allow running as a plain script from any directory: make the repo root
# importable without shadowing anything already on sys.path.
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.append(str(_REPO_ROOT))

from market.sim import run_simulation  # noqa: E402

CHEATER_FRACTIONS = (0.0, 0.25, 0.5)
MODES = ("market", "central")
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"


def run_benchmarks(seed: int = 42, n_tasks: int = 200,
                   n_sellers: int = 12) -> dict:
    """Run all mode/fraction combinations; return the results document."""
    results = []
    for fraction in CHEATER_FRACTIONS:
        for mode in MODES:
            run = run_simulation(
                seed=seed,
                n_tasks=n_tasks,
                n_sellers=n_sellers,
                cheater_fraction=fraction,
                mode=mode,
            )
            results.append({"cheater_fraction": fraction, **run})
    return {
        "seed": seed,
        "n_tasks": n_tasks,
        "n_sellers": n_sellers,
        "results": results,
    }


def format_table(document: dict) -> str:
    header = (
        f"{'cheaters':>8} {'mode':<8} {'done':>5} {'failed':>6} "
        f"{'cheated':>7} {'detected':>8} {'mean_cost':>9} "
        f"{'mean_ticks':>10} {'refunded':>8}"
    )
    lines = [
        f"Agent Market benchmark: seed={document['seed']} "
        f"tasks={document['n_tasks']} sellers={document['n_sellers']}",
        header,
        "-" * len(header),
    ]
    for run in document["results"]:
        lines.append(
            f"{run['cheater_fraction']:>8.2f} {run['mode']:<8} "
            f"{run['completed']:>5} {run['failed']:>6} "
            f"{run['cheated']:>7} {run['detected']:>8} "
            f"{run['mean_cost']:>9.2f} {run['mean_ticks']:>10.2f} "
            f"{run['escrow_refunded']:>8}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bench",
        description="Market vs central benchmark across cheater fractions.",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--tasks", type=int, default=200)
    parser.add_argument("--sellers", type=int, default=12)
    args = parser.parse_args(argv)

    document = run_benchmarks(
        seed=args.seed, n_tasks=args.tasks, n_sellers=args.sellers
    )
    RESULTS_PATH.write_text(
        json.dumps(document, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(format_table(document))
    print(f"\nWrote {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
