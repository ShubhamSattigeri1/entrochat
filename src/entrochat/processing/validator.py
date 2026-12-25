from dataclasses import dataclass, field
from hashlib import sha256
import numpy as np

from ..capture.frame import CapturedFrame
from ..exceptions.errors import FrameValidationError


@dataclass
class ValidationResult:
    accepted: bool
    failures: list[str] = field(default_factory=list)


class FrameValidator:
    def __init__(
        self,
        resolution: tuple[int, int] | None = None,
        detect_duplicates: bool = True,
    ) -> None:
        self.expected_resolution = resolution
        self.detect_duplicates = detect_duplicates
        self.failures: list[str] = []
        self._last_hash: bytes | None = None

    def validate(self, frame: CapturedFrame) -> ValidationResult:
        failures: list[str] = []
        pixels = frame.pixels
        if pixels is None or not isinstance(pixels, np.ndarray):
            failures.append("pixels must be a NumPy array")
        elif pixels.size == 0:
            failures.append("frame is empty")
        elif pixels.dtype != np.uint8:
            failures.append(f"unsupported dtype: {pixels.dtype}")
        elif pixels.ndim == 3 and pixels.shape[2] != 3:
            failures.append(
                f"unsupported channel count: {pixels.shape[2]} "
                "(expected 3 for BGR)"
            )
        elif pixels.ndim not in (2, 3):
            failures.append(f"invalid dimensions: {pixels.shape}")
        else:
            height, width = pixels.shape[:2]
            if width <= 0 or height <= 0:
                failures.append("frame dimensions must be positive")
            if self.expected_resolution is not None:
                expected_width, expected_height = self.expected_resolution
                if (width, height) != (expected_width, expected_height):
                    failures.append(
                        f"unexpected resolution: {(width, height)} "
                        f"expected {(expected_width, expected_height)}"
                    )
            if self.detect_duplicates:
                frame_hash = sha256(pixels.tobytes()).digest()
                if frame_hash == self._last_hash:
                    failures.append("duplicate frame")
                self._last_hash = frame_hash

        if failures:
            self.failures.extend(failures)
        return ValidationResult(not failures, failures)

    def validate_or_raise(self, frame: CapturedFrame) -> None:
        result = self.validate(frame)
        if not result.accepted:
            raise FrameValidationError(
                "; ".join(result.failures)
            )
