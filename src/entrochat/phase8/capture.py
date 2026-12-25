from dataclasses import dataclass
import logging
import math
from pathlib import Path
import time
import uuid

import cv2

from ..capture.base import CameraCapture
from ..config.settings import Settings
from ..processing.validator import FrameValidator
from . import PHASE8_PIPELINE_VERSION
from .manifest import write_manifest


LOGGER = logging.getLogger("entrochat.phase8.capture")


@dataclass(frozen=True)
class CaptureResult:
    dataset_id: str
    session_id: str
    output_dir: Path
    frames_saved: int
    frames_rejected: int
    warmup_seconds: float
    recording_seconds: float
    actual_recording_seconds: float
    status: str
    error: str | None
    manifest_path: Path


def collect_real_session(
    camera: CameraCapture,
    output_dir: Path,
    settings: Settings,
    warmup_seconds: float = 2.0,
    recording_seconds: float = 10.0,
    dataset_id: str | None = None,
    session_id: str | None = None,
) -> CaptureResult:
    if not math.isfinite(warmup_seconds) or warmup_seconds < 0:
        raise ValueError("warmup_seconds must be finite and nonnegative")
    if not math.isfinite(recording_seconds) or recording_seconds <= 0:
        raise ValueError("recording_seconds must be finite and positive")

    dataset_id = dataset_id or "real-" + uuid.uuid4().hex[:12]
    session_id = session_id or uuid.uuid4().hex
    output_dir.mkdir(parents=True, exist_ok=False)
    validator = FrameValidator(settings.resolution, detect_duplicates=False)
    rows: list[dict] = []
    rejected = 0
    status = "completed"
    error: str | None = None
    actual_recording_seconds = 0.0

    try:
        camera.start()
        warmup_deadline = time.monotonic() + warmup_seconds
        while time.monotonic() < warmup_deadline:
            camera.read_frame()

        recording_start = time.monotonic()
        recording_deadline = recording_start + recording_seconds
        try:
            while time.monotonic() < recording_deadline:
                frame = camera.read_frame()
                validation = validator.validate(frame)
                if not validation.accepted:
                    rejected += 1
                    LOGGER.warning(
                        "Rejected capture frame %s: %s",
                        frame.frame_id,
                        validation.failures,
                    )
                    continue
                height, width = frame.pixels.shape[:2]
                frame_number = len(rows) + 1
                filename = f"frame_{frame_number:06d}.png"
                destination = output_dir / filename
                if not cv2.imwrite(str(destination), frame.pixels):
                    raise OSError(f"Could not save captured frame to {destination}")
                rows.append({
                    "dataset_id": dataset_id,
                    "session_id": session_id,
                    "source_type": "real",
                    "original_source_frame": f"camera-frame-{frame.frame_id}",
                    "frame_number": frame_number,
                    "capture_timestamp": frame.timestamp.isoformat(),
                    "resolution_width": width,
                    "resolution_height": height,
                    "transformation_name": "",
                    "transformation_parameters": "",
                    "random_seed": "",
                    "processing_pipeline_version": PHASE8_PIPELINE_VERSION,
                    "filename": filename,
                })
        finally:
            actual_recording_seconds = time.monotonic() - recording_start
    except KeyboardInterrupt:
        status = "interrupted"
    except Exception as exc:
        status = "failed"
        error = f"{type(exc).__name__}: {exc}"
        LOGGER.error("Real dataset capture failed: %s", error)
    finally:
        try:
            camera.stop()
        except Exception as exc:
            status = "release_failed"
            release_error = f"{type(exc).__name__}: {exc}"
            error = f"{error}; {release_error}" if error else release_error
            LOGGER.exception("Camera release failed")

    manifest_path = output_dir / "manifest.csv"
    write_manifest(manifest_path, rows)
    return CaptureResult(
        dataset_id=dataset_id,
        session_id=session_id,
        output_dir=output_dir,
        frames_saved=len(rows),
        frames_rejected=rejected,
        warmup_seconds=warmup_seconds,
        recording_seconds=recording_seconds,
        actual_recording_seconds=actual_recording_seconds,
        status=status,
        error=error,
        manifest_path=manifest_path,
    )
