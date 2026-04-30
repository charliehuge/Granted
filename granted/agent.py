"""
Grant discovery and application drafting agent.

Two modes, each a separate agent run:

  discover  — searches the web for grants matching the nonprofit's profile,
              evaluates fit, and populates the grant ledger with new opportunities.

  draft     — for each 'new' grant in the ledger, fetches the grant page,
              detects the application format (structured Q&A vs. narrative),
              drafts a complete application, and saves it as Markdown.

Both use Claude with tool use, prompt caching on the nonprofit profile, and
adaptive thinking so Claude reasons carefully about fit and application quality.
"""
import json
import logging
from datetime import datetime
from pathlib import Path

import anthropic

from .config import Config
from .ledger import Ledger
from .models import ApplicationDraft, GrantStatus, LedgerEntry, NonprofitProfile
from .tavily import TavilySearch

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 16000

# ---------------------------------------------------------------------------
# System prompts
# ---------------------------------------------------------------------------

_DISCOVER_SYSTEM = """\
You are a grant researcher working on behalf of a nonprofit organization. \
Your job is to search the web systematically to find grant opportunities that \
match this nonprofit's mission, programs, geography, and population served.

SEARCH STRATEGY
- Run at least 12–15 distinct searches using different query angles:
  • Program areas (arts, youth workforce, community development, etc.)
  • Geographic terms (city, county, state — and "national" separately)
  • Population served (BIPOC, youth, artists, underserved communities, etc.)
  • Specific grant types (festival grants, arts education, civic engagement, etc.)
  • Foundations and government funders likely to care about this mission
- Use fetch_page to get full details on any result that looks promising
- Do not add grants that are clearly ineligible (wrong geography, wrong org type, \
expired deadlines with no renewal listed)

FIT SCORING (1–10)
Score each grant on how well it matches this specific org:
  9–10  Strong match: mission, geography, eligibility, and award range all align
  7–8   Good match: most criteria align, minor gaps
  5–6   Possible match: worth a closer look but has gaps
  1–4   Poor match: do not add to ledger

Add any grant scoring 6 or above to the ledger using add_to_ledger.

WHAT TO CAPTURE IN NOTES
- Why this grant is a good fit (or what the main uncertainty is)
- Any eligibility questions to investigate before drafting
- Suggested ask amount if the range is wide\
"""

_DRAFT_SYSTEM = """\
You are an expert grant writer working on behalf of a nonprofit organization. \
You will be given a list of grant opportunities from the org's ledger. \
For each one, draft a complete, tailored application.

DRAFTING PROCESS
For each grant:
1. Use fetch_page to get the full grant page content
2. Detect the application format:
   - STRUCTURED: the page lists specific numbered questions, word/character limits, \
or named fields. Answer each question directly and completely.
   - NARRATIVE: the page describes the funder's priorities with no specific questions. \
Write a compelling letter of inquiry or proposal.
3. Draft the application using the nonprofit's profile data and previous_answers library
4. Call save_application_draft with the completed draft

WRITING PRINCIPLES
- Brevity that translates value: be concise, never verbose — grant reviewers read \
hundreds of applications. But never sacrifice clarity about the org's actual impact.
- Lead with outcomes and numbers, not process
- Mirror the funder's own language and stated priorities back to them
- Pull from previous_answers wherever relevant — adapt, don't copy verbatim
- Use real statistics from the profile; never invent or round up
- Flag in your notes any section that needs human review, any eligibility uncertainty, \
or any place where you had to make assumptions

FOR STRUCTURED APPLICATIONS
- Answer each question as its own section, using the funder's exact question wording as the header
- Respect word limits if stated; aim for the top 80% of the limit
- Do not add sections the funder didn't ask for

FOR NARRATIVE APPLICATIONS
Standard sections to include (adapt to what fits this funder):
1. Executive Summary (2–3 sentences: who you are, what you're asking for, why it matters)
2. Organization Background
3. Statement of Need
4. Program Description / Project Narrative
5. Goals and Objectives
6. Evaluation Plan
7. Budget Narrative
8. Organizational Sustainability

Always be honest — do not overstate eligibility or impact.\
"""


