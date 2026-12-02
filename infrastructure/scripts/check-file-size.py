#!/usr/bin/env python3
"""Source files stay under a line limit; files already over it may only shrink.

Agents read big files in slices and miss distant state, cleanup or fallback paths. Files that were
over the limit when this check was added are pinned in file-size-baseline.json with their size then.

  infrastructure/scripts/check-file-size.py           check (CI)
  infrastructure/scripts/check-file-size.py --update  lower or drop baseline entries after a file shrank
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

LIMIT = 1000
ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "infrastructure" / "file-size-baseline.json"
EXTENSIONS = {".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".swift", ".sh"}
# Generated from the OpenAPI schema; nobody edits it by hand.
EXCLUDED = {"packages/shared-types/src/api.gen.ts"}


def tracked_sizes() -> dict[str, int]:
    files = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.split("\0")
    sizes: dict[str, int] = {}
    for name in files:
        path = ROOT / name
        if not name or name in EXCLUDED or path.suffix not in EXTENSIONS or not path.is_file():
            continue
        with path.open("rb") as handle:
            sizes[name] = sum(1 for _ in handle)
    return sizes


def main() -> int:
    baseline: dict[str, int] = json.loads(BASELINE.read_text()) if BASELINE.exists() else {}
    sizes = tracked_sizes()

    if "--update" in sys.argv[1:]:
        updated = {
            name: min(pinned, sizes[name])
            for name, pinned in baseline.items()
            if sizes.get(name, 0) > LIMIT
        }
        BASELINE.write_text(json.dumps(dict(sorted(updated.items())), indent=2) + "\n")
        print(f"baseline: {len(updated)} file(s) over {LIMIT} lines")
        return 0

    problems: list[str] = []
    for name, lines in sorted(sizes.items()):
        pinned = baseline.get(name)
        if lines > LIMIT and pinned is None:
            problems.append(f"{name}: {lines} lines, the limit is {LIMIT}. Split it by responsibility.")
        elif pinned is not None and lines > pinned:
            problems.append(f"{name}: grew from {pinned} to {lines} lines; oversized files may only shrink.")
    for name, pinned in sorted(baseline.items()):
        lines = sizes.get(name, 0)
        if lines < pinned:
            problems.append(
                f"{name}: shrank to {lines} lines (baseline {pinned}). Run "
                "infrastructure/scripts/check-file-size.py --update and commit the baseline."
            )

    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
