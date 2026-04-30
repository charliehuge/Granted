# Granted — Domain Context

AI-powered grant discovery and application drafting tool for nonprofits.

## Core Concepts

**Nonprofit Profile**
A YAML file describing a single nonprofit organization: mission, programs, impact data, geographic focus, and a library of previous grant answers. One file per org. The profile is the agent's primary knowledge base for evaluating fit and drafting applications. Stored in `profiles/` (gitignored for real orgs; only `template.yaml` and `example.yaml` are committed).

**Grant**
A funding opportunity offered by a Funder. Characterized by eligibility criteria, award amount range, deadline, focus areas, and application format. Grants are discovered via web search (Tavily) or pre-seeded by the user.

**Funder**
The organization offering the Grant — a foundation, government agency, corporation, or arts council. Each Funder has its own priorities, voice, and application format. Drafts must be tailored to each Funder's stated priorities, not just the nonprofit's generic narrative.

**Application Format**
How a Funder expects to receive an application. Two types:
- *Structured* — explicit numbered questions with word/character limits. The agent answers each question directly.
- *Narrative* — a letter of inquiry or open-ended proposal. The agent writes flowing long-form prose tailored to the Funder's priorities.
The agent infers which type applies from the grant page content. The guiding principle: **brevity that translates value** — concise always, but never at the expense of making the nonprofit's impact legible to the Funder.

**Application Draft**
The agent's output for a single Grant: either a structured Q&A response or a long-form narrative, saved as Markdown. Designed for easy copy-paste into Google Docs, Word, PDF, or online grant portals (Submittable, Fluxx, etc.).

**Grant Ledger**
A per-org JSON file (`ledger/<OrgSlug>.json`) that tracks every discovered Grant and its current status. Gitignored. Statuses:
- `new` — discovered, not yet evaluated or drafted
- `drafting` — agent is working on the application
- `drafted` — application draft saved, awaiting human review
- `submitted` — human has submitted the application
- `rejected` — not a fit, or deadline passed; skip on future runs
- `skipped` — human manually excluded

**Pre-seed List**
A per-org YAML file (`seeds/<OrgSlug>.yaml`) listing Grant URLs and statuses the user knows about before running discovery — from word of mouth, prior applications, or existing knowledge. Loaded into the Ledger before each discovery sweep. Gitignored.

**Discovery Sweep**
The `discover` command. Runs Tavily web searches using queries generated from the Nonprofit Profile (program areas, geography, focus areas, population served), fetches grant page content to extract details, and populates the Ledger with `new` entries. Skips grants already in the Ledger as `submitted`, `rejected`, or `skipped`.

**Drafting Run**
The `draft` command. For each `new` grant in the Ledger: fetches the grant page (if not already cached), evaluates fit against the Nonprofit Profile, and — for grants above a fit threshold — drafts a complete application and saves it to `outputs/`. Marks the Ledger entry as `drafted`.

## Key Constraints

- Real org profiles, pre-seed lists, ledgers, and output drafts are always gitignored. Only the template and a fictional example org are committed to the public repo.
- API keys live in `.env` only, never in committed files.
- The tool is CLI-first, manually triggered (no scheduling in v1).
- Discovery and drafting are separate commands so the user can review and prune the grant list before committing to drafting costs.