"""
Tests for the draft writer — Markdown shape, filename scheme, and the
safe_filename_title sanitizer.

All tests write into tmp_path; the repo's outputs/ directory is never touched.
"""
import re
from datetime import datetime

from granted.drafts import safe_filename_title, write_draft_markdown
from granted.models import ApplicationDraft

TIMESTAMP_PREFIX_LEN = len("YYYYMMDD_HHMMSS_")


def _draft(**kwargs) -> ApplicationDraft:
    defaults = dict(
        grant_id="https://example.org/grants/arts",
        grant_title="Community Arts Grant",
        funder="Some Arts Foundation",
        nonprofit_name="Riverside Youth Empowerment Coalition",
    )
    return ApplicationDraft(**{**defaults, **kwargs})


def _write_and_read(draft: ApplicationDraft, output_dir) -> str:
    filename = write_draft_markdown(draft, output_dir)
    return (output_dir / filename).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# write_draft_markdown — content shape
# ---------------------------------------------------------------------------

def test_full_draft_header_and_metadata_lines(tmp_path):
    draft = _draft(
        deadline="2026-07-15",
        amount_requested=50000,
        sections={"Statement of Need": "Youth in Riverside face gaps."},
    )
    content = _write_and_read(draft, tmp_path)
    assert content.startswith("# Grant Application Draft: Community Arts Grant")
    assert "**Funder:** Some Arts Foundation" in content
    assert "**Deadline:** 2026-07-15" in content
    assert "**Amount Requested:** $50,000" in content
    assert "**Applicant:** Riverside Youth Empowerment Coalition" in content
    assert "**Grant ID:** https://example.org/grants/arts" in content


def test_full_draft_contains_review_banner(tmp_path):
    content = _write_and_read(_draft(sections={"Summary": "Text."}), tmp_path)
    assert "Review and personalize before submitting" in content


def test_sections_rendered_as_h2_with_content(tmp_path):
    draft = _draft(
        sections={
            "Statement of Need": "Youth in Riverside face gaps.",
            "Project Description": "We will run workshops.",
        }
    )
    content = _write_and_read(draft, tmp_path)
    assert "## Statement of Need\n\nYouth in Riverside face gaps.\n" in content
    assert "## Project Description\n\nWe will run workshops.\n" in content
    # Sections keep their insertion order
    assert content.index("## Statement of Need") < content.index("## Project Description")


def test_agent_notes_section_with_internal_review_caveat(tmp_path):
    draft = _draft(
        sections={"Summary": "Text."},
        notes="Verify the budget figures before submitting.",
    )
    content = _write_and_read(draft, tmp_path)
    assert "## Agent Notes" in content
    assert "internal review" in content
    assert "Verify the budget figures before submitting." in content


def test_no_agent_notes_section_when_notes_is_none(tmp_path):
    content = _write_and_read(_draft(sections={"Summary": "Text."}), tmp_path)
    assert "## Agent Notes" not in content
    assert "internal review" not in content


def test_no_deadline_or_amount_lines_when_unset(tmp_path):
    content = _write_and_read(_draft(sections={"Summary": "Text."}), tmp_path)
    assert "**Deadline:**" not in content
    assert "**Amount Requested:**" not in content


def test_explicit_zero_amount_renders_amount_line(tmp_path):
    # An explicit $0 ask (fee waiver / in-kind application) is not "unset".
    content = _write_and_read(
        _draft(amount_requested=0, sections={"Summary": "Text."}), tmp_path
    )
    assert "**Amount Requested:** $0" in content


# ---------------------------------------------------------------------------
# write_draft_markdown — filename scheme and filesystem behavior
# ---------------------------------------------------------------------------

def test_filename_has_timestamp_prefix_and_md_extension(tmp_path):
    filename = write_draft_markdown(_draft(), tmp_path)
    assert re.match(r"^\d{8}_\d{6}_", filename)
    # The digits must be a real timestamp, not arbitrary numbers
    datetime.strptime(filename[: TIMESTAMP_PREFIX_LEN - 1], "%Y%m%d_%H%M%S")
    assert filename.endswith(".md")


def test_filename_contains_sanitized_title(tmp_path):
    draft = _draft(grant_title="Fall 2026: Arts/Youth Fund!")
    filename = write_draft_markdown(draft, tmp_path)
    # alnum, space, and hyphen kept; other chars replaced with underscore
    assert "Fall 2026_ Arts_Youth Fund_" in filename


def test_filename_title_truncated_to_50_chars(tmp_path):
    filename = write_draft_markdown(_draft(grant_title="A" * 80), tmp_path)
    title_part = filename[TIMESTAMP_PREFIX_LEN:-len(".md")]
    assert title_part == "A" * 50


def test_returns_bare_filename_and_file_exists(tmp_path):
    filename = write_draft_markdown(_draft(sections={"Summary": "Text."}), tmp_path)
    assert "/" not in filename
    assert (tmp_path / filename).is_file()


def test_creates_output_dir_if_missing(tmp_path):
    output_dir = tmp_path / "nested" / "outputs"
    assert not output_dir.exists()
    filename = write_draft_markdown(_draft(), output_dir)
    assert (output_dir / filename).is_file()


# ---------------------------------------------------------------------------
# safe_filename_title
# ---------------------------------------------------------------------------

def test_safe_filename_title_keeps_alnum_space_hyphen():
    assert safe_filename_title("Youth Arts - Fall 2026") == "Youth Arts - Fall 2026"


def test_safe_filename_title_replaces_other_chars_with_underscore():
    assert safe_filename_title("Q3: report/draft") == "Q3_ report_draft"


def test_safe_filename_title_truncates_to_50_chars():
    assert safe_filename_title("B" * 80) == "B" * 50


def test_safe_filename_title_empty_string_falls_back_to_draft():
    assert safe_filename_title("") == "draft"


def test_safe_filename_title_whitespace_only_falls_back_to_draft():
    assert safe_filename_title("   ") == "draft"


def test_safe_filename_title_all_symbols_falls_back_to_draft():
    assert safe_filename_title("!!!///:::") == "draft"
