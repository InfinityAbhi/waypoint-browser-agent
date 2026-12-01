from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Goal(StrictModel):
    instruction: str = Field(min_length=3, max_length=2000)
    start_url: str
    allowed_origins: list[str] = Field(min_length=1, max_length=10)
    success_path: str = Field(pattern=r"^/")
    required_text: list[str] = Field(min_length=1, max_length=10)
    max_steps: int = Field(default=20, ge=1, le=100)
    deadline_seconds: float = Field(default=90, gt=0, le=600)

    @model_validator(mode="after")
    def nonempty_evidence(self):
        if any(not text.strip() for text in self.required_text):
            raise ValueError("Success evidence must not be blank")
        return self


class Element(StrictModel):
    id: int
    kind: Literal["link", "search"]
    label: str
    url: str
    field: str | None = None


class Observation(StrictModel):
    url: str
    title: str
    text: str
    elements: list[Element]


class Action(StrictModel):
    kind: Literal["click", "search", "finish", "fail"]
    element_id: int | None = None
    value: str = Field(default="", max_length=500)
    reason: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def action_arguments(self):
        if self.kind in {"click", "search"} and self.element_id is None:
            raise ValueError("Navigation actions need an observed element_id")
        if self.kind == "search" and not self.value.strip():
            raise ValueError("Search requires a query")
        return self


class RunResult(StrictModel):
    status: Literal["succeeded", "failed", "budget_exhausted", "blocked"]
    reason: str
    steps: int
    final_url: str
    evidence: list[str]
    trace: list[dict]
    blocked_requests: list[dict] = Field(default_factory=list)
