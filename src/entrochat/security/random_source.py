import secrets
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class TrustedKeyMaterial:
    """Type boundary for key material explicitly obtained from the OS CSPRNG."""

    value: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.value, bytes):
            raise TypeError("trusted key material must be bytes")
        if len(self.value) < 32:
            raise ValueError("trusted key material must contain at least 32 bytes")

    @classmethod
    def from_os(cls, source: "SecureRandomSource", length: int = 32) -> "TrustedKeyMaterial":
        if not isinstance(source, SecureRandomSource):
            raise TypeError("source must implement the SecureRandomSource interface")
        return cls(source.token_bytes(length))


class SecureRandomSource(ABC):
    @abstractmethod
    def token_bytes(self, length: int) -> bytes:
        """Return cryptographically secure random bytes."""


class PythonSecretsRandomSource(SecureRandomSource):
    def token_bytes(self, length: int) -> bytes:
        if length <= 0:
            raise ValueError("Random byte length must be positive")
        return secrets.token_bytes(length)
