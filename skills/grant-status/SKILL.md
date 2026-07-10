---
name: grant-status
description: Shows the org's grant ledger grouped by status (new, drafting, drafted, submitted, rejected, skipped). Use when the user says "show my grant ledger", "what's the status of my grants", or asks where their grant applications stand.
argument-hint: "[profile.yaml]"
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py *)
---

# Grant Status

Read-only review of the org's grant ledger.

1. Determine the profile path: use the argument if one was given; otherwise look for a profile YAML under `profiles/` in the current working directory (if several exist, ask which org). Then run:

   ```
   python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py status --profile <profile>
   ```

   Present the grouped-by-status ledger to the user.

2. Mention that a grant can be excluded from future runs with:

   ```
   python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py update --profile <profile> --grant-id <id> --status skipped
   ```

   (or `--status rejected` if it turned out not to be a fit).

3. If the ledger is empty, suggest running `/granted:discover-grants` to find grants.
