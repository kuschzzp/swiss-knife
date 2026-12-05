"""厂商无关的参考图、生成结果与诊断异常；任务未获得图片时统一失败并释放额度。"""

from dataclasses import dataclass


class ProviderError(Exception):
    """未获得可用图片的服务错误；uncertain 仅用于上游诊断日志，不决定任务结算。"""

    uncertain = False

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class ProviderUncertain(ProviderError):
    """记录请求已发送后的通信异常；任务仍按失败结算，由用户主动选择重新生成。"""

    uncertain = True


@dataclass(frozen=True)
class ReferenceImage:
    """厂商无关的已验证参考图字节、原名与实际内容类型。"""

    data: bytes
    filename: str
    content_type: str


@dataclass(frozen=True)
class GeneratedImage:
    """通过实际解码校验的图片结果，包含存储所需的内容类型和扩展名。"""

    data: bytes
    content_type: str
    extension: str


class GenerationResult(list):
    """图片列表兼容旧调用方，同时携带上游用量和实际参数快照。"""

    def __init__(self, images=(), *, usage: dict | None = None, actual: dict | None = None):
        super().__init__(images)
        self.usage = usage or {}
        self.actual = actual or {}
