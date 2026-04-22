"""
Grant search and application drafting agent.

Uses Claude claude-opus-4-7 with tool use to:
1. Search GrantWatch for grants matching the nonprofit's profile
2. Evaluate grant fit
3. Draft complete application sections for the best matches
4. Save drafts as Markdown files

Prompt caching is used on the nonprofit profile to reduce cost on repeated runs.
"""
import json
import logging
from datetime import datetime
from pathlib import Path

import anthropic

from .config import Config
from .grantwatch import GrantWatchClient
from .models import ApplicationDraft, NonprofitProfile

logger = logging.getLogger(__name__)

MODEL = "claude-opus-4-7"
MAX_TOKENS = 16000

SYSTEM_PROMPT = """\
You are an expert grant researcher and writer working on behalf of a nonprofit organization. \
Your job is to find grant opportunities that match the nonprofit's mission and programs, \
then draft compelling, tailored applications for the best matches.

SEARCHING:
- Use search_grants multiple times with different keyword combinations to ensure comprehensive coverage
- Search by program area, focus area, geographic location, and population served
- Also search for national grants (omit state) to capture foundation grants without location restrictions
- Aim for 5–8 distinct searches before evaluating results

EVALUATING GRANTS:
Consider these factors when deciding which grants to pursue:
- Mission alignment: Does the funder's priorities match the nonprofit's focus areas?
- Eligibility: Is the org type, location, and size eligible?
- Award range: Is the amount realistic for the nonprofit's budget and program needs?
- Deadline: Is there enough time to apply?
- Competitiveness: Does the nonprofit have strong evidence of impact?

DRAFTING APPLICATIONS:
For each top match (aim for 3–5 applications):
- Draw from the nonprofit's previous_answers content library wherever relevant
- Use actual statistics and outcomes from the profile — be specific
- Tailor language to reflect the funder's stated priorities and mission
- Write in a compelling, professional grant-writing voice
- Include all standard sections (see below)
- Flag any areas where the nonprofit may not meet requirements in your notes

Standard application sections:
1. Executive Summary (2–3 sentences)
2. Organization Background
3. Statement of Need / Problem Statement
4. Program Description / Project Narrative
5. Goals and Objectives
6. Evaluation Plan
7. Budget Narrative
8. Organizational Sustainability

Always be honest — do not overstate eligibility or impact.\
"""


def _build_tools() -> list[dict]:
    return [
        {
            "name": "search_grants",
            "description": (
                "Search GrantWatch for grant opportunities matching specific criteria. "
                "Call this multiple times with different keywords for comprehensive coverage. "
                "Start broad, then narrow by category, location, or population."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Keywords to search for (program areas, focus areas, population served, etc.)",
                    },
                    "state": {
                        "type": "string",
                        "description": "Two-letter US state code (e.g. 'CA'). Omit to search national grants.",
                    },
                    "category": {
                        "type": "string",
                        "description": "Grant category to filter by (e.g. 'education', 'health', 'arts', 'environment').",
                    },
                    "min_amount": {
                        "type": "number",
                        "description": "Minimum grant award amount in dollars.",
                    },
                    "max_amount": {
                        "type": "number",
                        "description": "Maximum grant award amount in dollars.",
                    },
                    "deadline_within_days": {
                        "type": "integer",
                        "description": "Only include grants with deadlines within this many days. Omit for all deadlines.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Number of results to return (default 20, max 50).",
                    },
                },
                "required": ["query"],
            },
        },
        {
            "name": "get_grant_details",
            "description": (
                "Get full details on a specific grant by its ID. "
                "Use before drafting to get complete eligibility requirements, "
                "application instructions, and funder priorities."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "grant_id": {
                        "type": "string",
                        "description": "The GrantWatch grant ID from search results.",
                    }
                },
                "required": ["grant_id"],
            },
        },
        {
            "name": "save_application_draft",
            "description": (
                "Save a completed grant application draft to disk. "
                "Call this once you have drafted all sections for a grant."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "grant_id": {"type": "string", "description": "The GrantWatch grant ID."},
                    "grant_title": {"type": "string", "description": "Title of the grant opportunity."},
                    "funder": {"type": "string", "description": "Name of the granting organization."},
                    "deadline": {"type": "string", "description": "Application deadline (if known)."},
                    "amount_requested": {
                        "type": "number",
                        "description": "Amount being requested in dollars.",
                    },
                    "sections": {
                        "type": "object",
                        "description": (
                            "Application sections as key-value pairs. "
                            "Keys are section names, values are the drafted content."
                        ),
                        "additionalProperties": {"type": "string"},
                    },
                    "notes": {
                        "type": "string",
                        "description": (
                            "Agent notes about this application: areas needing human review, "
                            "eligibility concerns, questions to clarify with the funder, etc."
                        ),
                    },
                },
                "required": ["grant_id", "grant_title", "funder", "sections"],
            },
        },
    ]


