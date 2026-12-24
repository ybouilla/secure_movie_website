from pydantic import BaseModel, ConfigDict, Field


class PullRequestDescription(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    changes: list[str] = Field(min_length=1, max_length=8)