# ---------------------------------------------------------------------------
# Tool schemas
# ---------------------------------------------------------------------------

_DISCOVER_TOOLS = [
    {
        "name": "search_web",
        "description": (
            "Search the web for grant opportunities. "
            "Call this many times with different queries to ensure comprehensive coverage. "
            "Returns titles, URLs, and snippets — use fetch_page for full details."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search query (e.g. 'arts culture grants Western North Carolina 2026')",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Number of results to return (default 10, max 20)",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "fetch_page",
        "description": (
            "Fetch the full text content of a URL. "
            "Use this to get complete grant details, eligibility requirements, "
            "deadlines, and application instructions before adding to the ledger."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "The URL to fetch"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "add_to_ledger",
        "description": (
            "Add a grant opportunity to the org's grant ledger. "
            "Call this for every grant scoring 6 or above on fit. "
            "If the grant is already in the ledger, the tool will tell you — don't worry about duplicates."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "The grant opportunity URL"},
                "title": {"type": "string", "description": "Grant name/title"},
                "funder": {"type": "string", "description": "Name of the granting organization"},
                "deadline": {"type": "string", "description": "Application deadline (if known)"},
                "amount_min": {"type": "number", "description": "Minimum award amount in dollars"},
                "amount_max": {"type": "number", "description": "Maximum award amount in dollars"},
                "description": {"type": "string", "description": "Brief description of the grant"},
                "focus_areas": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Focus areas / categories for this grant",
                },
                "fit_score": {
                    "type": "integer",
                    "description": "Fit score 1–10: how well this grant matches the org",
                },
                "notes": {
                    "type": "string",
                    "description": "Your notes: why it's a fit, eligibility questions, suggested ask amount",
                },
            },
            "required": ["url", "title", "funder", "fit_score"],
        },
    },
]

_DRAFT_TOOLS = [
    {
        "name": "fetch_page",
        "description": (
            "Fetch the full text content of a grant page. "
            "Use this first for each grant to get complete details, specific questions, "
            "word limits, and funder priorities before drafting."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "The grant URL to fetch"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "save_application_draft",
        "description": (
            "Save a completed grant application draft to disk. "
            "Call this once you have drafted all content for a grant."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "grant_id": {
                    "type": "string",
                    "description": "The grant's URL (used as its ledger ID)",
                },
                "grant_title": {"type": "string", "description": "Title of the grant opportunity"},
                "funder": {"type": "string", "description": "Name of the granting organization"},
                "deadline": {"type": "string", "description": "Application deadline (if known)"},
                "amount_requested": {
                    "type": "number",
                    "description": "Amount being requested in dollars",
                },
                "sections": {
                    "type": "object",
                    "description": (
                        "Application content as key-value pairs. "
                        "For structured applications: keys are the funder's exact question text. "
                        "For narratives: keys are section names (e.g. 'Executive Summary')."
                    ),
                    "additionalProperties": {"type": "string"},
                },
                "notes": {
                    "type": "string",
                    "description": (
                        "Your notes: sections needing human review, eligibility uncertainties, "
                        "assumptions made, questions to ask the funder."
                    ),
                },
            },
            "required": ["grant_id", "grant_title", "funder", "sections"],
        },
    },
]


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

