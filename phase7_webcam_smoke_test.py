"""Short webcam-to-pipeline integration smoke test; not an entropy test."""

import argparse
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sys
import time
import uuid

import cv2

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from entrochat.capture.base import CameraCapture
from entrochat.capture.webcam import OpenCVWebcamCapture
from entrochat.config.settings import Settings
from entrochat.exceptions.errors import (
    CameraUnavailableError,
    EntroChatError,
    FrameReadError,
    HealthFailureError,
)
from entrochat.pipeline.engine import EntropyPipeline


MAX_DURATION_SECONDS = 60.0
LOGGER = logging.getLogger("entrochat.webcam_smoke")


def run_smoke_capture(
    camera: CameraCapture,
    pipeline: EntropyPipeline,
    duration_seconds: float,
    camera_index: int = 0,
    max_frames: int | None = None,
) -> dict:
    if duration_seconds <= 0 or duration_seconds > MAX_DURATION_SECONDS:
        raise ValueError(
            f"duration_seconds must be greater than 0 and at most "
            f"{MAX_DURATION_SECONDS:g}"
        )
    if max_frames is not None and max_frames <= 0:
        raise ValueError("max_frames must be positive when specified")

    connection_status = "not_attempted"
    capture_status = "not_started"
    shutdown_status = "not_attempted"
    error: str | None = None
    frames_captured = 0
    initialization_started = time.monotonic()
    capture_started: float | None = None
    capture_ended: float | None = None

    try:
        camera.start()
        connection_status = "connected"
        capture_status = "capturing"
        capture_started = time.monotonic()
        deadline = capture_started + duration_seconds
        LOGGER.info(
            "Capture window started duration_seconds=%.3f deadline_monotonic=%.6f",
            duration_seconds,
            deadline,
        )
        while (
            time.monotonic() < deadline
            and (max_frames is None or frames_captured < max_frames)
        ):
            frame = camera.read_frame()
            frames_captured += 1
            LOGGER.info(
                "Frame reached pipeline frame_id=%d source=%s shape=%s dtype=%s",
                frame.frame_id,
                frame.source_id,
                frame.pixels.shape,
                frame.pixels.dtype,
            )
            accepted = pipeline.process_frame(frame)
            LOGGER.info(
                "Pipeline returned frame_id=%d accepted=%s",
                frame.frame_id,
                accepted,
            )
        capture_status = "completed"
    except KeyboardInterrupt:
        capture_status = "interrupted"
        error = "KeyboardInterrupt"
    except CameraUnavailableError as exc:
        connection_status = (
            "disconnected" if connection_status == "connected" else "unavailable"
        )
        capture_status = "camera_error"
        error = f"{type(exc).__name__}: {exc}"
    except FrameReadError as exc:
        capture_status = "read_failed"
        error = f"{type(exc).__name__}: {exc}"
    except cv2.error as exc:
        connection_status = (
            "access_failed" if connection_status != "connected" else "capture_failed"
        )
        capture_status = "camera_error"
        error = f"OpenCV error: {exc}"
    except HealthFailureError as exc:
        capture_status = "health_failed"
        error = f"{type(exc).__name__}: {exc}"
    except EntroChatError as exc:
        capture_status = "pipeline_error"
        error = f"{type(exc).__name__}: {exc}"
    except Exception as exc:
        capture_status = "pipeline_error"
        error = f"{type(exc).__name__}: {exc}"
    finally:
        capture_ended = time.monotonic()
        try:
            pipeline.stop()
            shutdown_status = "released"
        except Exception as exc:
            shutdown_status = "release_failed"
            message = f"shutdown {type(exc).__name__}: {exc}"
            error = f"{error}; {message}" if error else message

    records = pipeline.accounting.records
    entropy_status = records[-1].status.value if records else "unknown"
    return {
        "session_id": pipeline.session_id,
        "camera": "laptop_webcam",
        "camera_index": camera_index,
        "camera_backend": getattr(camera, "actual_backend", None),
        "actual_resolution": getattr(camera, "actual_resolution", None),
        "actual_fps": getattr(camera, "actual_fps", None),
        "camera_connection_status": connection_status,
        "capture_status": capture_status,
        "frames_captured": frames_captured,
        "frames_processed": pipeline.frames_processed,
        "frames_rejected": pipeline.frames_rejected,
        "samples_collected": pipeline.collector.sample_count,
        "health_status": pipeline.health.status.value,
        "entropy_status": entropy_status,
        "initialization_duration_seconds": round(
            (capture_started if capture_started is not None else capture_ended)
            - initialization_started,
            3,
        ),
        "capture_duration_seconds": round(
            capture_ended - capture_started if capture_started is not None else 0.0,
            3,
        ),
        "camera_release_status": shutdown_status,
        "error": error,
        "production_ready": False,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Capture a short webcam sample through the EntroChat pipeline."
    )
    parser.add_argument("--camera-index", type=int, default=0)
    parser.add_argument("--duration-seconds", type=float, default=10.0)
    parser.add_argument(
        "--max-frames",
        type=int,
        default=None,
        help="Optional frame cap for a one-frame diagnostic (for example, 1).",
    )
    args = parser.parse_args()
    if args.camera_index < 0:
        parser.error("--camera-index must be non-negative")
    if not 0 < args.duration_seconds <= MAX_DURATION_SECONDS:
        parser.error(
            f"--duration-seconds must be greater than 0 and at most "
            f"{MAX_DURATION_SECONDS:g}"
        )
    if args.max_frames is not None and args.max_frames <= 0:
        parser.error("--max-frames must be positive")
    return args


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = _parse_args()
    settings = Settings.from_environment()
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    session_id = str(uuid.uuid4())
    camera = OpenCVWebcamCapture(
        camera_index=args.camera_index,
        resolution=settings.resolution,
        fps_target=settings.fps_target,
        timeout_seconds=settings.capture_timeout_seconds,
        source_id=settings.source_id,
    )
    pipeline = EntropyPipeline(camera, settings, session_id)
    summary = run_smoke_capture(
        camera,
        pipeline,
        args.duration_seconds,
        camera_index=args.camera_index,
        max_frames=args.max_frames,
    )
    report_path = settings.output_dir / f"webcam-smoke-{session_id}.json"
    report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"JSON summary: {report_path}")
    return 0 if summary["capture_status"] == "completed" and summary[
        "camera_release_status"
    ] == "released" else 1


if __name__ == "__main__":
    sys.exit(main())
