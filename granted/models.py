from __future__ import annotations
import logging
from enum import Enum
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator

logger = logging.getLogger(__name__)


def _parse_currency(v) -> Optional[float]:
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
    budget: Optional[float] = None
    target_population: Optional[str] = None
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
    """Complete profile of a nonprofit organization used for grant matching and application drafting."""

    # Reject unknown keys so profile typos (e.g. "websit:") fail loudly instead
    # of being silently dropped.
    model_config = ConfigDict(extra="forbid")

    _source_yaml: str = PrivateAttr(default="")

    @classmethod
    def from_yaml_file(cls, path: str) -> "NonprofitProfile":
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
    ein: Optional[str] = None
    website: Optional[str] = None
    mission: str
    vision: Optional[str] = None
    founded_year: Optional[int] = None

    # Classification
    org_type: str = "501c3"
    focus_areas: list[str] = Field(default_factory=list)

    # Geographic
    headquarters_state: str
    headquarters_city: str
    service_areas: list[str] = Field(default_factory=list)

    # Financial
    annual_budget: Optional[float] = None
    current_fiscal_year: Optional[int] = None

    @field_validator("annual_budget", mode="before")
    @classmethod
    def parse_annual_budget(cls, v):
        return _parse_currency(v)

    # Programs
    programs: list[Program] = Field(default_factory=list)

    # Staff
    executive_director: Optional[str] = None
    staff_count: Optional[int] = None
    volunteer_count: Optional[int] = None

    # Impact
    people_served_annually: Optional[int] = None
    key_statistics: list[str] = Field(default_factory=list)

    # History and context
    history: Optional[str] = None
    partnerships: list[str] = Field(default_factory=list)
    awards_recognition: list[str] = Field(default_factory=list)

    # Content library: previous answers to grant questions, reusable across applications
    previous_answers: list[PreviousAnswer] = Field(default_factory=list)


class GrantStatus(str, Enum):
    new = "new"           # discovered, not yet drafted
    drafting = "drafting" # agent is currently working on it
    drafted = "drafted"   # draft saved, awaiting human review
    submitted = "submitted"  # human has submitted the application
    rejected = "rejected" # not a fit, or deadline passed — skip on future runs
    skipped = "skipped"   # manually excluded by user


class LedgerEntry(BaseModel):
    """A grant opportunity tracked in the org's grant ledger."""
    grant_id: str                          # normalized URL used as stable ID
    url: str
    title: Optional[str] = None
    funder: Optional[str] = None
    deadline: Optional[str] = None
    amount_min: Optional[float] = None
    amount_max: Optional[float] = None
    description: Optional[str] = None
    focus_areas: list[str] = Field(default_factory=list)
    status: GrantStatus = GrantStatus.new
    fit_score: Optional[int] = Field(default=None, ge=1, le=10)  # agent-assigned
    draft_path: Optional[str] = None      # path to saved Markdown draft
    notes: Optional[str] = None
    discovered_at: Optional[str] = None
    drafted_at: Optional[str] = None


class ApplicationDraft(BaseModel):
    """A drafted grant application."""
    grant_id: str
    grant_title: str
    funder: str
    nonprofit_name: str = ""   # injected by tool handler, not passed by agent
    deadline: Optional[str] = None
    amount_requested: Optional[float] = None
    sections: dict[str, str] = Field(default_factory=dict)
    notes: Optional[str] = None
