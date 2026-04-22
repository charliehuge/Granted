from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field


class Program(BaseModel):
    name: str
    description: str
    budget: Optional[float] = None
    target_population: Optional[str] = None
    outcomes: list[str] = Field(default_factory=list)


class PreviousAnswer(BaseModel):
    """A reusable answer from a past grant application."""
    question: str
    answer: str
    # Tags help the agent find the right answer for each question.
    # Common tags: mission, need, outcomes, evaluation, sustainability, budget, staff
    tags: list[str] = Field(default_factory=list)


class NonprofitProfile(BaseModel):
    """Complete profile of a nonprofit organization used for grant matching and application drafting."""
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


class GrantResult(BaseModel):
    """A grant opportunity from GrantWatch."""
    grant_id: str
    title: str
    funder: str
    deadline: Optional[str] = None
    amount_min: Optional[float] = None
    amount_max: Optional[float] = None
    description: str
    eligibility: Optional[str] = None
    focus_areas: list[str] = Field(default_factory=list)
    url: Optional[str] = None
    raw: dict = Field(default_factory=dict)


class ApplicationDraft(BaseModel):
    """A drafted grant application."""
    grant_id: str
    grant_title: str
    funder: str
    nonprofit_name: str
    deadline: Optional[str] = None
    amount_requested: Optional[float] = None
    sections: dict[str, str] = Field(default_factory=dict)
    notes: Optional[str] = None
