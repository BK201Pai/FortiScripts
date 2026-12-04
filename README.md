# FortiScripts

Custom scripts for my needs: FortiManager API tooling and FortiGate TCL scripts.

## Requirements

- Python 3.8 or newer for the `.py` scripts
- `pip install -r requirements.txt`

## Scripts

### `FMG/API/reassignVariableMapping.py`

Moves every FortiManager variable that is still mapped to the `global` device
scope to another VDOM, keeping the original variable OIDs.

```
reassignVariableMapping.py <host> <user> [password] <adom> <vdom_to_assign> [-v]
```

The ADOM workspace is locked while the change runs and is always unlocked
again. If a single variable cannot be reassigned, the ADOM is **not**
committed: the failures are listed and the exit code is `1`, so a partial
change never goes live.

### `FMG/API/revisionDiffAdom.py`

Lists the objects that differ between the current configuration of an ADOM and
one of its stored revisions.

```
revisionDiffAdom.py <host> <user> [password] <adom> <revision_id> [-o changed.csv] [-v]
```

FortiManager builds the diff asynchronously, so the script polls
`/cache/diff/get/summary` until it reports 100%. The polling is bounded (120
attempts, one second apart) and fails with a message instead of looping
forever. Without `-o` the changed object names are printed one per line.

### `Generic/AddTimestamp.py`

Prefixes every line of a FortiGate log with the timestamp it was written at, in
`[YYYY-MM-DD-HH-MM-SS]` form, taken from the `execute date` / `execute time`
output inside the log. A log that contains several command runs keeps one
timestamp per run.

```
AddTimestamp.py                  # every *.log in the current directory
AddTimestamp.py *.log -o out/    # explicit files, output elsewhere
```

Each input `foo.log` is written to `foo.log-converted.txt`. Logs without an
`execute date` / `execute time` block are still converted and reported on
stderr.

### `FMG/TCL/SCEP-ClusterSANDNS.tcl`

FortiManager TCL script that builds an `execute vpn certificate local generate`
SCEP request whose SAN contains the serial number of every FortiGate in the HA
cluster. The `\n` separators work around the 70 character limit FortiManager
imposes on TCL scripts.

Fill in the parameters at the top of the file before running it; the script
stops with a clear error when a placeholder was left untouched, when the
hostname cannot be read, or when no serial number is found. On a standalone
FortiGate (no HA cluster) it falls back to the serial reported by
`get system status`.

## Common options

The FortiManager scripts share a small JSON-RPC helper (`FMG/API/fmg_api.py`)
and the same conventions:

| Option | Meaning |
| --- | --- |
| `password` | Optional. Omit it to read `FMG_PASSWORD` from the environment or get prompted, which keeps the password out of the process list and the shell history |
| `--verify-tls` | Verify the FortiManager certificate. Off by default because FortiManager ships a self-signed one |
| `--timeout` | Per-request timeout in seconds, default 30 |
| `-v`, `--verbose` | Print what the script is doing |

```bash
export FMG_PASSWORD='...'
python FMG/API/reassignVariableMapping.py fmg.example.com admin root myvdom -v
```

## License

MIT, see [LICENSE](LICENSE).
