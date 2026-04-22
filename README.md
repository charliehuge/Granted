# Granted

An AI agent that searches for grants your nonprofit qualifies for and drafts the applications.

**Powered by:** Claude claude-opus-4-7 (Anthropic) + GrantWatch API

---

## How It Works

1. You fill out `profiles/my_org.yaml` with your nonprofit's information once
2. Run the agent — it searches GrantWatch using dozens of keyword combinations matching your mission, programs, and geography
3. The agent evaluates which grants you're most likely to win
4. For each top match, it drafts a complete application using your profile data and your past application answers
5. Drafts are saved as Markdown files in `outputs/` for your team to review and finalize

---

## Setup

### Requirements

- Python 3.11+
- A paid [GrantWatch](https://www.grantwatch.com) subscription with API access
- An [Anthropic API](https://console.anthropic.com) key

### Install

```bash
git clone <this-repo>
cd Granted
pip install -r requirements.txt
```

### Configure API Keys

```bash
cp .env.example .env
```

Edit `.env`:

```
ANTHROPIC_API_KEY=your_key_here
GRANTWATCH_API_KEY=your_key_here
```

### Create Your Nonprofit Profile

```bash
cp profiles/template.yaml profiles/my_org.yaml
```

Open `profiles/my_org.yaml` and fill it out. The more detail you provide, the better the grant matches and application drafts will be.

See `profiles/example.yaml` for a fully filled-out reference.

---

## Usage

### Search for matching grants (no drafting)

```bash
python main.py search profiles/my_org.yaml
```

### Search and draft applications

```bash
python main.py draft profiles/my_org.yaml
```

Application drafts are saved to `outputs/` as Markdown files with all standard sections.

### Custom output directory

```bash
python main.py draft profiles/my_org.yaml --output-dir /path/to/folder
```

---

## Profile Structure

Your `profiles/my_org.yaml` file is the source of truth. Key sections:

| Section | Purpose |
|---|---|
| `name`, `mission`, `focus_areas` | Core identity for grant matching |
| `headquarters_state`, `service_areas` | Geographic eligibility matching |
| `annual_budget`, `programs` | Program-level matching and budget narratives |
| `key_statistics`, `people_served_annually` | Impact data used throughout applications |
| `previous_answers` | **Your content library** — reusable Q&A from past applications |

The `previous_answers` section is the most powerful part. Every time you complete a grant application, add your best answers here (with tags). The agent will draw from them when drafting future applications, so your library improves over time.

Common answer tags: `mission`, `need`, `outcomes`, `evaluation`, `sustainability`, `budget`, `staff`, `equity`, `theory of change`, `demographics`

---

## Output Files

Drafts are saved to `outputs/` as `YYYYMMDD_HHMMSS_<Grant Title>.md`, structured as:

```markdown
# Grant Application Draft: [Grant Title]

**Funder:** ...
**Deadline:** ...
**Amount Requested:** $...

---

## Executive Summary
...

## Organization Background
...

## Statement of Need
...

## Program Description
...

## Evaluation Plan
...

## Budget Narrative
...

## Organizational Sustainability
...

---

## Agent Notes
[Areas needing human review, eligibility questions, etc.]
```

Always review and personalize drafts before submitting. The agent produces a strong first draft — your team brings the finishing touches.

---

## Sharing with Other Nonprofits

This tool is designed to be easily adopted by any nonprofit:

1. Fork or copy this repository
2. Create a new `profiles/` YAML file specific to the organization
3. Add API keys to `.env`
4. Run the agent

Each nonprofit keeps their own `profiles/*.yaml` file. The code and agent configuration are shared.

---

## GrantWatch API

The agent uses the [GrantWatch](https://www.grantwatch.com) paid API to search their database of grant opportunities. A GrantWatch subscription with API access is required.

- API documentation: https://www.grantwatch.com/api/
- The API client is in `granted/grantwatch.py`
- Verify the exact endpoint URLs and authentication method match your subscription

---

## Cost Notes

- The agent uses `claude-opus-4-7` with adaptive thinking
- The nonprofit profile is cached between tool calls to reduce token costs
- A typical search + draft run uses ~50,000–150,000 tokens depending on the number of grants found and applications drafted
- At Anthropic's pricing ($5/M input, $25/M output), a full run costs roughly $2–10
