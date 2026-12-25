from datetime import datetime, timezone
from pathlib import Path
import time

import numpy as np
import pytest

from entrochat.capture.base import CameraCapture
from entrochat.capture.frame import CapturedFrame
from entrochat.config.settings import HealthSettings, Settings
from entrochat.conditioning.conditioner import CryptographicConditioner
from entrochat.entropy.accounting import EntropyAccounting
from entrochat.entropy.estimator import (
    EntropyEstimate,
    EntropyStatus,
    UnknownEntropyEstimator,
    ValidatedEntropyEvidence,
)
from entrochat.exceptions.errors import (
    CameraUnavailableError,
    FrameReadError,
    HealthFailureError,
)
from entrochat.health.monitor import HealthStatus, SourceHealthMonitor
from entrochat.health.proportion import AdaptiveProportionTest
from entrochat.health.repetition import RepetitionCountTest
from entrochat.processing.preprocessor import FramePreprocessor
from entrochat.processing.residual_extractor import ResidualExtractor
from entrochat.processing.sample_collector import SampleCollector
from entrochat.processing.validator import FrameValidator
from entrochat.pipeline.engine import EntropyPipeline
from entrochat.security.random_source import (
    PythonSecretsRandomSource,
    TrustedKeyMaterial,
)
from entrochat.security.key_derivation import OSAnchoredKeyDerivation
from phase7_webcam_smoke_test import run_smoke_capture


def frame(pixels=None, frame_id=1, source="test"):
    if pixels is None:
        pixels = np.full((4, 4, 3), 100, dtype=np.uint8)
    return CapturedFrame(pixels, datetime.now(timezone.utc), frame_id, source)


def test_validator_accepts_valid_frame():
    result = FrameValidator((4, 4)).validate(frame())
    assert result.accepted


@pytest.mark.parametrize("pixels", [
    np.empty((0, 0, 3), dtype=np.uint8),
    np.ones((4, 4), dtype=np.float32),
    np.ones((3, 3), dtype=np.uint8),
])
def test_validator_rejects_invalid_frames(pixels):
    validator = FrameValidator((4, 4))
    result = validator.validate(frame(pixels))
    assert not result.accepted
    assert result.failures


def test_duplicate_frame_detection():
    validator = FrameValidator((4, 4))
    assert validator.validate(frame()).accepted
    assert not validator.validate(frame()).accepted


def test_preprocessing_preserves_original():
    original = frame().pixels
    _, gray = FramePreprocessor().to_grayscale(frame())
    assert np.array_equal(original.shape[:2], gray.shape)
    assert gray.dtype == np.uint8


def test_residual_signed_integer_handling():
    grayscale = np.array([[0, 255], [10, 20]], dtype=np.uint8)
    residual = ResidualExtractor((5, 5)).extract(grayscale)
    assert residual.dtype == np.int16
    assert residual.min() >= -255 and residual.max() <= 255


def test_residual_kernel_rejects_even_kernel():
    with pytest.raises(ValueError):
        ResidualExtractor((4, 4))


def test_sample_collector_boundaries():
    collector = SampleCollector(batch_size=4, session_id="s1")
    batches = collector.add(
        np.arange(12, dtype=np.int16).reshape(3, 4),
        frame(),
    )
    assert len(batches) == 3
    assert all(batch.sample_count == 4 for batch in batches)
    assert collector.sample_count == 12


def test_sample_collector_rejects_source_mixing():
    collector = SampleCollector(batch_size=4, session_id="s1")
    collector.add(np.arange(2, dtype=np.int16), frame(source="a"))
    with pytest.raises(ValueError):
        collector.add(np.arange(4, dtype=np.int16), frame(source="b"))


def test_repetition_count_failure():
    test = RepetitionCountTest(threshold=3)
    event = test.update(np.array([1, 1, 1], dtype=np.int16))
    assert not event.passed


def test_adaptive_proportion_failure():
    test = AdaptiveProportionTest(window_size=10, threshold=8)
    event = test.update(np.ones(10, dtype=np.int16))
    assert not event.passed


def test_health_monitor_suspends(tmp_path):
    monitor = SourceHealthMonitor(3, 10, 8)
    with pytest.raises(HealthFailureError):
        monitor.evaluate(np.ones(10, dtype=np.int16))
    assert monitor.status == HealthStatus.SUSPENDED
    assert monitor.failures


def test_conditioner_is_deterministic():
    conditioner = CryptographicConditioner("sha256")
    first = conditioner.condition(b"\x00\xfftest", "source", "session")
    second = conditioner.condition(b"\x00\xfftest", "source", "session")
    assert first == second
    assert len(first) == 32


