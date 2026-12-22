
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class DocumentationChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str
    action: Literal["create", "update"]
    reason: str
    content: str


class DocumentationProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    changes: list[DocumentationChange] = Field(
        default_factory=list
    )
