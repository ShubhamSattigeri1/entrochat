"""Collect a stationary real webcam dataset without entropy claims."""

import argparse
from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import uuid

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from entrochat.capture.webcam import OpenCVWebcamCapture
from entrochat.config.settings import Settings
from entrochat.phase8.capture import collect_real_session
from entrochat.phase8.layout import DatasetLayout


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera-index", type=int, default=0)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--warmup-seconds", type=float, default=2.0)
    parser.add_argument("--duration-seconds", type=float, default=10.0)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument(
        "--collection",
        choices=("baseline", "repeated_sessions"),
        default="repeated_sessions",
    )
    args = parser.parse_args()
    if args.camera_index < 0:
        parser.error("--camera-index must be non-negative")
    if args.width <= 0 or args.height <= 0:
        parser.error("--width and --height must be positive")
    if args.warmup_seconds < 0 or args.duration_seconds <= 0:
        parser.error("warmup must be nonnegative and duration must be positive")

    layout = DatasetLayout(PROJECT_ROOT / "reports" / "phase8").ensure()
    session_id = str(uuid.uuid4())
    dataset_id = (
        f"webcam-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
        f"-{session_id[:8]}"
    )
    output_dir = args.output_dir or (
        getattr(layout, args.collection) / session_id
    )
    if not output_dir.is_absolute():
        output_dir = PROJECT_ROOT / output_dir

    settings = replace(
        Settings.from_environment(),
        camera_index=args.camera_index,
        resolution=(args.width, args.height),
    )
    camera = OpenCVWebcamCapture(
        camera_index=args.camera_index,
        resolution=settings.resolution,
        fps_target=settings.fps_target,
        timeout_seconds=settings.capture_timeout_seconds,
        source_id=settings.source_id,
    )
    result = collect_real_session(
        camera,
        output_dir,
        settings,
        warmup_seconds=args.warmup_seconds,
        recording_seconds=args.duration_seconds,
        dataset_id=dataset_id,
        session_id=session_id,
    )
    summary = {
        "dataset_id": result.dataset_id,
        "session_id": result.session_id,
        "source_type": "real",
        "camera_index": args.camera_index,
        "requested_resolution": [args.width, args.height],
        "frames_saved": result.frames_saved,
        "frames_rejected": result.frames_rejected,
        "warmup_seconds_configured": result.warmup_seconds,
        "recording_seconds_configured": result.recording_seconds,
        "recording_seconds_actual": round(result.actual_recording_seconds, 3),
        "capture_status": result.status,
        "camera_release_status": (
            "released" if result.status != "release_failed" else "release_failed"
        ),
        "entropy_status": "unknown",
        "error": result.error,
        "manifest_path": str(result.manifest_path),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    summary_path = layout.summaries / f"{session_id}-capture.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    shutil.copy2(
        result.manifest_path,
        layout.metadata / f"{session_id}-manifest.csv",
    )
    print(json.dumps(summary, indent=2))
    print(f"Capture summary: {summary_path}")
    return 0 if result.status in {"completed", "interrupted"} else 1


if __name__ == "__main__":
    sys.exit(main())