def test_conditioner_domain_separates_metadata():
    conditioner = CryptographicConditioner("sha256")
    assert conditioner.condition(b"x", "a", "1") != conditioner.condition(b"x", "b", "1")


def test_unknown_entropy_is_not_validated():
    accounting = EntropyAccounting(
        "test",
        "session",
        UnknownEntropyEstimator(),
        "sha256",
    )
    record = accounting.record(100, 32)
    assert record.status == EntropyStatus.UNKNOWN
    assert record.estimate is None


def test_secure_random_source_returns_bytes():
    random_source = PythonSecretsRandomSource()
    assert len(random_source.token_bytes(32)) == 32


def test_secure_random_source_rejects_bad_length():
    with pytest.raises(ValueError):
        PythonSecretsRandomSource().token_bytes(0)


@pytest.mark.parametrize("length", [1, 31, 32, 33, 64])
def test_key_derivation_output_length(length):
    trusted = TrustedKeyMaterial(bytes(32))
    key = OSAnchoredKeyDerivation.derive(trusted, b"test-context", length)
    assert len(key) == length


@pytest.mark.parametrize("length", [0, -1])
def test_key_derivation_rejects_nonpositive_length(length):
    trusted = TrustedKeyMaterial(bytes(32))
    with pytest.raises(ValueError):
        OSAnchoredKeyDerivation.derive(trusted, b"test-context", length)


def test_key_derivation_requires_trusted_key_material():
    with pytest.raises(TypeError):
        OSAnchoredKeyDerivation.derive(bytes(32), b"test-context", 32)
    with pytest.raises(ValueError):
        TrustedKeyMaterial(b"short")


def test_pipeline_shutdown_releases_mock_camera(tmp_path):
    camera = MockCamera()
    settings = Settings(output_dir=tmp_path, resolution=(4, 4), processing_batch_size=100)
    pipeline = EntropyPipeline(camera, settings, "test-session")
    pipeline.stop()
    assert camera.stopped
    assert not pipeline.running


def test_pipeline_run_counts_captured_processed_and_rejected_frames(tmp_path):
    camera = MockCamera()
    settings = Settings(
        output_dir=tmp_path,
        resolution=(4, 4),
        processing_batch_size=100,
    )
    pipeline = EntropyPipeline(camera, settings, "count-session")
    report = pipeline.run(frame_limit=2)
    assert report["frames_captured"] == 2
    assert report["frames_processed"] == 1
    assert report["frames_rejected"] == 1
    assert camera.stopped


def test_pipeline_rejects_invalid_frame_and_records_count(tmp_path):
    camera = MockCamera()
    settings = Settings(output_dir=tmp_path, resolution=(4, 4), processing_batch_size=100)
    pipeline = EntropyPipeline(camera, settings, "test-session")
    bad = CapturedFrame(
        np.ones((3, 3), dtype=np.float32),
        datetime.now(timezone.utc),
        1,
        "test",
    )
    assert not pipeline.process_frame(bad)
    assert pipeline.frames_rejected == 1


class MockCamera(CameraCapture):
    def __init__(self):
        self.started = False
        self.stopped = False
        self.disconnected = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def read_frame(self):
        if self.disconnected:
            raise RuntimeError("disconnected")
        return frame(source="test")


def test_invalid_channel_counts_are_rejected():
    validator = FrameValidator((4, 4))
    for channels in (1, 2, 4):
        pixels = np.ones((4, 4, channels), dtype=np.uint8)
        result = validator.validate(frame(pixels))
        assert not result.accepted
        assert any("channel count" in failure for failure in result.failures)


def test_validator_or_raise_uses_clear_exception():
    from entrochat.exceptions.errors import FrameValidationError

    with pytest.raises(FrameValidationError):
        FrameValidator((4, 4)).validate_or_raise(frame(np.ones((2, 2), dtype=np.float32)))


def test_residual_minimum_and_maximum_values():
    grayscale = np.array([[0, 255], [255, 0]], dtype=np.uint8)
    residual = ResidualExtractor((1, 1)).extract(grayscale)
    assert residual.dtype == np.int16
    assert residual.min() == 0
    assert residual.max() == 0
    checkerboard = np.array([[0, 255], [255, 0]], dtype=np.uint8)
    residual = ResidualExtractor((1, 1)).extract(checkerboard)
    assert residual.min() >= -255
    assert residual.max() <= 255


