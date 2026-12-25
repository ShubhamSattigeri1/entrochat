
from pathlib import Path
from datetime import datetime
import csv
import time

import cv2
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_ROOT = PROJECT_ROOT / "reports" / "phase4_static"

CAMERA_INDEX = 0
WIDTH = 640
HEIGHT = 480
WARMUP_SECONDS = 5
CAPTURE_SECONDS = 20


def main():
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = OUTPUT_ROOT / run_id
    output_dir.mkdir(parents=True, exist_ok=True)

    camera = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)

    if not camera.isOpened():
        raise RuntimeError("Could not open laptop camera.")

    camera.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)

    print("Camera opened.")
    print("Keep the camera and scene completely stationary.")
    print(f"Warming up for {WARMUP_SECONDS} seconds...")

    warmup_end = time.perf_counter() + WARMUP_SECONDS

    while time.perf_counter() < warmup_end:
        ret, frame = camera.read()
        if not ret:
            print("Warning: camera frame read failed during warm-up.")

        if ret:
            cv2.imshow("Phase 4 - Static Scene", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            camera.release()
            cv2.destroyAllWindows()
            print("Capture cancelled.")
            return

    print(f"\nRecording for {CAPTURE_SECONDS} seconds...")
    print("Press Q to stop early.")

    metadata_path = output_dir / "metadata.csv"
    frame_count = 0
    failed_reads = 0
    start = time.perf_counter()
    previous_read = None

    with metadata_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow([
            "frame_number",
            "timestamp",
            "elapsed_seconds",
            "read_interval_ms",
            "mean_intensity",
            "std_intensity",
            "saved_filename",
        ])

        while time.perf_counter() - start < CAPTURE_SECONDS:
            read_start = time.perf_counter()
            ret, frame = camera.read()
            read_end = time.perf_counter()

            if not ret:
                failed_reads += 1
                continue

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            frame_count += 1

            filename = f"frame_{frame_count:06d}.png"
            cv2.imwrite(str(output_dir / filename), gray)

            interval_ms = None
            if previous_read is not None:
                interval_ms = (read_start - previous_read) * 1000

            previous_read = read_start
            elapsed = read_end - start

            writer.writerow([
                frame_count,
                datetime.now().isoformat(),
                round(elapsed, 4),
                round(interval_ms, 3) if interval_ms is not None else "",
                round(float(np.mean(gray)), 4),
                round(float(np.std(gray)), 4),
                filename,
            ])
            file.flush()

            cv2.imshow("Phase 4 - Static Scene", frame)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                print("Stopped early by user.")
                break

    camera.release()
    cv2.destroyAllWindows()

    elapsed_total = time.perf_counter() - start

    print("\nPHASE 4 CAPTURE COMPLETE")
    print("------------------------")
    print(f"Frames saved: {frame_count}")
    print(f"Failed reads: {failed_reads}")
    print(f"Elapsed time: {elapsed_total:.2f} seconds")
    print(f"Average capture rate: {frame_count / elapsed_total:.2f} FPS")
    print(f"Output folder: {output_dir}")
    print(f"Metadata: {metadata_path}")


if __name__ == "__main__":
    main()