class GrantAgent:
    """Orchestrates grant search and application drafting using Claude with tool use."""

    def __init__(self, config: Config):
        self.config = config
        self.anthropic = anthropic.Anthropic(api_key=config.anthropic_api_key)
        self.grantwatch = GrantWatchClient(api_key=config.grantwatch_api_key)
        self.output_dir = Path(config.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.saved_drafts: list[ApplicationDraft] = []

    def run(self, profile: NonprofitProfile, profile_yaml: str, draft: bool = True) -> list[ApplicationDraft]:
        """Run the grant search and (optionally) application drafting agent.

        Args:
            profile: Parsed nonprofit profile.
            profile_yaml: Raw YAML string of the profile (for the prompt).
            draft: If True, also draft applications for top matches. If False, search only.

        Returns:
            List of saved ApplicationDraft objects.
        """
        if draft:
            task = (
                "Search for grant opportunities for the following nonprofit, "
                "then draft complete grant applications for the 3–5 best matches. "
                "\n\nSteps:\n"
                "1. Search comprehensively — use 5 or more distinct search queries\n"
                "2. Call get_grant_details on the most promising opportunities\n"
                "3. Draft all sections of each application\n"
                "4. Call save_application_draft for each completed draft\n"
                "5. Provide a final summary of what you found and drafted"
            )
        else:
            task = (
                "Search for grant opportunities for the following nonprofit. "
                "Use 5 or more distinct search queries to ensure comprehensive coverage. "
                "Then provide a prioritized list of the best matching opportunities with "
                "your assessment of fit, suggested ask amounts, and application priorities."
            )

        # The profile is stable content — cache it to reduce cost on repeated runs.
        system = [
            {"type": "text", "text": SYSTEM_PROMPT},
            {
                "type": "text",
                "text": f"## Nonprofit Organization Profile\n\n```yaml\n{profile_yaml}\n```",
                "cache_control": {"type": "ephemeral"},
            },
        ]

        messages = [{"role": "user", "content": task}]
        tools = _build_tools()

        print(f"\nStarting grant agent for {profile.name}...\n")

        iteration = 0
        while True:
            iteration += 1
            logger.info("Agent iteration %d", iteration)

            # Stream the response so the user sees progress in real time.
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
                        print(f"\n[Tool: {block.name}]", flush=True)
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

        return self.saved_drafts

    def _execute_tool(self, name: str, inputs: dict) -> str:
        try:
            if name == "search_grants":
                return self._tool_search_grants(inputs)
            elif name == "get_grant_details":
                return self._tool_get_grant_details(inputs)
            elif name == "save_application_draft":
                return self._tool_save_draft(inputs)
            else:
                return json.dumps({"error": f"Unknown tool: {name}"})
        except Exception as e:
            logger.error("Tool %s failed: %s", name, e)
            return json.dumps({"error": str(e)})

    def _tool_search_grants(self, inputs: dict) -> str:
        results = self.grantwatch.search_grants(
            query=inputs["query"],
            state=inputs.get("state"),
            category=inputs.get("category"),
            min_amount=inputs.get("min_amount"),
            max_amount=inputs.get("max_amount"),
            deadline_within_days=inputs.get("deadline_within_days"),
            limit=inputs.get("limit", 20),
        )
        if not results:
            return json.dumps({"results": [], "count": 0, "message": "No grants found for these criteria."})
        return json.dumps(
            {"results": [r.model_dump(exclude={"raw"}) for r in results], "count": len(results)},
            indent=2,
            default=str,
        )

    def _tool_get_grant_details(self, inputs: dict) -> str:
        result = self.grantwatch.get_grant_details(inputs["grant_id"])
        return json.dumps(result.model_dump(exclude={"raw"}), indent=2, default=str)

    def _tool_save_draft(self, inputs: dict) -> str:
        draft = ApplicationDraft(**inputs)
        filename = self._write_draft_markdown(draft)
        self.saved_drafts.append(draft)
        return json.dumps({"success": True, "filename": filename, "path": str(self.output_dir / filename)})

    def _write_draft_markdown(self, draft: ApplicationDraft) -> str:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_title = "".join(c if c.isalnum() or c in " -" else "_" for c in draft.grant_title)[:50].strip()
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
            "---",
            "",
        ]

        for section_name, content in draft.sections.items():
            lines += [f"## {section_name}", "", content, ""]

        if draft.notes:
            lines += ["---", "", "## Agent Notes", "", draft.notes, ""]

        filepath.write_text("\n".join(lines))
        return filename

    def close(self):
        self.grantwatch.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def load_profile(path: str) -> tuple[NonprofitProfile, str]:
    """Load and validate a nonprofit profile from a YAML file."""
    import yaml

    with open(path) as f:
        raw = f.read()
    data = yaml.safe_load(raw)
    profile = NonprofitProfile(**data)
    return profile, raw
