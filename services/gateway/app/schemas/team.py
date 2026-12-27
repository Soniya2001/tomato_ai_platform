
from pydantic import BaseModel, Field
from typing import Literal


class TeamCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    budget: float = Field(gt=0)
    rpm: int = Field(gt=0, le=1000)
    token_budget: int = Field(default=100000, gt=0)
    blocked_topics: list[str] = Field(default_factory=list)
    preferred_provider: Literal["gemini", "groq", "auto"] = "auto"


class TeamResponse(BaseModel):
    team_id: str
    name: str
    budget: float
    rpm: int
    api_key: str


class EvalTeamRequest(BaseModel):
    rpm: int | None = Field(default=None, gt=0, le=1000)
    budget_inr: float | None = Field(default=None, gt=0)
    token_budget: int | None = Field(default=None, gt=0)
    blocked_topics: list[str] | None = None
