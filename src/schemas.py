from typing import Literal
from pydantic import BaseModel, Field


class Intake(BaseModel):
    questions: list[str] = Field(max_length=3)


class Plan(BaseModel):
    titles: list[str] = Field(min_length=1, max_length=3)
    location: str = Field(min_length=1)
    country: str = Field(pattern="^[a-z]{2}$")
    assumptions: list[str]


class Match(BaseModel):
    index: int = Field(strict=True)
    skills: list[str]


class Verdict(BaseModel):
    index: int = Field(strict=True)
    label: Literal["match", "reject", "review"]
    reason: str


class Analysis(BaseModel):
    decisions: list[Verdict]


class Extraction(BaseModel):
    records: list[Match]


class Insight(BaseModel):
    finding: str
    postings: int
    confidence: Literal["High", "Medium", "Low"]
    ids: list[str]


class Brief(BaseModel):
    summary: str
    insights: list[Insight]
    recommendations: dict[str, str | list[str]]
    outlook: Literal["Favourable", "Competitive", "Hard to fill"]
    reason: str
    notes: list[str]
    sources: dict[str, str]


class FollowUp(BaseModel):
    index: int
    question: str = Field(min_length=1)


class Review(BaseModel):
    unresolved: list[FollowUp] = Field(max_length=3)
