from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class HealthEvent:
    test_name: str
    passed: bool
    detail: str


class RepetitionCountTest:
    def __init__(self, threshold: int = 64) -> None:
        if threshold <= 0:
            raise ValueError("Repetition threshold must be positive")
        self.threshold = threshold
        self._run_value: object | None = None
        self._run_length = 0

    def update(self, values: np.ndarray) -> HealthEvent:
        for value in np.asarray(values).reshape(-1):
            key = value.item() if hasattr(value, "item") else value
            if key == self._run_value:
                self._run_length += 1
            else:
                self._run_value = key
                self._run_length = 1
            if self._run_length >= self.threshold:
                return HealthEvent(
                    "repetition_count",
                    False,
                    f"Same value repeated {self._run_length} times",
                )
        return HealthEvent(
            "repetition_count",
            True,
            f"Maximum consecutive run remained below {self.threshold}",
        )
