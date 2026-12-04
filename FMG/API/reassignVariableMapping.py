#!/usr/bin/env python3
"""Re-point every FortiManager variable mapping in an ADOM to one VDOM.

Variables that are still mapped to the ``global`` device scope are moved to
``vdom_to_assign`` while keeping their original OIDs; nothing else in the ADOM
is touched. The ADOM workspace is locked for the duration of the change and is
always unlocked again, even when a single variable fails.
"""

import argparse
import json
import sys

from fmg_api import DEFAULT_TIMEOUT, PASSWORD_ENV_VAR, FmgClient, FmgError, password_from_env_or_prompt

DESCRIPTION = """\
Reassign every variable whose mapping still points at the global device scope
to another VDOM, keeping the original variable OIDs.

USAGE:
    reassignVariableMapping.py <host> <user> [password] <adom> <vdom_to_assign>
"""


def load_variables(client, adom):
    """Return the ``_fmgvar`` export of ``adom`` as a dict."""
    result = client.exec_(f"/pm/config/adom/{adom}/_fmgvar/export")
    payload = result.get("data") or {}
    raw = payload.get("data")
    if not raw:
        return {"variables": []}
    return json.loads(raw)


def reassign_variables(client, adom, vdom_to_assign, variables, verbose=False):
    """Move global-scope mappings to ``vdom_to_assign``.

    Returns one human readable message per failure. Nothing is committed when
    at least one variable could not be reassigned, so a partial change never
    goes live.
    """
    failures = []
    client.exec_(f"/dvmdb/adom/{adom}/workspace/lock")
    try:
        for variable in variables.get("variables", []):
            name = variable.get("name")
            for mapping in variable.get("mapping", []):
                if mapping.get("vdom") != "":
                    continue
                device = mapping.get("device")
                url = (
                    f"/pm/config/adom/{adom}/obj/fmg/variable/{name}"
                    f"/dynamic_mapping/{device}/global/_scope"
                )
                try:
                    client.set_(url, [{"name": device, "vdom": vdom_to_assign}])
                except FmgError as exc:
                    failures.append(f"{name} on {device}: {exc}")
                    continue
                if verbose:
                    print(f"reassigned {name} on {device} -> {vdom_to_assign}")
        if not failures:
            client.exec_(f"/dvmdb/adom/{adom}/workspace/commit")
    finally:
        try:
            client.exec_(f"/dvmdb/adom/{adom}/workspace/unlock")
        except FmgError:
            pass
    return failures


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
    parser.add_argument("adom", help="ADOM holding the variables")
    parser.add_argument("vdom_to_assign", help="VDOM the variables must be mapped to")
    parser.add_argument("-v", "--verbose", action="store_true", help="print every reassignment")
    parser.add_argument("--verify-tls", action="store_true", help="verify the FortiManager certificate")
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT,
        help=f"per-request timeout in seconds (default: {DEFAULT_TIMEOUT})",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    password = password_from_env_or_prompt(args.password)
    failures = []
    try:
        with FmgClient(args.host, timeout=args.timeout, verify_tls=args.verify_tls) as client:
            client.login(args.user, password)
            variables = load_variables(client, args.adom)
            failures = reassign_variables(
                client, args.adom, args.vdom_to_assign, variables, verbose=args.verbose
            )
    except FmgError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if failures:
        print(f"nothing was committed, {len(failures)} variable(s) failed:", file=sys.stderr)
        for failure in failures:
            print(f"  {failure}", file=sys.stderr)
        return 1

    print(f"all variable mappings now point at {args.vdom_to_assign}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
