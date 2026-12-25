from dataclasses import dataclass
from datetime import datetime, timezone
import numpy as np


@dataclass(frozen=True)
class CapturedFrame:
    pixels: np.ndarray
    timestamp: datetime
    frame_id: int
    source_id: str

    @classmethod
    def now(cls, pixels: np.ndarray, frame_id: int, source_id: str) -> "CapturedFrame":
        return cls(
            pixels=pixels,
            timestamp=datetime.now(timezone.utc),
            frame_id=frame_id,
            source_id=source_id,
        )
