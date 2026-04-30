# Granted

An AI agent that finds grant opportunities for your nonprofit and drafts the applications.

**Powered by:** Claude (Anthropic) + Tavily web search

---

## How it works

1. **Fill out your profile once** — `profiles/my_org.yaml` describes your nonprofit: mission, programs, geography, impact data, and a library of your best past grant answers.

2. **Run discovery** — the agent searches the web systematically using dozens of targeted queries, fetches grant pages for full details, evaluates fit against your profile, and saves matches to a local grant ledger.

3. **Review the ledger** — check what was found, mark anything you want to skip.

4. **Run drafting** — for each new grant, the agent fetches the page, detects whether it wants a structured Q&A or a narrative proposal, and drafts a complete tailored application.

5. **Copy and submit** — drafts are saved as Markdown files, ready to paste into Google Docs, Word, a grant portal, or a PDF.

---

## Setup

### Requirements

- Python 3.11+
- An [Anthropic API key](https://console.anthropic.com) (Claude)
- A [Tavily API key](https://app.tavily.com) (web search — free tier available)

New to Tavily? See [docs/tavily-setup.md](docs/tavily-setup.md) for a plain-English intro and step-by-step setup.

### Install

```bash
git clone <this-repo>
cd Granted
pip install -r requirements.txt
```

### Configure

```bash
cp .env.example .env
```

Edit `.env` and add your API keys:

```
ANTHROPIC_API_KEY=your_key_here
TAVILY_API_KEY=tvly-your_key_here
```

### Create your nonprofit profile

```bash
cp profiles/template.yaml profiles/my_org.yaml
```

Open `profiles/my_org.yaml` and fill it out. The more detail you provide, the better the grant matches and drafts will be. See `profiles/example.yaml` for a complete reference.

> **Privacy note:** Real org profiles are gitignored by default. Only `template.yaml` and the fictional `example.yaml` are committed. Your org's data stays on your machine.

---

## Usage

### 1. Discover grants

```bash
python main.py discover profiles/my_org.yaml
```

The agent searches the web for matching grants and saves them to the ledger (`ledger/my_org.json`). This typically runs 12–15 searches and takes 2–5 minutes.

**Optional: pre-seed known grants**

If you already know of specific grants you want to apply to, add them to a seed file before running discovery:

```bash
cp seeds/example.yaml seeds/my_org.yaml
# Edit seeds/my_org.yaml with your known grants
python main.py discover profiles/my_org.yaml
```

The agent will load your seed file first, then sweep the web for additional matches.

### 2. Check the ledger

```bash
python main.py status profiles/my_org.yaml
```

Shows all discovered grants and their status. Use this to review before drafting — you can manually edit the ledger JSON to mark any grants as `skipped` or `rejected`.

### 3. Draft applications

```bash
python main.py draft profiles/my_org.yaml
```

For each `new` grant in the ledger, the agent:
- Fetches the grant page to get full details and any specific questions
- Detects the format (structured Q&A or narrative proposal)
- Drafts a complete, tailored application
- Saves it as a Markdown file in `outputs/`

Drafts are marked as `drafted` in the ledger so they won't be re-drafted on future runs.

### 4. Review and submit

Open the Markdown files in `outputs/`. Each draft includes:
- All application sections (or answers to specific questions)
- Agent notes flagging anything that needs your attention

Copy the content into your submission portal, Google Doc, or Word file. Personalize before submitting — the agent produces a strong first draft; your team adds the finishing touches.

---

## Grant ledger statuses

| Status | Meaning |
|---|---|
| `new` | Discovered, not yet drafted |
| `drafting` | Agent is currently working on it |
| `drafted` | Draft saved in `outputs/` — ready for your review |
| `submitted` | You've submitted the application |
| `rejected` | Not a fit or deadline passed — skipped on future runs |
| `skipped` | Manually excluded |

You can edit the ledger JSON directly to change any status.

---

## Profile structure

Your `profiles/my_org.yaml` is the agent's source of truth. Key sections:

| Section | Purpose |
|---|---|
| `name`, `mission`, `focus_areas` | Core identity for grant matching |
| `headquarters_state`, `service_areas` | Geographic eligibility matching |
| `annual_budget`, `programs` | Program-level matching and budget narratives |
| `key_statistics`, `people_served_annually` | Impact data used throughout applications |
| `previous_answers` | **Your content library** — reusable Q&A from past applications |

The `previous_answers` section is the most powerful part. Every time you complete a grant application, add your best answers here with tags. The agent draws from them when drafting, so your library improves over time.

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

---

## Using with multiple organizations

Run once per org profile:

```bash
python main.py discover profiles/connect_beyond.yaml
python main.py discover profiles/asheville_skate_foundation.yaml
```

Each org gets its own ledger (`ledger/connect_beyond.json`, etc.) and its own seed file (`seeds/connect_beyond.yaml`). Outputs go to the same `outputs/` folder, namespaced by timestamp and grant title.

---

## Cost

| Service | Cost |
|---|---|
| Tavily (discovery) | Free tier: 1,000 searches/month. One discover run ≈ 30 searches. |
| Anthropic / Claude (drafting) | ~$2–10 per full discover + draft run using Claude Opus |

The nonprofit profile is prompt-cached, which significantly reduces Claude API costs on repeated runs.

---

## Sharing with other nonprofits

This tool is free and open source. To use it for a new org:

1. Fork or clone this repository
2. Create `profiles/my_org.yaml` for the new organization
3. Add API keys to `.env`
4. Run `python main.py discover profiles/my_org.yaml`

No org-specific data is committed to the repo. Each nonprofit maintains their own profile, seed file, and ledger locally.
