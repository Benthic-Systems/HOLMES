# config/

HOLMES configuration examples. Everything here is OFFLINE: no network, no
credentials, no transfer code, no account tokens, no save contents.

## example.json - a portable template

`example.json` is a TEMPLATE, not a runnable configuration. It declares the
single objective (O1, no weighted sum), the offline consent flag, the example
roster and the four example enemy scenarios.

The `frozen_data` paths contain the placeholder
`<ZEROSAIL_PART2_EVIDENCE>`. That is the location of the external frozen Atlas
Academy snapshot used for the static joins (class relations, card values,
quest phases, CE starting-gauge table, mechanics facts). **The snapshot is not
part of this repository** - it is a large research artifact kept externally -
so the template cannot run as shipped. The data-dependent tests are skipped
by design while it is unavailable; the synthetic tests always run.

## Running with a local snapshot

1. Copy `example.json` to a PRIVATE local file, preferably outside this
   repository (for example in your user temp directory). Do not commit machine
   paths.
2. Replace `<ZEROSAIL_PART2_EVIDENCE>` with the path to your frozen snapshot
   and adjust `roster_path` (relative paths resolve from the working
   directory; run from the repository root or use absolute paths).
3. Point the test suite or CLI at it:

   ```text
   # PowerShell
   $env:HOLMES_CONFIG = "C:\path\to\my-local-config.json"
   python -m unittest discover
   Remove-Item Env:\HOLMES_CONFIG

   # or directly
   python -m holmes.cli run --config C:\path\to\my-local-config.json
   ```

`HOLMES_CONFIG`, when set, is used by the data-dependent test modules instead
of `config/example.json`. Nothing is fetched at run time.

## Rules

- Never commit machine-specific paths or account data. `config/*.local.json`
  is git-ignored as a safety net.
- Never weaken the provenance pins in `holmes/atlas.py`: every consumed file
  must match its pinned SHA-256 or the loader refuses it.
- No creative writing of missing Atlas data: a field the snapshot does not
  provide stays UNKNOWN.