def test_collector_flush_resets_source_and_repeated_flush():
    collector = SampleCollector(batch_size=10, session_id="session-a")
    collector.add(np.arange(3, dtype=np.int16), frame(source="source-a"))
    first = collector.flush()
    second = collector.flush()
    assert len(first) == 1
    assert first[0].sample_count == 3
    assert second == []
    collector.add(np.arange(2, dtype=np.int16), frame(source="source-b"))
    assert collector.peek_pending()


def test_exact_batch_allows_following_different_source():
    collector = SampleCollector(batch_size=4, session_id="session-a")
    first_frame = frame(source="source-a")
    first = collector.add(np.arange(4, dtype=np.int16), first_frame)
    assert len(first) == 1
    assert first[0].source_id == "source-a"
    assert not collector.peek_pending()

    second_frame = frame(source="source-b")
    second = collector.add(np.arange(4, dtype=np.int16), second_frame)
    assert len(second) == 1
    assert second[0].source_id == "source-b"
    assert second[0].timestamp == second_frame.timestamp


def test_multiple_complete_batches_preserve_metadata():
    collector = SampleCollector(batch_size=4, session_id="session-a")
    current_frame = frame(source="source-a")
    batches = collector.add(np.arange(12, dtype=np.int16), current_frame)
    assert len(batches) == 3
    assert all(batch.sample_count == 4 for batch in batches)
    assert all(batch.source_id == "source-a" for batch in batches)
    assert all(batch.timestamp == current_frame.timestamp for batch in batches)
    assert not collector.peek_pending()


def test_complete_batch_followed_by_partial_batch_has_fresh_metadata():
    collector = SampleCollector(batch_size=4, session_id="session-a")
    complete_frame = frame(source="source-a")
    assert len(collector.add(np.arange(4, dtype=np.int16), complete_frame)) == 1

    partial_frame = frame(source="source-b")
    assert collector.add(np.arange(2, dtype=np.int16), partial_frame) == []
    flushed = collector.flush()
    assert len(flushed) == 1
    assert flushed[0].sample_count == 2
    assert flushed[0].source_id == "source-b"
    assert flushed[0].timestamp == partial_frame.timestamp


def test_repeated_flush_after_exact_batch_completion():
    collector = SampleCollector(batch_size=4, session_id="session-a")
    assert len(collector.add(np.arange(4, dtype=np.int16), frame())) == 1
    assert collector.flush() == []
    assert collector.flush() == []
    assert not collector.peek_pending()


def test_collector_session_switch_requires_empty_pending():
    collector = SampleCollector(batch_size=10, session_id="session-a")
    collector.add(np.arange(3, dtype=np.int16), frame(source="source-a"))
    with pytest.raises(ValueError):
        collector.switch_session("session-b")
    collector.clear_pending()
    collector.switch_session("session-b")
    assert collector.session_id == "session-b"


def test_repetition_threshold_boundary():
    threshold = RepetitionCountTest(threshold=3)
    assert threshold.update(np.array([1, 1], dtype=np.int16)).passed
    assert not threshold.update(np.array([1], dtype=np.int16)).passed


def test_adaptive_proportion_threshold_boundary():
    test = AdaptiveProportionTest(window_size=10, threshold=9)
    assert test.update(np.array([1] * 8 + [2, 3], dtype=np.int16)).passed
    assert not test.update(np.array([1] * 9 + [2], dtype=np.int16)).passed


def test_health_failure_does_not_mutate_collector(tmp_path):
    camera = MockCamera()
    settings = Settings(
        output_dir=tmp_path,
        resolution=(4, 4),
        processing_batch_size=4,
        health=Settings().health,
    )
    pipeline = EntropyPipeline(camera, settings, "health-session")
    pipeline.health.repetition._run_length = 62
    pipeline.health.repetition._run_value = 0
    residual_frame = frame(
        np.zeros((4, 4, 3), dtype=np.uint8),
        frame_id=1,
        source="test",
    )
    before_samples = pipeline.collector.sample_count
    before_batches = len(pipeline.conditioned_outputs)
    with pytest.raises(HealthFailureError):
        pipeline.process_frame(residual_frame)
    assert pipeline.collector.sample_count == before_samples
    assert len(pipeline.conditioned_outputs) == before_batches
    assert pipeline.accounting.input_sample_count == 0


def test_entropy_estimate_rejects_negative_and_missing_validation_evidence():
    with pytest.raises(ValueError):
        EntropyEstimate(EntropyStatus.EXPERIMENTAL, -0.1, "synthetic")
    with pytest.raises(ValueError):
        EntropyEstimate(EntropyStatus.EXPERIMENTAL, 0.5, "")
    with pytest.raises(ValueError):
        EntropyEstimate(EntropyStatus.VALIDATED, 0.5, "claimed", None)


