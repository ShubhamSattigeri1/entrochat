from dataclasses import dataclass
from datetime import datetime, timezone

from .estimator import EntropyEstimate, EntropyStatus, EntropyEstimator


@dataclass
class EntropyAccountingRecord:
    source_id: str
    session_id: str
    input_sample_count: int
    status: EntropyStatus
    estimate: float | None
    justification: str
    conditioning_operation: str
    output_length: int
    recorded_at: datetime


class EntropyAccounting:
    def __init__(
        self,
        source_id: str,
        session_id: str,
        estimator: EntropyEstimator,
        conditioning_operation: str,
    ) -> None:
        self.source_id = source_id
        self.session_id = session_id
        self.estimator = estimator
        self.conditioning_operation = conditioning_operation
        self.input_sample_count = 0
        self.records: list[EntropyAccountingRecord] = []

    def record(self, sample_count: int, output_length: int) -> EntropyAccountingRecord:
        if isinstance(sample_count, bool) or not isinstance(sample_count, int):
            raise TypeError("sample_count must be an integer")
        if sample_count < 0:
            raise ValueError("sample_count cannot be negative")
        if isinstance(output_length, bool) or not isinstance(output_length, int):
            raise TypeError("output_length must be an integer")
        if output_length <= 0:
            raise ValueError("output_length must be positive")
        if self.conditioning_operation == "sha256" and output_length != 32:
            raise ValueError("sha256 conditioning must produce 32 bytes")
        if self.conditioning_operation == "sha512" and output_length != 64:
            raise ValueError("sha512 conditioning must produce 64 bytes")
        if self.conditioning_operation not in ("sha256", "sha512"):
            raise ValueError("unsupported conditioning operation")
        self.input_sample_count += sample_count
        estimate: EntropyEstimate = self.estimator.estimate(
            self.input_sample_count,
            self.source_id,
        )
        if estimate.status == EntropyStatus.VALIDATED:
            if estimate.estimate is None:
                raise ValueError("Validated entropy requires an estimate")
        record = EntropyAccountingRecord(
            source_id=self.source_id,
            session_id=self.session_id,
            input_sample_count=self.input_sample_count,
            status=estimate.status,
            estimate=estimate.estimate,
            justification=estimate.justification,
            conditioning_operation=self.conditioning_operation,
            output_length=output_length,
            recorded_at=datetime.now(timezone.utc),
        )
        self.records.append(record)
        return record
