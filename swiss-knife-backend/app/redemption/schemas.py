"""兑换请求契约；完整码只接受正文输入，不出现在查询参数。"""

from datetime import datetime
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr


class BatchInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    request_id: UUID
    note: str = Field(default="", max_length=200)
    count: int = Field(ge=1, le=1000, strict=True)
    amount: int = Field(ge=1, le=1_000_000, strict=True)
    expires_at: AwareDatetime


class RedeemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: SecretStr = Field(min_length=1, max_length=200)


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None
