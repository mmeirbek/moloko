"""The search behind ``fs_grep``, run as a separate process (``python -I grep_worker.py``).

Python's ``re`` has no timeout, and a pattern like ``(a+)+$`` can backtrack for hours. The
tool kills this process when its time is up, so a bad pattern costs seconds, not a worker.
Standard library only: it runs isolated, without the app on its path.

Input (JSON on stdin): root, base, pattern, ignore_case, name_re, name_only, max_results,
max_file_bytes, skip_dirs. Output (JSON on stdout): matches, truncated, skipped_binary,
skipped_large.
"""

from __future__ import annotations

import json
import os
import re
import stat
import sys
from pathlib import Path, PurePosixPath

MAX_LINE = 300


def files(base: Path, skip: set[str]) -> list[Path]:
    if not base.is_dir():
        return [base]
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in skip)
        out.extend(Path(dirpath) / f for f in sorted(filenames))
    return out


def main() -> None:
    job = json.load(sys.stdin)
    root, base = Path(job["root"]), Path(job["base"])
    rx = re.compile(job["pattern"], re.IGNORECASE if job["ignore_case"] else 0)
    name_rx = re.compile(job["name_re"]) if job["name_re"] else None
    limit, max_bytes = job["max_results"], job["max_file_bytes"]
    matches: list[str] = []
    skipped_binary = skipped_large = 0
    truncated = False
    for path in files(base, set(job["skip_dirs"])):
        rel = str(PurePosixPath(path.relative_to(root)))
        if name_rx and not name_rx.fullmatch(
            path.name if job["name_only"] else str(PurePosixPath(path.relative_to(base)))
        ):
            continue
        st = os.lstat(path)
        if not stat.S_ISREG(st.st_mode):  # never follow a link out of the workspace
            continue
        if st.st_size > max_bytes:
            skipped_large += 1
            continue
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as fh:
            data = fh.read(max_bytes + 1)
        if b"\x00" in data[:8192]:
            skipped_binary += 1
            continue
        for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
            if rx.search(line):
                if len(matches) >= limit:
                    truncated = True
                    break
                matches.append(f"{rel}:{number}:{line[:MAX_LINE]}")
        if truncated:
            break
    json.dump(
        {
            "matches": matches,
            "truncated": truncated,
            "skipped_binary": skipped_binary,
            "skipped_large": skipped_large,
        },
        sys.stdout,
    )


if __name__ == "__main__":
    main()
