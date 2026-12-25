from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class ValidatedEntropyEvidence:
    evaluation_id: str
    approver: str
    justification: str

    def __post_init__(self) -> None:
        if not self.evaluation_id.strip():
            raise ValueError("evaluation_id must be non-empty")
        if not self.approver.strip():
            raise ValueError("approver must be non-empty")
        if not self.justification.strip():
            raise ValueError("justification must be non-empty")


class EntropyStatus(str, Enum):
    UNKNOWN = "unknown"
    EXPERIMENTAL = "experimental"
    VALIDATED = "validated"


@dataclass(frozen=True)
class EntropyEstimate:
    """Estimate in min-entropy bits per source sample."""

    status: EntropyStatus
    estimate: float | None = None
    justification: str = ""
    evidence: ValidatedEntropyEvidence | None = None

    def __post_init__(self) -> None:
        if isinstance(self.status, str):
            object.__setattr__(self, "status", EntropyStatus(self.status))
        if self.status in (EntropyStatus.EXPERIMENTAL, EntropyStatus.VALIDATED):
            if not self.justification.strip():
                raise ValueError("experimental and validated estimates require justification")
        if self.status == EntropyStatus.UNKNOWN:
            if self.estimate is not None:
                raise ValueError("unknown entropy cannot include an estimate")
        else:
            if isinstance(self.estimate, bool) or not isinstance(self.estimate, (int, float)):
                raise ValueError("entropy estimate must be numeric")
            estimate = float(self.estimate)
            if estimate < 0:
                raise ValueError("negative entropy estimates are not permitted")
            if estimate > 16:
                raise ValueError("estimate exceeds the maximum entropy of one int16 sample")
        if self.status == EntropyStatus.VALIDATED and self.evidence is None:
            raise ValueError("validated entropy requires explicit evaluation evidence")


class EntropyEstimator(ABC):
    @abstractmethod
    def estimate(self, sample_count: int, source_id: str) -> EntropyEstimate:
        """Return a source-model-derived estimate, not an inferred guess."""


class UnknownEntropyEstimator(EntropyEstimator):
    def estimate(self, sample_count: int, source_id: str) -> EntropyEstimate:
        return EntropyEstimate(
            status=EntropyStatus.UNKNOWN,
            estimate=None,
            justification=(
                "Camera entropy has not been evaluated; sample count alone "
                "does not provide min-entropy."
            ),
        )
