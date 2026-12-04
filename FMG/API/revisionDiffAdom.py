#!/usr/bin/env python3
"""Compare the current configuration of an ADOM with one of its revisions.

FortiManager builds the diff asynchronously: ``/cache/diff/start`` returns a
token, ``/cache/diff/get/summary`` reports progress and
``/cache/diff/get/detail/obj/all objs`` finally returns the changed objects.
The polling loop is bounded so a diff that never completes can no longer spin
against the appliance forever.
"""

import argparse
import csv
import sys
import time

from fmg_api import DEFAULT_TIMEOUT, PASSWORD_ENV_VAR, FmgClient, FmgError, password_from_env_or_prompt

POLL_ATTEMPTS = 120
POLL_INTERVAL = 1.0

DESCRIPTION = """\
List (or save to CSV) the objects that differ between the current configuration
of an ADOM and one of its stored revisions.

USAGE:
    revisionDiffAdom.py <host> <user> [password] <adom> <revision_id> [-o changed.csv]
"""


def wait_for_diff(client, token, attempts=POLL_ATTEMPTS, interval=POLL_INTERVAL):
    """Block until the diff reaches 100%.

    Gives up after ``attempts`` polls instead of hammering FortiManager
    forever when the diff can never complete (unknown revision, expired token).
    """
    percent = 0
    for _ in range(attempts):
        summary = client.exec_token("/cache/diff/get/summary", token).get("data") or {}
        try:
            percent = int(summary.get("percent", 0))
        except (TypeError, ValueError):
            percent = 0
        if percent >= 100:
            return percent
        time.sleep(interval)
    raise FmgError(f"diff stayed at {percent}% after {attempts} polls")


def get_revision_diff(client, adom, revision_id):
    """Return the list of objects changed between ``revision_id`` and the ADOM."""
    request = [{"dst": f"adom/{adom}", "src": f"adom/{adom}/revision/{revision_id}"}]
    started = client.exec_("/cache/diff/start", request).get("data") or {}
    token = started.get("token")
    if not token:
        raise FmgError("/cache/diff/start returned no diff token")
    wait_for_diff(client, token)
    detail = client.exec_token("/cache/diff/get/detail/obj/all objs", token).get("data") or []
    if not detail:
        return []
    return detail[0].get("data") or []


def changed_names(objects):
    """Pull the object names out of the diff detail payload."""
    names = []
    for entry in objects:
        if isinstance(entry, dict):
            name = entry.get("name") or entry.get("mkey")
            if name:
                names.append(name)
    return names


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=DESCRIPTION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("host", help="FortiManager address (IP or hostname)")
    parser.add_argument("user", help="FortiManager admin user")
    parser.add_argument(
        "password",
        nargs="?",
        help="admin password; omit it to read " + PASSWORD_ENV_VAR + " or get prompted",
    )
    parser.add_argument("adom", help="ADOM to look at")
    parser.add_argument("revision_id", help="revision id to compare the ADOM against")
    parser.add_argument("-o", "--output", help="write the changed names to this CSV file")
    parser.add_argument("--verify-tls", action="store_true", help="verify the FortiManager certificate")
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT,
        help=f"per-request timeout in seconds (default: {DEFAULT_TIMEOUT})",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="print polling progress")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    password = password_from_env_or_prompt(args.password)
    try:
        with FmgClient(args.host, timeout=args.timeout, verify_tls=args.verify_tls) as client:
            client.login(args.user, password)
            if args.verbose:
                print(f"comparing adom/{args.adom} against revision {args.revision_id}")
            objects = get_revision_diff(client, args.adom, args.revision_id)
    except FmgError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    names = changed_names(objects)
    if args.output:
        with open(args.output, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["name"])
            writer.writerows([[name] for name in names])
        print(f"wrote {len(names)} changed object(s) to {args.output}")
    else:
        for name in names:
            print(name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
