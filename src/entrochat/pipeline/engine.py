import json
import logging
import uuid
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from ..capture.base import CameraCapture
from ..capture.frame import CapturedFrame
from ..conditioning.conditioner import CryptographicConditioner
from ..config.settings import Settings
from ..entropy.accounting import EntropyAccounting
from ..entropy.estimator import UnknownEntropyEstimator
from ..exceptions.errors import FrameReadError, HealthFailureError
from ..health.monitor import HealthStatus, SourceHealthMonitor
from ..processing.preprocessor import FramePreprocessor
from ..processing.residual_extractor import ResidualExtractor
from ..processing.sample_collector import SampleCollector
from ..processing.validator import FrameValidator
from ..security.random_source import PythonSecretsRandomSource


LOGGER = logging.getLogger("entrochat.pipeline")


class EntropyPipeline:
    def __init__(
        self,
        camera: CameraCapture,
        settings: Settings | None = None,
        session_id: str | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self.session_id = session_id or str(uuid.uuid4())
        self.camera = camera
        self.validator = FrameValidator(self.settings.resolution)
        self.preprocessor = FramePreprocessor()
        self.residual_extractor = ResidualExtractor(self.settings.gaussian_kernel)
        self.collector = SampleCollector(
            batch_size=self.settings.processing_batch_size,
            session_id=self.session_id,
            diagnostic_dir=self.settings.output_dir,
        )
        if self.settings.max_conditioned_outputs <= 0:
            raise ValueError("max_conditioned_outputs must be positive")
        self.health = SourceHealthMonitor(
            self.settings.health.repetition_threshold,
            self.settings.health.proportion_window,
            self.settings.health.proportion_threshold,
        )
        self.conditioner = CryptographicConditioner("sha256")
        self.accounting = EntropyAccounting(
            source_id=self.settings.source_id,
            session_id=self.session_id,
            estimator=UnknownEntropyEstimator(),
            conditioning_operation="sha256",
        )
        self.trusted_random = PythonSecretsRandomSource()
        self.frames_captured = 0
        self.frames_processed = 0
        self.frames_rejected = 0
        self.conditioned_outputs: deque[bytes] = deque(
            maxlen=self.settings.max_conditioned_outputs
        )
        self.discarded_partial_samples = 0
        self.discard_reasons: list[str] = []
        self.running = False

    def process_frame(self, frame: CapturedFrame) -> bool:
        if self.health.status == HealthStatus.SUSPENDED:
            raise HealthFailureError("Pipeline is suspended after a health failure")
        validation = self.validator.validate(frame)
        if not validation.accepted:
            self.frames_rejected += 1
            LOGGER.warning("Rejected frame %s: %s", frame.frame_id, validation.failures)
            return False

        _, grayscale = self.preprocessor.to_grayscale(frame)
        residual = self.residual_extractor.extract(grayscale)
        try:
            self.health.evaluate(residual)
        except HealthFailureError:
            LOGGER.error("Health monitor suspended the pipeline")
            raise
        batches = self.collector.add(residual, frame)
        self._condition_batches(batches)
        self.frames_processed += 1
        LOGGER.info("Processed frame %s", frame.frame_id)
        return True

    def _condition_batches(self, batches) -> None:
        for batch in batches:
            output = self.conditioner.condition(
                batch.payload,
                batch.source_id,
                batch.session_id,
            )
            self.conditioned_outputs.append(output)
            self.accounting.record(batch.sample_count, len(output))

    def _shutdown_partial_batch(self) -> None:
        pending = self.collector.peek_pending()
        if not pending:
            return
        if self.health.status != HealthStatus.PASS:
            count = len(pending) // 2
            self.discarded_partial_samples += count
            reason = (
                "partial batch discarded at shutdown because health status "
                f"was {self.health.status.value}"
            )
            self.discard_reasons.append(reason)
            self.collector.clear_pending()
            LOGGER.error(reason)
            return
        batches = self.collector.flush()
        self._condition_batches(batches)

    def run(self, frame_limit: int | None = None) -> dict:
        self.running = True
        LOGGER.info("Starting capture session %s", self.session_id)
        try:
            self.camera.start()
            while self.running and (frame_limit is None or self.frames_captured < frame_limit):
                try:
                    frame = self.camera.read_frame()
                except FrameReadError:
                    LOGGER.error("Camera frame read failed")
                    raise
                self.frames_captured += 1
                self.process_frame(frame)
        finally:
            self.running = False
            try:
                self._shutdown_partial_batch()
            finally:
                self.camera.stop()
            LOGGER.info("Stopped capture session %s", self.session_id)
        return self.report()

    def stop(self) -> None:
        self.running = False
        try:
            self._shutdown_partial_batch()
        finally:
            self.camera.stop()

    def report(self) -> dict:
        status = "not_validated"
        if self.accounting.records:
            status = self.accounting.records[-1].status.value
        report = {
            "session_id": self.session_id,
            "source": self.settings.source_id,
            "frames_captured": self.frames_captured,
            "frames_processed": self.frames_processed,
            "frames_rejected": self.frames_rejected,
            "samples_collected": self.collector.sample_count,
            "health_status": self.health.status.value,
            "entropy_status": status,
            "conditioning": "sha256",
            "trusted_random_source": "python_secrets",
            "production_ready": False,
            "discarded_partial_samples": self.discarded_partial_samples,
            "discard_reasons": list(self.discard_reasons),
            "bounded_conditioned_outputs": len(self.conditioned_outputs),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
        self.settings.output_dir.mkdir(parents=True, exist_ok=True)
        path = self.settings.output_dir / f"{self.session_id}.json"
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report
