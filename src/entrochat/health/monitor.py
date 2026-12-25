from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

import numpy as np

from ..exceptions.errors import HealthFailureError
from .proportion import AdaptiveProportionTest
from .repetition import RepetitionCountTest


class HealthStatus(str, Enum):
    UNKNOWN = "unknown"
    PASS = "pass"
    FAIL = "fail"
    SUSPENDED = "suspended"


@dataclass(frozen=True)
class HealthFailure:
    timestamp: datetime
    test_name: str
    detail: str


class SourceHealthMonitor:
    def __init__(
        self,
        repetition_threshold: int = 64,
        proportion_window: int = 1024,
        proportion_threshold: int = 900,
    ) -> None:
        self.repetition = RepetitionCountTest(repetition_threshold)
        self.proportion = AdaptiveProportionTest(
            proportion_window,
            proportion_threshold,
        )
        self.status = HealthStatus.UNKNOWN
        self.failures: list[HealthFailure] = []

    def evaluate(self, values: np.ndarray) -> HealthStatus:
        events = [
            self.repetition.update(values),
            self.proportion.update(values),
        ]
        failed = [event for event in events if not event.passed]
        if failed:
            now = datetime.now(timezone.utc)
            for event in failed:
                self.failures.append(
                    HealthFailure(now, event.test_name, event.detail)
                )
            self.status = HealthStatus.SUSPENDED
            raise HealthFailureError(
                "; ".join(f"{failure.test_name}: {failure.detail}" for failure in failed)
            )
        self.status = HealthStatus.PASS
        return self.status
