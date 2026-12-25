from collections import deque
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class ProportionEvent:
    test_name: str
    passed: bool
    detail: str


class AdaptiveProportionTest:
    def __init__(self, window_size: int = 1024, threshold: int = 900) -> None:
        if window_size <= 0 or threshold <= 0 or threshold > window_size:
            raise ValueError("Invalid adaptive-proportion window or threshold")
        self.window_size = window_size
        self.threshold = threshold
        self._window: deque[int] = deque(maxlen=window_size)

    def update(self, values: np.ndarray) -> ProportionEvent:
        for value in np.asarray(values).reshape(-1):
            self._window.append(int(value))
        if not self._window:
            return ProportionEvent("adaptive_proportion", True, "No samples")
        from collections import Counter

        _, count = Counter(self._window).most_common(1)[0]
        passed = count < self.threshold
        detail = f"Most common value occurs {count}/{len(self._window)} times"
        return ProportionEvent("adaptive_proportion", passed, detail)
