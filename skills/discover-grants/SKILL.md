---
name: discover-grants
description: Searches the web for grant opportunities matching a nonprofit's profile, scores each on fit, and records qualifying grants in the org's grant ledger. Use when the user asks to find grants for their nonprofit, run grant discovery, search for funding opportunities, or asks "what grants can we apply for".
argument-hint: "[profile.yaml]"
allowed-tools: WebSearch, WebFetch, Read, Bash(python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py *)
---

# Discover Grants

Search the web for grant opportunities that match a nonprofit's profile, score each one on fit, and record qualifying grants in the org's grant ledger via the plugin's helper CLI. All data paths (`profiles/`, `ledger/`, `seeds/`, `outputs/`) resolve against the user's current working directory — the org's data lives with the org, not with the plugin.

## 1. Load the nonprofit profile

- If a profile path was given as the argument (`$ARGUMENTS`), Read that YAML file.
- If no argument was given, look for `*.yaml` files under `profiles/` in the current working directory. If there is exactly one candidate, use it. If there is more than one, ask the user which profile to use before doing anything else.

Read the whole profile. The mission, focus areas, headquarters and service areas, programs, populations served, and budget drive both the search plan and the fit scoring — refer back to it constantly.

## 2. Load the existing ledger and seeds

Run both commands before searching, so already-known grants are never re-added:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py seed --profile <profile>
python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py list --profile <profile>
```

- `seed` imports `seeds/<OrgSlug>.yaml` if present; a missing default seed file is harmless (it reports `no_seed_file`).
- `list` prints a JSON array of every known grant. Never re-add any URL that appears in this list, whatever its status.

## 3. Run a systematic web search sweep

Run **12–15 distinct WebSearch queries**, covering all of these angles:

- **Program areas** — one query per major area (e.g. arts, youth workforce, community development)
- **Geographic terms** — city, county, state as separate queries, and "national" as its own angle
- **Population served** — e.g. BIPOC, youth, artists, underserved communities
- **Specific grant types** — e.g. festival grants, arts education, civic engagement
- **Foundations and government funders** likely to care about this mission — search for them by name or type

Derive the concrete queries from this org's profile (its focus areas, service areas, and populations), and include the current year where it helps surface open cycles. Do not add grants that are clearly ineligible: wrong geography, wrong org type, or expired deadlines with no renewal listed.

## 4. Verify each promising result

WebFetch each promising result to get the full grant details, eligibility requirements, and deadlines **before** adding anything to the ledger. Search snippets alone are not enough to score fit or confirm eligibility.

## 5. Score fit

Score each verified grant 1–10 per the rubric in [`../_shared/fit-scoring.md`](../_shared/fit-scoring.md) — it defines the score bands and the add threshold.

## 6. Record qualifying grants

For every grant scoring **6 or above**, run:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py add --profile <profile> \
  --url <url> --title <title> --funder <funder> --fit <n> \
  [--deadline D] [--amount-min N] [--amount-max N] \
  [--description S] [--focus-area A (repeatable)] \
  --notes <notes>
```

- Quote string arguments for the shell (titles, funders, and notes contain spaces).
- Capture the notes fields per the rubric's "What to capture in notes" checklist in [`../_shared/fit-scoring.md`](../_shared/fit-scoring.md).
- The CLI prints `{"result": "added"|"already_exists", "grant_id": ...}` and dedups by URL automatically, so a duplicate add is safe — but do not knowingly re-add URLs from step 2.

## 7. Summarize

Finish with a short summary of what was added: the count, plus each grant's title and fit score. Suggest running `/granted:grant-status` to review the ledger or `/granted:draft-application` to start drafting.
