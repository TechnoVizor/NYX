from pydantic import BaseModel, Field

from app.scope import TargetType


class Target(BaseModel):
    type: TargetType
    value: str = Field(min_length=1, max_length=2000)
