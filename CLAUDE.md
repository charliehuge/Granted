# Granted — Codebase Guide

AI-powered grant search and application agent for nonprofits.

## Architecture

```
main.py                 CLI entry point (typer)
granted/
  models.py             Pydantic data models
  config.py             Environment configuration
  grantwatch.py         GrantWatch REST API client
  agent.py              Claude agent with tool use (core logic)
profiles/
  template.yaml         Profile template for new nonprofits to fill out
  example.yaml          Complete filled-out example
outputs/                Generated application draft Markdown files
```

## Key Design Decisions

**Nonprofit profile as YAML** — structured but human-editable. Validated via Pydantic on load. One file per nonprofit enables easy multi-org sharing.

**Prompt caching** — The nonprofit profile YAML is sent in the system prompt with `cache_control: {type: "ephemeral"}`. Since it's stable content that's sent on every API call in the agent loop, caching reduces input token cost significantly.

**Adaptive thinking** — The agent uses `thinking: {type: "adaptive"}` so Claude reasons carefully about grant fit and application quality without requiring a fixed budget.

**Streaming** — Each agent iteration streams text output so the user sees progress in real-time. `stream.get_final_message()` is used to collect the full response and check `stop_reason`.

**Agent tools:**
- `search_grants` — calls GrantWatch API, returns list of matching grants
- `get_grant_details` — fetches full details for a specific grant ID
- `save_application_draft` — serializes drafted sections to disk as Markdown

## Running Locally

```bash
cp .env.example .env          # add your API keys
pip install -r requirements.txt
python main.py draft profiles/example.yaml
```

## Extending

- **New nonprofit:** copy `profiles/template.yaml`, fill it out, run
- **New application sections:** update `SYSTEM_PROMPT` in `agent.py` and the `save_application_draft` tool description
- **Different grant database:** replace `grantwatch.py` with a new client implementing `search_grants()` and `get_grant_details()`, returning `GrantResult` objects
- **Batch mode:** loop over multiple profile files in `main.py`

## GrantWatch API Notes

The `grantwatch.py` client uses endpoint paths based on standard REST conventions. Verify the exact paths and auth scheme against your GrantWatch subscription documentation before first use. The `_parse_grant()` method handles common field name variations across API response formats.
