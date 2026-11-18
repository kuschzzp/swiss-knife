"""厂商无关的参考图、生成结果与异常语义；明确区分确定失败和计费结果不确定。"""

from dataclasses import dataclass


class ProviderError(Exception):
    """可确认未获得可用生成结果的服务错误；uncertain 决定任务结算语义。"""

    uncertain = False

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class ProviderUncertain(ProviderError):
    """请求可能已到达上游并产生计费，任务不得自动重试。"""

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
