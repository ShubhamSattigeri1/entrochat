from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from ..capture.frame import CapturedFrame


@dataclass(frozen=True)
class SampleBatch:
    payload: bytes
    sample_count: int
    source_id: str
    session_id: str
    timestamp: datetime


class SampleCollector:
    def __init__(
        self,
        batch_size: int,
        session_id: str,
        max_batches: int = 64,
        diagnostic_dir: Path | None = None,
    ) -> None:
        if batch_size <= 0 or max_batches <= 0:
            raise ValueError("Batch size and bounded batch count must be positive")
        self.batch_size = batch_size
        self.session_id = session_id
        self._max_batches = max_batches
        self._batches: deque[bytes] = deque(maxlen=max_batches)
        self._pending = bytearray()
        self._pending_source = ""
        self._pending_timestamp: datetime | None = None
        self._sample_count = 0
        self.diagnostic_dir = diagnostic_dir
        if diagnostic_dir is not None:
            diagnostic_dir.mkdir(parents=True, exist_ok=True)

    def add(
        self,
        residual: np.ndarray,
        frame: CapturedFrame,
    ) -> list[SampleBatch]:
        if residual.dtype != np.int16:
            raise ValueError("Residual samples must use signed int16")
        if self._pending and frame.source_id != self._pending_source:
            raise ValueError("Cannot mix capture sources in an active batch")
        if not self._pending:
            self._pending_source = frame.source_id
        self._pending_timestamp = frame.timestamp
        values = np.ascontiguousarray(residual, dtype="<i2").reshape(-1)
        self._pending.extend(values.tobytes())
        self._sample_count += values.size

        completed: list[SampleBatch] = []
        byte_batch_size = self.batch_size * 2
        while len(self._pending) >= byte_batch_size:
            payload = bytes(self._pending[:byte_batch_size])
            del self._pending[:byte_batch_size]
            batch = SampleBatch(
                payload=payload,
                sample_count=self.batch_size,
                source_id=frame.source_id,
                session_id=self.session_id,
                timestamp=frame.timestamp,
            )
            completed.append(batch)
            self._batches.append(payload)
        if self._pending:
            self._pending_source = frame.source_id
            self._pending_timestamp = frame.timestamp
        else:
            self._reset_pending_metadata()
        return completed

    @property
    def sample_count(self) -> int:
        return self._sample_count

    def flush(self) -> list[SampleBatch]:
        if not self._pending:
            return []
        pending_bytes = len(self._pending)
        if pending_bytes % 2:
            raise ValueError("Pending residual data is not int16-aligned")
        sample_count = pending_bytes // 2
        batch = SampleBatch(
            payload=bytes(self._pending),
            sample_count=sample_count,
            source_id=self._pending_source,
            session_id=self.session_id,
            timestamp=self._pending_timestamp,
        )
        self._pending.clear()
        self._reset_pending_metadata()
        return [batch]

    def switch_session(self, session_id: str) -> None:
        if not isinstance(session_id, str) or not session_id:
            raise ValueError("session_id must be a non-empty string")
        if self._pending:
            raise ValueError("Flush or discard the pending batch before switching sessions")
        self.session_id = session_id

    def peek_pending(self) -> bytes:
        return bytes(self._pending)

    def clear_pending(self) -> None:
        self._pending.clear()
        self._reset_pending_metadata()

    def _reset_pending_metadata(self) -> None:
        self._pending_source = ""
        self._pending_timestamp = None

    def save_diagnostic(self, name: str) -> Path | None:
        if self.diagnostic_dir is None:
            return None
        all_payload = b"".join(self._batches)
        samples = np.frombuffer(all_payload, dtype="<i2")
        path = self.diagnostic_dir / name
        np.save(path, samples)
        return path
