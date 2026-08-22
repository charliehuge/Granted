# Granted

An AI agent that finds grant opportunities for your nonprofit and drafts the applications — delivered as a **Claude Code plugin**.

No API keys. No config files. No servers. If you have [Claude Code](https://claude.com/claude-code), you have everything you need.

## Install

You'll need:

- [Claude Code](https://claude.com/claude-code) — a subscription/session is all you need
- Python 3.10+ — any stock install works; the plugin's bundled helper CLI uses only the standard library, so there is nothing to `pip install`

Inside any Claude Code session, install straight from GitHub — no clone required:

```
/plugin marketplace add charliehuge/granted
/plugin install granted@granted
```

The skills are now available in every Claude Code session. To pick up new versions later, run `/plugin marketplace update granted`.

## Set up your org

Start Claude Code **in the folder where your nonprofit's data should live** — everything Granted creates (profile, ledger, drafts) is written there, not to the plugin:

```bash
mkdir -p ~/orgs/my_org && cd ~/orgs/my_org
claude
```

Then run:

```
/granted:create-profile
```

Claude interviews you about your org — mission, programs, geography, impact data, and your best answers from past grant applications — and writes a validated `profiles/<org>.yaml`. Only name, mission, and headquarters are required, but the more detail you give (especially past answers), the better the matches and drafts.

Your org's data never leaves your folder, and nothing org-specific is committed to this repo.

## Find, review, draft

```
/granted:discover-grants       # sweep the web; verified matches scoring 6+/10 land in your ledger
/granted:grant-status          # review what was found
/granted:draft-application     # draft every new grant into outputs/
```

You don't have to memorize the slash commands — plain language ("find grants for my nonprofit", "draft the new grants") triggers the right skill.

Discovery runs ~12–15 targeted web searches, fetches each promising grant page to verify eligibility and deadlines, and records everything scoring 6+ on a 1–10 fit rubric in your ledger (`ledger/<OrgSlug>.json`). The ledger persists between runs, so grants are never rediscovered or re-drafted. If you already know grants you want to apply to, list them in `seeds/<OrgSlug>.yaml` (format: [`seeds/example.yaml`](seeds/example.yaml)) and discovery imports them first.

Drafting fetches each grant page, detects whether it wants a structured Q&A or a narrative proposal, and writes a complete tailored draft to `outputs/` as Markdown — ready to paste into a portal, Google Doc, or Word file. Each draft ends with Agent Notes flagging anything that needs your attention. **Every draft needs human review before submission** — verify eligibility, numbers, and word limits against the funder's actual application.

To manage the ledger afterwards, just ask Claude — "mark the Acme grant as submitted", "skip the Foo Foundation grant" — and it updates the status (`new` → `drafted` → `submitted`, or `rejected`/`skipped` to exclude a grant from future runs).

Running Granted for more than one nonprofit? Give each org its own folder and start Claude Code there — one plugin install serves any number of orgs.

## Development

To hack on the plugin itself, clone this repo and load it directly:

```bash
git clone https://github.com/charliehuge/granted
cd granted
pip install -e ".[dev]"      # the helper CLI package plus pytest and ruff
pytest                       # run the tests
ruff check                   # lint
claude plugin validate .     # validate the plugin manifest, skills, and marketplace
claude --plugin-dir .        # load the plugin from this checkout
```

See [CLAUDE.md](CLAUDE.md) for the codebase guide and [CONTEXT.md](CONTEXT.md) for domain context. Free and open source under GPL-3.0.
