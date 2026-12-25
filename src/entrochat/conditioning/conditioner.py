import hashlib
import struct


class CryptographicConditioner:
    MAGIC = b"ENTROCHAT-CAMERA-CONDITIONER"
    VERSION = 2

    def __init__(self, algorithm: str = "sha256") -> None:
        if algorithm not in ("sha256", "sha512"):
            raise ValueError("Only sha256 and sha512 are supported")
        self.algorithm = algorithm

    def encode_input(
        self,
        payload: bytes,
        source_id: str,
        session_id: str,
    ) -> bytes:
        source = source_id.encode("utf-8")
        session = session_id.encode("utf-8")
        algorithm = self.algorithm.encode("ascii")
        header = (
            self.MAGIC
            + struct.pack(">B", self.VERSION)
            + struct.pack(">I", len(algorithm))
            + algorithm
            + struct.pack(">I", len(source))
            + source
            + struct.pack(">I", len(session))
            + session
            + struct.pack(">Q", len(payload))
        )
        return header + payload

    def condition(
        self,
        payload: bytes,
        source_id: str,
        session_id: str,
    ) -> bytes:
        encoded = self.encode_input(payload, source_id, session_id)
        return hashlib.new(self.algorithm, encoded).digest()
