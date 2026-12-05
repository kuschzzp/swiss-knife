"""生成提交的数据契约与业务拒绝异常，不包含路由或事务行为。"""

import hashlib
import json
from dataclasses import dataclass
from uuid import UUID

from app.media.files import UploadedReference


class JobRejected(Exception):
    """生成用例主动拒绝请求的异常，统一携带面向用户的原因和建议 HTTP 状态。"""

    def __init__(self, message: str, status: int = 400):
        """记录可映射为 HTTP 状态码的业务拒绝原因，异常本身不依赖 Web 框架。"""
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class JobInput:
    """不可变的生成请求值对象，让路由校验后可在业务服务中安全传递完整参数。"""

    request_id: UUID
    model_id: int
    prompt: str
    size: str
    count: int
    reference: UploadedReference | None = None
    quality: str = "auto"
    background: str = "auto"
    references: tuple[UploadedReference, ...] = ()
    output_format: str = "png"
    output_compression: int | None = None
    complexity: str | None = None
    moderation: str = "auto"
    input_fidelity: str | None = None
    mask: UploadedReference | None = None
    markup: UploadedReference | None = None

    @property
    def all_references(self) -> tuple[UploadedReference, ...]:
        """保留旧单图构造契约；混合提交时旧图位于多图列表之前。"""
        return ((self.reference,) if self.reference else ()) + tuple(self.references)

    @property
    def reference_digest(self) -> str:
        """把参考图、遮罩和标记图内容纳入幂等指纹，避免只替换图片仍复用编号。"""
        images = self.all_references
        parts = [image.digest for image in images]
        if self.mask is not None:
            parts.append(f"mask:{self.mask.digest}")
        if self.markup is not None:
            parts.append(f"markup:{self.markup.digest}")
        if not parts:
            return ""
        if len(parts) == 1:
            return parts[0]
        ordered = json.dumps(parts, separators=(",", ":"))
        return hashlib.sha256(ordered.encode("ascii")).hexdigest()
