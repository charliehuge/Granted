from __future__ import annotations

import logging
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator

logger = logging.getLogger(__name__)


def _parse_currency(v) -> float | None:
    """Accept '$1,234.56', '1234.56', or None.

    Unparseable values ("TBD", "50k", "unknown") are treated as unknown and
    return None rather than failing the whole profile load.
    """
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.replace("$", "").replace(",", "").strip())
        except ValueError:
            logger.warning("Could not parse %r as a dollar amount; treating as unknown", v)
            return None
    logger.warning("Could not parse %r as a dollar amount; treating as unknown", v)
    return None


class Program(BaseModel):
    name: str
    description: str
    budget: float | None = None
    target_population: str | None = None
    outcomes: list[str] = Field(default_factory=list)

    @field_validator("budget", mode="before")
    @classmethod
    def parse_budget(cls, v):
        return _parse_currency(v)


class PreviousAnswer(BaseModel):
    """A reusable answer from a past grant application."""
    question: str
    answer: str
    # Tags help the agent find the right answer for each question.
    # Common tags: mission, need, outcomes, evaluation, sustainability, budget, staff
    tags: list[str] = Field(default_factory=list)


class NonprofitProfile(BaseModel):
    """Complete profile of a nonprofit organization used for grant matching and drafting."""

    # Reject unknown keys so profile typos (e.g. "websit:") fail loudly instead
    # of being silently dropped.
    model_config = ConfigDict(extra="forbid")

    _source_yaml: str = PrivateAttr(default="")

    @classmethod
    def from_yaml_file(cls, path: str) -> NonprofitProfile:
        import yaml
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        obj = cls(**yaml.safe_load(raw))
        obj._source_yaml = raw
        return obj

    @property
    def source_yaml(self) -> str:
        if self._source_yaml:
            return self._source_yaml
        import yaml
        return yaml.dump(self.model_dump(), allow_unicode=True, default_flow_style=False)

    # Basic info
    name: str
    ein: str | None = None
    website: str | None = None
    mission: str
    vision: str | None = None
    founded_year: int | None = None

    # Classification
    org_type: str = "501c3"
    focus_areas: list[str] = Field(default_factory=list)

    # Geographic
    headquarters_state: str
    headquarters_city: str
    service_areas: list[str] = Field(default_factory=list)

    # Financial
    annual_budget: float | None = None
    current_fiscal_year: int | None = None

    @field_validator("annual_budget", mode="before")
    @classmethod
    def parse_annual_budget(cls, v):
        return _parse_currency(v)

    # Programs
    programs: list[Program] = Field(default_factory=list)

    # Staff
    executive_director: str | None = None
    staff_count: int | None = None
    volunteer_count: int | None = None

    # Impact
    people_served_annually: int | None = None
    key_statistics: list[str] = Field(default_factory=list)

    # History and context
    history: str | None = None
    partnerships: list[str] = Field(default_factory=list)
    awards_recognition: list[str] = Field(default_factory=list)

    # Content library: previous answers to grant questions, reusable across applications
    previous_answers: list[PreviousAnswer] = Field(default_factory=list)


class GrantStatus(StrEnum):
    new = "new"           # discovered, not yet drafted
    drafting = "drafting" # legacy — kept so existing ledgers load; never set by the current flow
    drafted = "drafted"   # draft saved, awaiting human review
    submitted = "submitted"  # human has submitted the application
    rejected = "rejected" # not a fit, or deadline passed — skip on future runs
    skipped = "skipped"   # manually excluded by user


class LedgerEntry(BaseModel):
    """A grant opportunity tracked in the org's grant ledger."""

    # Re-validate on field assignment so Ledger.update can't write values that
    # would fail validation on the next load.
    model_config = ConfigDict(validate_assignment=True)

    grant_id: str                          # normalized URL used as stable ID
    url: str
    title: str | None = None
    funder: str | None = None
    deadline: str | None = None
    amount_min: float | None = None
    amount_max: float | None = None
    description: str | None = None
    focus_areas: list[str] = Field(default_factory=list)
    status: GrantStatus = GrantStatus.new
    fit_score: int | None = Field(default=None, ge=1, le=10)  # agent-assigned
    draft_path: str | None = None      # path to saved Markdown draft
    notes: str | None = None
    discovered_at: str | None = None
    drafted_at: str | None = None


class ApplicationDraft(BaseModel):
    """A drafted grant application."""
    grant_id: str
    grant_title: str
    funder: str
    nonprofit_name: str
    deadline: str | None = None
    amount_requested: float | None = None
    sections: dict[str, str] = Field(default_factory=dict)
    notes: str | None = None
