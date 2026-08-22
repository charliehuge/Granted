# Granted — Codebase Guide

AI-powered grant discovery and application drafting for nonprofits, packaged as a **Claude Code plugin**. Claude Code is the runtime; the repo ships skills (the expertise) plus a small deterministic helper CLI (the bookkeeping).

## Architecture

```
.claude-plugin/
  plugin.json           Plugin manifest (name "granted", version, GPL-3.0)
  marketplace.json      Marketplace manifest — lets users install without cloning
                        (/plugin marketplace add charliehuge/granted → /plugin install granted@granted)
skills/
  create-profile/       /granted:create-profile — interview → validated profile YAML
  discover-grants/      /granted:discover-grants — WebSearch sweep → fit-scored ledger entries
  draft-application/    /granted:draft-application — draft every `new` grant → outputs/
  grant-status/         /granted:grant-status — grouped ledger summary
  _shared/
    fit-scoring.md      1–10 fit rubric (add to ledger at 6+)
    writing-principles.md  Drafting guidance for structured + narrative formats
granted/                Helper CLI package (argparse; stdlib only — no third-party deps)
  models.py             Validated models: NonprofitProfile, LedgerEntry, GrantStatus, ApplicationDraft
  miniyaml.py           Strict YAML-subset loader/dumper for profiles and seeds
  ledger.py             Ledger load/save/add/update; LedgerError; org_slug()
  cli.py                CLI entry point: add, update, list, status, save-draft, seed
  drafts.py             Deterministic Markdown draft writer for outputs/
profiles/
  template.yaml         Profile template for new nonprofits (documents every valid field)
  example.yaml          Complete filled-out example (fictional org)
seeds/
  example.yaml          Pre-seed file format reference
outputs/                Generated application draft Markdown files (gitignored)
tests/                  pytest suite
```

## Key Design Decisions

**Claude Code is the runtime** — there is no agent loop, no API client, and no API keys in this repo. Skills use Claude Code's native WebSearch, WebFetch, Read, and Write tools; a user needs only a Claude Code session. The grant-writing expertise lives entirely in `skills/*/SKILL.md` and `skills/_shared/`.

**Deterministic CLI is the only ledger writer** — Claude reasons (searching, scoring, drafting) but never hand-edits the ledger JSON. Skills invoke `python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py <subcommand> ...` for every state mutation, so the ledger and draft files always have a consistent shape. `update` and `save-draft` exit non-zero on unknown grant IDs so a skill can't silently mutate the wrong entry.

**Per-grant drafting** — `draft-application` fully drafts and saves one grant before starting the next, and `save-draft` atomically writes the Markdown and flips the entry `new` → `drafted` in one command. Grants are never pre-marked `drafting`, so an interrupted run can't strand entries; the next run picks up remaining `new` grants cleanly.

**Data lives in the user's CWD** — all data paths (`profiles/`, `ledger/`, `seeds/`, `outputs/`) resolve against the current working directory, not the plugin root. A nonprofit keeps its data in its own folder/repo while the plugin lives elsewhere; one plugin checkout serves any number of orgs.

**Nonprofit profile as YAML** — structured but human-editable, validated on load by the stdlib models in `granted/models.py`. One file per nonprofit enables easy multi-org sharing.

**Zero runtime dependencies** — the helper CLI runs on any stock Python ≥3.10 with nothing pip-installed, so a user's machine needs only `python3`. YAML is parsed by `granted/miniyaml.py`, a strict subset loader that raises `MiniYamlError` (with a line number) on constructs outside the subset — anchors, tags, multi-line flow, tab indentation — rather than silently misreading a hand-edited file. CI runs `tests/zero_dep_smoke.py` on Python 3.10 with no install step to keep both claims true.

**Validation hardening:**
- `NonprofitProfile` rejects unknown keys — misspelled profile keys fail loudly instead of being silently dropped (the `create-profile` skill validates immediately after writing).
- `LedgerEntry.fit_score` is bounded 1–10 (`ge=1, le=10`).
- A corrupt or malformed ledger file raises `LedgerError` with a fix-or-delete message rather than being clobbered.
- `Ledger.update()` raises `KeyError` on unknown grant IDs; the CLI converts that to a non-zero exit.

## Development

```bash
pip install -e ".[dev]"      # dev setup: the package plus pytest and ruff
                             # (the CLI itself has no runtime deps; requirements.txt is just pytest)
pytest                       # run tests
ruff check                   # lint (config in pyproject.toml)
claude plugin validate .     # validate manifest + skills (must pass)
claude --plugin-dir .        # local dev: load the plugin from this checkout
```

For manual testing, run `claude --plugin-dir .` from a scratch directory so test profiles/ledgers don't land in the repo (they're gitignored regardless).

## Extending

- **New skill:** add `skills/<name>/SKILL.md` with YAML frontmatter (`name`, `description`, optional `argument-hint`, `allowed-tools`). Scope `allowed-tools` tightly — e.g. `Bash(python3 ${CLAUDE_PLUGIN_ROOT}/granted/cli.py *)` for CLI access. Shared guidance goes in `skills/_shared/`. Re-run `claude plugin validate .`.
- **New CLI subcommand:** add a `cmd_<name>` handler and a subparser in `granted/cli.py` (`build_parser()`), keeping it deterministic — validation and clear non-zero exits on bad input. Add tests.
- **New profile fields:** add them to `NonprofitProfile._fields` in `granted/models.py` **and** document them in `profiles/template.yaml` — unknown keys are rejected, so the model and template must stay in sync, and the `create-profile` skill reads the template to learn the field set.
- **New application sections or writing guidance:** edit `skills/_shared/writing-principles.md`.
- **Fit-scoring changes:** edit `skills/_shared/fit-scoring.md` (the discover-grants skill links to it).