def test_validated_entropy_requires_evidence():
    evidence = ValidatedEntropyEvidence(
        evaluation_id="eval-001",
        approver="reviewer",
        justification="independent evaluation",
    )
    estimate = EntropyEstimate(
        EntropyStatus.VALIDATED,
        0.5,
        "documented evaluation",
        evidence,
    )
    assert estimate.status == EntropyStatus.VALIDATED


def test_accounting_rejects_output_length_mismatch():
    accounting = EntropyAccounting(
        "test",
        "session",
        UnknownEntropyEstimator(),
        "sha256",
    )
    with pytest.raises(ValueError):
        accounting.record(10, 64)


def test_camera_pipeline_output_cannot_be_trusted_key_material():
    camera_output = bytes([1] * 32)
    with pytest.raises(TypeError):
        OSAnchoredKeyDerivation.derive(camera_output, b"camera", 32)


def test_conditioning_algorithm_domain_separation_empty_and_unicode():
    sha256 = CryptographicConditioner("sha256")
    sha512 = CryptographicConditioner("sha512")
    assert sha256.condition(b"", "\u6570\u636e", "\u4f1a\u6570") != sha512.condition(
        b"", "\u6570\u636e", "\u4f1a\u6570"
    )
    assert len(sha256.condition(b"", "source", "session")) == 32
    assert len(sha512.condition(b"", "source", "session")) == 64


def test_conditioning_version_change_changes_output():
    conditioner = CryptographicConditioner("sha256")
    original = conditioner.condition(b"payload", "source", "session")
    old_version = conditioner.VERSION
    conditioner.VERSION = old_version + 1
    changed = conditioner.condition(b"payload", "source", "session")
    conditioner.VERSION = old_version
    assert original != changed


def test_conditioned_output_storage_is_bounded(tmp_path):
    settings = Settings(
        output_dir=tmp_path,
        resolution=(4, 4),
        processing_batch_size=1,
        max_conditioned_outputs=2,
    )
    pipeline = EntropyPipeline(MockCamera(), settings, "bounded-session")
    residual = np.arange(16, dtype=np.int16).reshape(4, 4)
    for frame_id in range(3):
        pipeline.process_frame(
            frame(
                np.full((4, 4, 3), frame_id, dtype=np.uint8),
                frame_id=frame_id,
                source="test",
            )
        )
    assert len(pipeline.conditioned_outputs) <= 2


def test_shutdown_flushes_partial_batch(tmp_path):
    pipeline = EntropyPipeline(
        MockCamera(),
        Settings(
            output_dir=tmp_path,
            resolution=(4, 4),
            processing_batch_size=100,
        ),
        "shutdown-session",
    )
    pipeline.process_frame(
        frame(
            np.full((4, 4, 3), 7, dtype=np.uint8),
            frame_id=1,
            source="test",
        )
    )
    assert pipeline.collector.peek_pending()
    pipeline.stop()
    assert not pipeline.collector.peek_pending()
    assert pipeline.discarded_partial_samples == 0


def test_shutdown_does_not_recheck_previously_checked_samples(tmp_path):
    pipeline = EntropyPipeline(
        MockCamera(),
        Settings(
            output_dir=tmp_path,
            resolution=(4, 4),
            processing_batch_size=100,
        ),
        "single-health-check-session",
    )
    original_evaluate = pipeline.health.evaluate
    evaluated = []

    def counting_evaluate(values):
        evaluated.append(np.asarray(values).size)
        return original_evaluate(values)

    pipeline.health.evaluate = counting_evaluate
    pipeline.process_frame(frame(np.full((4, 4, 3), 9, dtype=np.uint8)))
    assert evaluated == [16]
    pipeline.stop()
    assert evaluated == [16]
    assert pipeline.accounting.input_sample_count == 16


def test_shutdown_discards_pending_samples_after_health_failure(tmp_path):
    pipeline = EntropyPipeline(
        MockCamera(),
        Settings(
            output_dir=tmp_path,
            resolution=(4, 4),
            processing_batch_size=100,
        ),
        "health-failure-shutdown-session",
    )
    pipeline.process_frame(frame(np.full((4, 4, 3), 9, dtype=np.uint8)))
    pipeline.health.repetition._run_value = 0
    pipeline.health.repetition._run_length = 63
    with pytest.raises(HealthFailureError):
        pipeline.process_frame(
            frame(np.zeros((4, 4, 3), dtype=np.uint8), frame_id=2)
        )
    assert pipeline.collector.sample_count == 16
    pipeline.stop()
    assert pipeline.collector.peek_pending() == b""
    assert pipeline.discarded_partial_samples == 16
    assert pipeline.discard_reasons


