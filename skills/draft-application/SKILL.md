---
name: draft-application
description: Drafts a complete, tailored grant application for every 'new' grant in the org's ledger and saves each one as a Markdown draft. Use when the user says "draft grant applications", "write my proposals", "draft the new grants", or otherwise asks to write or draft applications for discovered grants.
argument-hint: "[profile.yaml]"
allowed-tools: WebFetch, Read, Write, Bash(python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py *)
---

# Draft Grant Applications

Draft a complete, tailored application for every grant with status `new` in the org's ledger, saving each one as Markdown as you go.

`${CLAUDE_PLUGIN_ROOT}` is set by Claude Code to this plugin's root directory. All data paths (`profiles/`, ledger, `outputs/`) resolve against the user's current working directory, not the plugin directory.

## 1. Load the profile

- If the user passed an argument, treat it as the path to the nonprofit profile YAML.
- Otherwise look under `profiles/` in the current working directory. If exactly one profile exists, use it; if several, ask the user which one.
- Read the profile. Pay particular attention to:
  - Org facts: mission, programs, outcomes, key statistics, budget, staff, history, partnerships.
  - `previous_answers` — a library of reusable answers from past applications, each tagged (mission, need, outcomes, evaluation, sustainability, budget, staff). These are your best raw material: adapt them to each funder rather than writing from scratch.

## 2. Get the grants to draft

Run:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py list --profile <profile> --status new
```

This prints a JSON array of ledger entries (`grant_id`, `url`, `title`, `funder`, `deadline`, amounts, fit notes). If the array is empty, tell the user there are no new grants to draft — run `/granted:discover-grants` first — and stop.

## 3. Draft each grant — one at a time

Process grants strictly one at a time: draft one grant fully and save it before starting the next. Never pre-mark grants as in-progress, and never batch the saves at the end. This is a deliberate design decision: if a run is interrupted, every remaining grant must still be in status `new` so a re-run picks it up cleanly. (The old implementation bulk-marked everything `drafting` up front, and grants got stuck there when runs were interrupted.)

For each grant:

### a. Fetch the full grant details

WebFetch the grant's `url`. Extract the funder's stated priorities, eligibility criteria, specific application questions, word or character limits, deadline, and award amounts.

### b. Detect the application format

- **STRUCTURED** — the page lists specific numbered questions, word/character limits, or named fields. Answer each question directly and completely.
- **NARRATIVE** — the page describes the funder's priorities with no specific questions. Write a compelling letter of inquiry or proposal.

### c. Write the draft

Follow the principles and section guidance in [`../_shared/writing-principles.md`](../_shared/writing-principles.md). Ground every claim in the profile data, and adapt the most relevant `previous_answers` (match by their tags) to each section.

### d. Save the draft

Build a JSON object mapping section names to drafted text — keys follow the format rules in [`../_shared/writing-principles.md`](../_shared/writing-principles.md) (the funder's exact question wording for STRUCTURED, section names for NARRATIVE).

Write the JSON to a temp file and pass it with the `@` prefix (or pipe it to stdin using `--sections -`):

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py save-draft \
  --profile <profile> \
  --grant-id <grant_id> \
  --title <title> \
  --funder <funder> \
  --sections @<tmpfile>.json \
  [--amount N] [--deadline D] \
  --notes <notes>
```

Use `--notes` to flag agent uncertainties: sections needing human review, eligibility uncertainties, and any assumptions you made. This one command writes `outputs/<timestamp>_<title>.md` AND flips the ledger entry to `drafted` in a single step — do not run a separate status update.

Confirm the command succeeded (it prints the draft path) before moving on to the next grant.

## 4. Summarize

When all grants are drafted, report:

- How many drafts were written, with the file path of each.
- Any flagged uncertainties or sections needing attention, per grant.

Remind the user that every draft needs human review before submission — verify eligibility, numbers, and word limits against the funder's actual application portal.
