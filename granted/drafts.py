"""
Draft writer — serializes a completed ApplicationDraft to a Markdown file.

Deterministic on purpose: Claude Code (via the skills) does the drafting, and
this module is the only thing that touches the outputs/ directory, so drafts
always have the same shape, banner, and file-naming scheme.
"""
from datetime import datetime
from pathlib import Path

from .models import ApplicationDraft


def safe_filename_title(title: str) -> str:
    """Sanitize a grant title for use in a filename.

    Falls back to 'draft' when nothing meaningful survives sanitization
    (e.g. a title of all symbols), so we never produce a filename that is
    just a timestamp and underscores.
    """
    safe = "".join(c if c.isalnum() or c in " -" else "_" for c in title)[:50].strip()
    if not safe.strip("_- "):
        return "draft"
    return safe


def write_draft_markdown(draft: ApplicationDraft, output_dir: Path) -> str:
    """Write the draft as Markdown into output_dir. Returns the filename."""
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = f"{timestamp}_{safe_filename_title(draft.grant_title)}"
    filename = f"{stem}.md"
    filepath = output_dir / filename
    counter = 2
    while filepath.exists():
        # Same title drafted within the same second — don't silently overwrite.
        filename = f"{stem}-{counter}.md"
        filepath = output_dir / filename
        counter += 1

    lines = [
        f"# Grant Application Draft: {draft.grant_title}",
        "",
        f"**Funder:** {draft.funder}",
    ]
    if draft.deadline:
        lines.append(f"**Deadline:** {draft.deadline}")
    if draft.amount_requested is not None:
        # `is not None`, not truthiness: an explicit $0 ask (fee waiver,
        # in-kind application) must still render the line.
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
