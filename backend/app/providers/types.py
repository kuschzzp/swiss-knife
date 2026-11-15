"""Provider-neutral results and explicit billing uncertainty."""
from dataclasses import dataclass


class ProviderError(Exception):
    uncertain = False

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)



class ProviderUncertain(ProviderError):
    """The request may have reached the upstream service and incurred usage."""

    uncertain = True


@dataclass(frozen=True)

class ReferenceImage:
    data: bytes
    filename: str
    content_type: str


@dataclass(frozen=True)

class GeneratedImage:
    data: bytes
    content_type: str
    extension: str