class SmokeTestCamera(CameraCapture):
    camera_index = 0

    def __init__(self, start_error=None, frames=None, read_error=None, start_delay=0):
        self.start_error = start_error
        self.frames = list(frames or [])
        self.read_error = read_error or FrameReadError("end of test stream")
        self.start_delay = start_delay
        self.stopped = False

    def start(self):
        if self.start_error:
            raise self.start_error
        time.sleep(self.start_delay)

    def stop(self):
        self.stopped = True

    def read_frame(self):
        if self.frames:
            return self.frames.pop(0)
        raise self.read_error


def test_webcam_smoke_test_releases_camera_on_unavailable(tmp_path):
    camera = SmokeTestCamera(
        start_error=CameraUnavailableError("test camera unavailable")
    )
    pipeline = EntropyPipeline(
        camera,
        Settings(
            output_dir=tmp_path,
            resolution=(4, 4),
            processing_batch_size=100,
        ),
        "smoke-unavailable",
    )
    result = run_smoke_capture(camera, pipeline, 0.1)
    assert result["camera_connection_status"] == "unavailable"
    assert result["camera_release_status"] == "released"
    assert camera.stopped


def test_webcam_smoke_test_reports_read_failure_and_releases(tmp_path):
    camera = SmokeTestCamera(read_error=FrameReadError("test read failure"))
    pipeline = EntropyPipeline(
        camera,
        Settings(
            output_dir=tmp_path,
            resolution=(4, 4),
            processing_batch_size=100,
        ),
        "smoke-read-failure",
    )
    result = run_smoke_capture(camera, pipeline, 0.1)
    assert result["camera_connection_status"] == "connected"
    assert result["capture_status"] == "read_failed"
    assert result["camera_release_status"] == "released"
    assert camera.stopped


def test_webcam_smoke_test_counts_invalid_frame_as_rejected(tmp_path):
    camera = SmokeTestCamera(
        frames=[
            CapturedFrame(
                np.ones((4, 4, 2), dtype=np.uint8),
                datetime.now(timezone.utc),
                1,
                "test",
            )
        ]
    )
    pipeline = EntropyPipeline(
        camera,
        Settings(
            output_dir=tmp_path,
            resolution=(4, 4),
            processing_batch_size=100,
        ),
        "smoke-invalid-frame",
    )
    result = run_smoke_capture(camera, pipeline, 0.1)
    assert result["frames_captured"] == 1
    assert result["frames_rejected"] == 1
    assert result["camera_release_status"] == "released"


def test_webcam_smoke_test_handles_keyboard_interrupt_and_releases(tmp_path):
    camera = SmokeTestCamera(read_error=KeyboardInterrupt())
    pipeline = EntropyPipeline(
        camera,
        Settings(
            output_dir=tmp_path,
            resolution=(4, 4),
            processing_batch_size=100,
        ),
        "smoke-interrupted",
    )
    result = run_smoke_capture(camera, pipeline, 0.1)
    assert result["capture_status"] == "interrupted"
    assert result["camera_release_status"] == "released"
    assert camera.stopped


def test_smoke_duration_budget_starts_after_camera_initialization(tmp_path):
    camera = SmokeTestCamera(
        frames=[frame()],
        start_delay=0.03,
    )
    pipeline = EntropyPipeline(
        camera,
        Settings(
            output_dir=tmp_path,
            resolution=(4, 4),
            processing_batch_size=100,
        ),
        "smoke-duration-budget",
    )
    result = run_smoke_capture(camera, pipeline, 0.01, max_frames=1)
    assert result["frames_captured"] == 1
    assert result["frames_processed"] == 1
    assert result["initialization_duration_seconds"] >= 0.03
    assert result["capture_duration_seconds"] >= 0
    assert result["camera_release_status"] == "released"


def test_smoke_reports_health_failure_without_bypassing_gate(tmp_path):
    camera = SmokeTestCamera(frames=[frame()])
    pipeline = EntropyPipeline(
        camera,
        Settings(
            output_dir=tmp_path,
            resolution=(4, 4),
            processing_batch_size=100,
            health=HealthSettings(
                repetition_threshold=2,
                proportion_window=10,
                proportion_threshold=8,
            ),
        ),
        "smoke-health-failure",
    )
    result = run_smoke_capture(camera, pipeline, 0.1, max_frames=1)
    assert result["frames_captured"] == 1
    assert result["frames_processed"] == 0
    assert result["capture_status"] == "health_failed"
    assert result["health_status"] == "suspended"
    assert result["camera_release_status"] == "released"
