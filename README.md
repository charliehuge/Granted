# Granted

An AI agent that finds grant opportunities for your nonprofit and drafts the applications — delivered as a **Claude Code plugin**.

No API keys. No config files. No servers. If you have [Claude Code](https://claude.com/claude-code), you have everything you need.

---

## How it works

Granted runs inside Claude Code. Claude does the thinking — searching the web, judging fit, writing prose — guided by four skills that encode grant-writing expertise. A small bundled helper CLI does the bookkeeping, so every grant you find and draft is tracked in a tidy per-org ledger.

1. **Fill out your profile once** — `profiles/my_org.yaml` describes your nonprofit: mission, programs, geography, impact data, and a library of your best past grant answers. The `/granted:create-profile` skill will interview you and write it for you.

2. **Run discovery** — Claude sweeps the web with 12–15 targeted searches, fetches each promising grant page to verify eligibility and deadlines, scores fit on a 1–10 rubric, and records everything scoring 6+ in your grant ledger.

3. **Review the ledger** — check what was found, skip anything you don't want.

4. **Run drafting** — for each new grant, Claude fetches the page, detects whether it wants a structured Q&A or a narrative proposal, and drafts a complete tailored application.

5. **Review and submit** — drafts are saved as Markdown files, ready to paste into Google Docs, Word, a grant portal, or a PDF. **Every draft needs human review before submission** — verify eligibility, numbers, and word limits against the funder's actual application.

---

## Quick start

### Requirements

- [Claude Code](https://claude.com/claude-code) — a subscription/session is all you need
- Python 3.10+ with `pydantic` and `pyyaml` (used by the plugin's bundled helper CLI): `pip install pydantic pyyaml`, or `pip install -r requirements.txt` from the checkout

### Install

```bash
git clone <this-repo>
```

Then start Claude Code **from the folder where you want your nonprofit's data to live** (this can be the checkout itself, or a separate folder/repo per org — see below):

```bash
claude --plugin-dir /path/to/Granted
```

That's it. A marketplace listing is planned; for now, loading from a local checkout is the way.

### Create your nonprofit profile

Inside Claude Code, run:

```
/granted:create-profile
```

Claude interviews you about your org and writes a validated `profiles/my_org.yaml`. Prefer editing YAML directly? Copy `profiles/template.yaml` instead — it documents every field, and `profiles/example.yaml` is a complete reference. The more detail you provide, the better the grant matches and drafts will be.

> **Privacy note:** Real org profiles, seed files, ledgers, and drafts are gitignored in this repo by default. Only `template.yaml` and the fictional `example.yaml` are committed. Your org's data stays on your machine.

### Find, review, draft

```
/granted:discover-grants       # sweep the web, record matches in the ledger
/granted:grant-status          # review what was found
/granted:draft-application     # draft every new grant into outputs/
```

You don't have to memorize the slash commands — just asking in plain language ("find grants for my nonprofit", "draft the new grants") triggers the right skill automatically.

---

## The four skills

### `/granted:create-profile`

Conversational onboarding. Claude asks about your org in small, natural groups — identity, mission, programs, geography, financials, impact data, past grant answers — then writes a validated `profiles/<org>.yaml`. Skip anything you don't know; only name, mission, and headquarters are required.

### `/granted:discover-grants [profile.yaml]`

Systematic grant discovery. Claude loads your profile and any pre-seeded grants, then runs ~12–15 distinct web searches covering your program areas, geography, populations served, grant types, and likely funders. Each promising result is fetched and verified — search snippets alone are never trusted — then scored 1–10 for fit. Grants scoring 6+ are recorded in your ledger with notes on why they fit, open eligibility questions, and a suggested ask.

**Optional: pre-seed known grants.** If you already know of grants you want to apply to, copy `seeds/example.yaml` to `seeds/<OrgSlug>.yaml` and list them there. Discovery imports your seed file first, then sweeps the web for more.

### `/granted:draft-application [profile.yaml]`

Drafts every grant with status `new` in your ledger, strictly one at a time. For each grant, Claude fetches the grant page, detects the format — **structured** (specific questions and word limits, answered directly) or **narrative** (a letter of inquiry or open proposal) — writes a complete tailored draft grounded in your profile and `previous_answers`, saves it to `outputs/`, and marks the grant `drafted`. If a run is interrupted, undrafted grants simply stay `new` and the next run picks them up cleanly.

### `/granted:grant-status [profile.yaml]`

A read-only summary of your ledger, grouped by status — titles, funders, fit scores, deadlines, and draft paths. It also shows how to exclude a grant from future runs (mark it `skipped`, or `rejected` if it turned out not to be a fit).

---

## Grant ledger statuses

Each org's ledger lives at `ledger/<OrgSlug>.json` and persists between runs, so grants are never rediscovered or re-drafted.

| Status | Meaning |
|---|---|
| `new` | Discovered, not yet drafted |
| `drafting` | Exists in the schema but is no longer pre-marked — drafting flips grants straight from `new` to `drafted`, one at a time |
| `drafted` | Draft saved in `outputs/` — ready for your review |
| `submitted` | You've submitted the application |
| `rejected` | Not a fit or deadline passed — skipped on future runs |
| `skipped` | Manually excluded |

Statuses are changed through the plugin's helper CLI rather than by hand-editing the JSON — just ask Claude ("mark the Acme grant as submitted") and it runs the update for you.

---

## Profile structure

Your `profiles/my_org.yaml` is Claude's source of truth. Key sections:

| Section | Purpose |
|---|---|
| `name`, `mission`, `focus_areas` | Core identity for grant matching |
| `headquarters_state`, `service_areas` | Geographic eligibility matching |
| `annual_budget`, `programs` | Program-level matching and budget narratives |
| `key_statistics`, `people_served_annually` | Impact data used throughout applications |
| `previous_answers` | **Your content library** — reusable Q&A from past applications |

The `previous_answers` section is the most powerful part. Every time you complete a grant application, add your best answers here with tags. Claude draws from them when drafting, so your library improves over time.

Common tags: `mission`, `need`, `outcomes`, `evaluation`, `sustainability`, `budget`, `staff`, `equity`, `BIPOC`, `youth`, `community`

---

## Output files

Drafts are saved to `outputs/` as `YYYYMMDD_HHMMSS_<Grant Title>.md`:

```markdown
# Grant Application Draft: [Grant Title]

**Funder:** ...
**Deadline:** ...
**Amount Requested:** $...
**Applicant:** Your Org Name
**Grant ID:** https://...

---

## Executive Summary
...

## Organization Background
...

[etc.]

---

## Agent Notes
[Internal notes — do not include in submission]
```

The Agent Notes flag anything that needs your attention: sections to review, eligibility uncertainties, assumptions made. Copy the content into your submission portal, Google Doc, or Word file. Personalize before submitting — Claude produces a strong first draft; your team adds the finishing touches.

---

## Using with multiple organizations

All data — profiles, seeds, ledger, outputs — lives in the folder where you run Claude Code, not in the plugin. So each nonprofit can keep its data in its own folder (or its own private repo):

```bash
cd ~/orgs/connect_beyond && claude --plugin-dir /path/to/Granted
cd ~/orgs/asheville_skate && claude --plugin-dir /path/to/Granted
```

Each org gets its own profile (`profiles/`), ledger (`ledger/<OrgSlug>.json`), and seed file (`seeds/<OrgSlug>.yaml`). Outputs go to that folder's `outputs/`, namespaced by timestamp and grant title. You can also keep multiple profiles in one folder — the skills accept a profile path as an argument and will ask which org you mean if several exist.

---

## Sharing with other nonprofits

This tool is free and open source (GPL-3.0). To use it for a new org:

1. Clone this repository (once, anywhere)
2. Start Claude Code in the new org's data folder with `claude --plugin-dir /path/to/Granted`
3. Run `/granted:create-profile`, then `/granted:discover-grants`

No org-specific data is committed to this repo, and there are no keys or accounts to set up beyond Claude Code itself. Each nonprofit maintains its own profile, seed file, ledger, and drafts locally.

---

## Development

Want to hack on the plugin itself? The helper CLI is a small Python package:

```bash
pip install -e ".[dev]"      # dev setup: the package plus pytest and ruff
pytest                       # run the tests
ruff check                   # lint
claude plugin validate .     # validate the plugin manifest and skills
```

(`requirements.txt` is the minimal runtime + pytest set, for users who just want to run the plugin — dev work needs the editable `".[dev]"` install above.)

See [CLAUDE.md](CLAUDE.md) for the codebase guide and [CONTEXT.md](CONTEXT.md) for domain context.
