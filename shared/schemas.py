from typing import Literal
from pydantic import BaseModel, Field


class ResearchRequest(BaseModel):
    topic: str = Field(description="Course topic requested by the learner.")
    revision_feedback: str | None = Field(
        default=None,
        description="Specific critique from the Judge when retrying research.",
    )


class ResearchFindings(BaseModel):
    topic: str
    summary: str
    key_concepts: list[str]
    sources: list[str]


class JudgeFeedback(BaseModel):
    status: Literal["pass", "fail"] = Field(
        description="'pass' if research is thorough and accurate; 'fail' otherwise."
    )
    feedback: str = Field(
        description="Actionable gaps to address on retry, or a short approval note."
    )
