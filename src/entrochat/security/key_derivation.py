import hmac
import hashlib
import struct

from .random_source import TrustedKeyMaterial


def hkdf_sha256(
    trusted_key: TrustedKeyMaterial,
    context: bytes,
    length: int,
) -> bytes:
    """Expand trusted OS-CSPRNG key material using HKDF-SHA-256.

    HKDF is implemented directly over HMAC-SHA-256 and includes a length
    field and context information. A caller cannot pass camera bytes unless
    it first wraps them as TrustedKeyMaterial.
    """
    if not isinstance(trusted_key, TrustedKeyMaterial):
        raise TypeError("master_key must be explicitly trusted OS-CSPRNG key material")
    if not isinstance(context, bytes):
        raise TypeError("context must be bytes")
    if not context:
        raise ValueError("context must not be empty")
    if isinstance(length, bool) or not isinstance(length, int):
        raise TypeError("length must be an integer")
    if length <= 0:
        raise ValueError("length must be positive")
    if length > 255 * hashlib.sha256().digest_size:
        raise ValueError("requested length exceeds the HKDF-SHA256 maximum")

    master_key = trusted_key.value
    prk = hmac.new(b"\x00" * hashlib.sha256().digest_size, master_key, hashlib.sha256).digest()
    output = bytearray()
    previous = b""
    counter = 1
    while len(output) < length:
        previous = hmac.new(
            prk,
            previous
            + b"EntroChat-Phase7-v1\0"
            + context
            + struct.pack(">B", counter),
            hashlib.sha256,
        ).digest()
        output.extend(previous)
        counter += 1
    return bytes(output[:length])


class OSAnchoredKeyDerivation:
    """Derive keys only from explicitly trusted OS-CSPRNG key material."""

    @staticmethod
    def derive(
        master_key: TrustedKeyMaterial,
        context: bytes,
        length: int = 32,
    ) -> bytes:
        if not isinstance(master_key, TrustedKeyMaterial):
            raise TypeError("master_key must be explicitly trusted OS-CSPRNG key material")
        if len(master_key.value) < 32:
            raise ValueError("Refuse to derive from less than 32 bytes of key material")
        result = hkdf_sha256(master_key, context, length)
        if len(result) != length:
            raise RuntimeError("HKDF returned a length different from the requested length")
        return result
