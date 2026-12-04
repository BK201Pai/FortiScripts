#!/usr/bin/env python3
"""Prefix every FortiGate log line with the timestamp it was written at.

The timestamp has the form ``[YYYY-MM-DD-HH-MM-SS]`` and is taken from the
``execute date`` / ``execute time`` output found in the log itself, so a log
that contains several command runs keeps one timestamp per run.

Both header blocks are consumed while scanning, exactly like the original
script did, and every other line is prefixed with the timestamp that was
current at that point.
"""

import argparse
import sys
from pathlib import Path

DATE_MARKER = "current date is"
TIME_MARKER = "current time is"
SUFFIX = "-converted.txt"


def consume_timestamp(lines, index, marker):
    """Read forward from ``index`` until ``marker`` is found.

    Returns the value behind the marker plus the index of the following line.
    Hitting the end of the file simply stops the scan: the old
    ``while "current time is" not in line[0]`` loop kept re-reading the empty
    string at EOF and never terminated on a log that was cut short.
    """
    while index < len(lines):
        line = lines[index]
        index += 1
        if marker in line and ":" in line:
            return line.split(":", 1)[1].strip(), index
    return "", index


def convert(path, out_path=None):
    """Write ``path`` to ``out_path`` with a timestamp in front of each line.

    Returns ``(out_path, timestamps_found)`` so the caller can warn about logs
    that carry no ``execute date`` / ``execute time`` block at all.
    """
    path = Path(path)
    out_path = Path(out_path) if out_path else Path(str(path) + SUFFIX)
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()

    day = ""
    moment = ""
    converted = []
    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        if "execute time" in line:
            moment, index = consume_timestamp(lines, index, TIME_MARKER)
            continue
        if "execute date" in line:
            day, index = consume_timestamp(lines, index, DATE_MARKER)
            continue
        converted.append(f"[{day}-{moment}] {line}")

    out_path.write_text("\n".join(converted) + "\n", encoding="utf-8")
    return out_path, bool(day and moment)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Add timestamps to FortiGate log lines.",
    )
    parser.add_argument(
        "files",
        nargs="*",
        help="logs to convert (default: every *.log in the current directory)",
    )
    parser.add_argument("-o", "--output-dir", help="write the converted logs to this directory")
    parser.add_argument("-v", "--verbose", action="store_true", help="print each written file")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    paths = [Path(name) for name in args.files] if args.files else sorted(Path.cwd().glob("*.log"))
    if not paths:
        print("no .log files found", file=sys.stderr)
        return 1

    output_dir = Path(args.output_dir) if args.output_dir else None
    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)

    status = 0
    for path in paths:
        if not path.is_file():
            print(f"skipping {path}: not a file", file=sys.stderr)
            status = 1
            continue
        out_path = output_dir / (path.name + SUFFIX) if output_dir else None
        written, found = convert(path, out_path)
        if not found:
            print(f"warning: {path} has no execute date/time block", file=sys.stderr)
        if args.verbose:
            print(f"{path} -> {written}")
    return status


if __name__ == "__main__":
    sys.exit(main())
