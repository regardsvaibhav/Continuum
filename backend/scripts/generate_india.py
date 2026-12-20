"""Run locally or in a Batch worker. Output directories must be new. No cloud credentials required."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from continuum.synthetic.export import generate, verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["sample", "coverage", "compact", "full"], default="sample",
                        help="Odisha example, national smoke test, three sites per district, or all assortments")
    parser.add_argument("--days", type=int, help="Trailing days (1–1095). Defaults 35, 7, 90 or 1095 by profile.")
    parser.add_argument("--shard-index", type=int, default=0)
    parser.add_argument("--shard-count", type=int, default=1)
    parser.add_argument("--output", type=Path, help="Public release directory. Omit for validation only.")
    parser.add_argument("--verify", type=Path, help="Read back a release and check every row and history hash")
    parser.add_argument("--truth-output", type=Path, help="Separate restricted directory for evaluator use only")
    parser.add_argument("--format", dest="fmt", choices=["jsonl", "parquet"], default="jsonl")
    parser.add_argument("--telemetry", action="store_true", help="Include cold-store readings")
    try:
        args = vars(parser.parse_args())
        release = args.pop("verify")
        if release:
            print(json.dumps(verify(release), indent=2))
            return
        result = generate(**args)
    except (ValueError, ImportError, OSError) as exc:
        parser.error(str(exc))
    result.pop("districtCodes")
    if "historyFiles" in result:
        result["historyFiles"] = len(result["historyFiles"])
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