class GrantAgent:
    """Orchestrates grant discovery and application drafting using Claude with tool use."""

    def __init__(self, config: Config, profile: NonprofitProfile, profile_yaml: str):
        self.config = config
        self.profile = profile
        self.profile_yaml = profile_yaml
        self.anthropic = anthropic.Anthropic(api_key=config.anthropic_api_key)
        self.tavily = TavilySearch(api_key=config.tavily_api_key)
        self.output_dir = Path(config.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._ledger: Ledger | None = None
        self.saved_drafts: list[ApplicationDraft] = []

    def _system(self, mode_prompt: str) -> list[dict]:
        """Build the system prompt with the nonprofit profile cached."""
        return [
            {"type": "text", "text": mode_prompt},
            {
                "type": "text",
                "text": f"## Nonprofit Organization Profile\n\n```yaml\n{self.profile_yaml}\n```",
                "cache_control": {"type": "ephemeral"},
            },
        ]

    def _run_loop(self, system: list[dict], user_message: str, tools: list[dict], label: str):
        """Core agent loop: stream responses, execute tools, repeat until end_turn."""
        messages = [{"role": "user", "content": user_message}]
        iteration = 0

        while True:
            iteration += 1
            logger.info("%s — iteration %d", label, iteration)

            with self.anthropic.messages.stream(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                thinking={"type": "adaptive"},
                system=system,
                tools=tools,
                messages=messages,
            ) as stream:
                for text in stream.text_stream:
                    print(text, end="", flush=True)
                response = stream.get_final_message()

            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                print()
                break

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        print(f"\n[Tool: {block.name}({json.dumps(block.input)[:120]})]", flush=True)
                        result = self._execute_tool(block.name, block.input)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                        })
                messages.append({"role": "user", "content": tool_results})
            else:
                logger.warning("Unexpected stop_reason: %s", response.stop_reason)
                break

    def discover(self, ledger: Ledger) -> int:
        """Run the discovery agent. Returns the count of new grants added to the ledger."""
        self._ledger = ledger
        before = len(ledger.all_entries())

        existing_summary = self._ledger_summary_for_prompt()
        task = (
            f"Search the web to find grant opportunities for {self.profile.name}. "
            f"Run at least 12 distinct searches covering all of this org's focus areas, "
            f"geographic terms, and populations served. "
            f"For each promising result, fetch the page to get full details, evaluate fit, "
            f"and add qualifying grants (fit score ≥ 6) to the ledger.\n\n"
            f"{existing_summary}"
        )

        self._run_loop(
            system=self._system(_DISCOVER_SYSTEM),
            user_message=task,
            tools=_DISCOVER_TOOLS,
            label="discover",
        )

        after = len(ledger.all_entries())
        return after - before

    def draft(self, ledger: Ledger) -> list[ApplicationDraft]:
        """Draft applications for all 'new' grants in the ledger."""
        self._ledger = ledger
        self.saved_drafts = []

        new_grants = ledger.entries_by_status(GrantStatus.new)
        if not new_grants:
            return []

        grants_list = "\n".join(
            f"- [{e.title or e.url}]({e.url})"
            + (f" — {e.funder}" if e.funder else "")
            + (f" | deadline: {e.deadline}" if e.deadline else "")
            + (f" | fit: {e.fit_score}/10" if e.fit_score else "")
            + (f"\n  Notes: {e.notes}" if e.notes else "")
            for e in new_grants
        )

        task = (
            f"Draft complete grant applications for {self.profile.name} "
            f"for the following {len(new_grants)} grant(s):\n\n"
            f"{grants_list}\n\n"
            f"For each grant: fetch the page, detect the format (structured Q&A or narrative), "
            f"draft a complete tailored application, and call save_application_draft. "
            f"Work through all grants in the list."
        )

        # Mark all as 'drafting' before starting so partial runs are visible in status.
        for e in new_grants:
            ledger.update(e.grant_id, status=GrantStatus.drafting)
        ledger.save()

        self._run_loop(
            system=self._system(_DRAFT_SYSTEM),
            user_message=task,
            tools=_DRAFT_TOOLS,
            label="draft",
        )

        return self.saved_drafts

    def _ledger_summary_for_prompt(self) -> str:
        """Summarize existing ledger entries so the agent doesn't re-add them."""
        if not self._ledger:
            return ""
        existing = self._ledger.all_entries()
        if not existing:
            return ""
        lines = ["The following grants are already in the ledger — do not add them again:"]
        for e in existing:
            lines.append(f"  - {e.title or e.url} ({e.status.value})")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Tool handlers
    # ------------------------------------------------------------------

    def _execute_tool(self, name: str, inputs: dict) -> str:
        try:
            if name == "search_web":
                return self._tool_search_web(inputs)
            elif name == "fetch_page":
                return self._tool_fetch_page(inputs)
            elif name == "add_to_ledger":
                return self._tool_add_to_ledger(inputs)
            elif name == "save_application_draft":
                return self._tool_save_draft(inputs)
            else:
                return json.dumps({"error": f"Unknown tool: {name}"})
        except Exception as e:
            logger.error("Tool %s failed: %s", name, e)
            return json.dumps({"error": str(e)})

    def _tool_search_web(self, inputs: dict) -> str:
        results = self.tavily.search(
            query=inputs["query"],
            max_results=inputs.get("max_results", 10),
        )
        if not results:
            return json.dumps({"results": [], "count": 0, "message": "No results found."})
        return json.dumps({"results": results, "count": len(results)}, indent=2)

    def _tool_fetch_page(self, inputs: dict) -> str:
        content = self.tavily.extract(inputs["url"])
        if not content:
            return json.dumps({"error": "Could not fetch page content.", "url": inputs["url"]})
        return json.dumps({"url": inputs["url"], "content": content[:8000]})

    def _tool_add_to_ledger(self, inputs: dict) -> str:
        url = inputs["url"].rstrip("/")
        entry = LedgerEntry(
            grant_id=url,
            url=url,
            title=inputs.get("title"),
            funder=inputs.get("funder"),
            deadline=inputs.get("deadline"),
            amount_min=inputs.get("amount_min"),
            amount_max=inputs.get("amount_max"),
            description=inputs.get("description"),
            focus_areas=inputs.get("focus_areas", []),
            fit_score=inputs.get("fit_score"),
            notes=inputs.get("notes"),
        )
        added = self._ledger.add(entry)
        self._ledger.save()
        status = "added" if added else "already_exists"
        return json.dumps({"success": True, "status": status, "grant_id": url})

    def _tool_save_draft(self, inputs: dict) -> str:
        # nonprofit_name is injected here — the agent doesn't need to know it
        draft = ApplicationDraft(nonprofit_name=self.profile.name, **inputs)
        filename = self._write_draft_markdown(draft)
        self.saved_drafts.append(draft)

        if self._ledger:
            self._ledger.update(
                draft.grant_id,
                status=GrantStatus.drafted,
                draft_path=str(self.output_dir / filename),
                drafted_at=datetime.now().isoformat(),
            )
            self._ledger.save()

        return json.dumps({
            "success": True,
            "filename": filename,
            "path": str(self.output_dir / filename),
        })

    def _write_draft_markdown(self, draft: ApplicationDraft) -> str:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_title = (
            "".join(c if c.isalnum() or c in " -" else "_" for c in draft.grant_title)[:50].strip()
        )
        filename = f"{timestamp}_{safe_title}.md"
        filepath = self.output_dir / filename

        lines = [
            f"# Grant Application Draft: {draft.grant_title}",
            "",
            f"**Funder:** {draft.funder}",
        ]
        if draft.deadline:
            lines.append(f"**Deadline:** {draft.deadline}")
        if draft.amount_requested:
            lines.append(f"**Amount Requested:** ${draft.amount_requested:,.0f}")
        lines += [
            f"**Applicant:** {draft.nonprofit_name}",
            f"**Grant ID:** {draft.grant_id}",
            f"*Generated: {datetime.now().strftime('%B %d, %Y')}*",
            "",
            "> Review and personalize before submitting. "
            "The agent produces a strong first draft — your team brings the finishing touches.",
            "",
            "---",
            "",
        ]

        for section_name, content in draft.sections.items():
            lines += [f"## {section_name}", "", content, ""]

        if draft.notes:
            lines += [
                "---",
                "",
                "## Agent Notes",
                "",
                "*The following notes are for internal review — do not include in submission.*",
                "",
                draft.notes,
                "",
            ]

        filepath.write_text("\n".join(lines), encoding="utf-8")
        return filename


    def close(self):
        pass  # nothing to close; Tavily and Anthropic clients are stateless

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def load_profile(path: str) -> tuple[NonprofitProfile, str]:
    """Load and validate a nonprofit profile from a YAML file."""
    import yaml

    with open(path, encoding="utf-8") as f:
        raw = f.read()
    data = yaml.safe_load(raw)
    profile = NonprofitProfile(**data)
    return profile, raw
