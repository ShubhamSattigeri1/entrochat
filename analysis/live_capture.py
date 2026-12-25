
import cv2
import csv
import time
from pathlib import Path
from datetime import datetime

import numpy as np

# ---------------- CONFIGURATION ----------------

REPORT_DIR = Path("reports")
REPORT_DIR.mkdir(exist_ok=True)

OUTPUT_FILE = REPORT_DIR / "live_camera_analysis.csv"

CAMERA_INDEX = 0
FRAME_WIDTH = 640
FRAME_HEIGHT = 480
PROCESS_EVERY_N_FRAMES = 3

# Save one PNG for every 10 analyzed frames.
SAVE_EVERY_N_PROCESSED = 10

# ------------------------------------------------


def calculate_correlation(first, second):
    if first is None or second is None:
        return None

    if first.shape != second.shape:
        return None

    first = first.astype(np.float32).ravel()
    second = second.astype(np.float32).ravel()

    if np.std(first) == 0 or np.std(second) == 0:
        return None

    return float(np.corrcoef(first, second)[0, 1])


def calculate_spatial_correlations(gray):
    horizontal = calculate_correlation(
        gray[:, :-1],
        gray[:, 1:]
    )

    vertical = calculate_correlation(
        gray[:-1, :],
        gray[1:, :]
    )

    return horizontal, vertical


def main():
    camera = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)

    if not camera.isOpened():
        raise RuntimeError(
            "Camera not detected. Check CAMERA_INDEX."
        )

    camera.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)
    camera.set(cv2.CAP_PROP_FPS, 15)

    previous_gray = None
    previous_read_time = None

    frame_count = 0
    processed_count = 0
    duplicate_count = 0

    start_time = time.perf_counter()

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    frame_dir = REPORT_DIR / "captured_frames" / run_id
    frame_dir.mkdir(parents=True, exist_ok=True)

    print("EntroChat Phase 2 camera analysis started.")
    print("Selected frames will be saved as lossless PNG.")
    print("Press Q to stop.")

    fieldnames = [
        "timestamp",
        "frame_number",
        "width",
        "height",
        "mean",
        "std",
        "min",
        "max",
        "unique_values",
        "temporal_correlation",
        "exact_duplicate",
        "mean_absolute_difference",
        "changed_pixel_fraction",
        "horizontal_correlation",
        "vertical_correlation",
        "read_interval_ms",
        "saved_frame",
    ]

    with open(OUTPUT_FILE, "w", newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=fieldnames
        )
        writer.writeheader()

        try:
            while True:
                success, frame = camera.read()
                read_time = time.perf_counter()

                if not success:
                    print("Unable to receive camera frame.")
                    break

                frame_count += 1

                gray = cv2.cvtColor(
                    frame,
                    cv2.COLOR_BGR2GRAY
                )

                read_interval_ms = None

                if previous_read_time is not None:
                    read_interval_ms = (
                        read_time - previous_read_time
                    ) * 1000

                previous_read_time = read_time

                if frame_count % PROCESS_EVERY_N_FRAMES == 0:
                    height, width = gray.shape

                    temporal_correlation = calculate_correlation(
                        previous_gray,
                        gray
                    )

                    exact_duplicate = False
                    mean_absolute_difference = None
                    changed_pixel_fraction = None

                    if previous_gray is not None:
                        difference = cv2.absdiff(
                            previous_gray,
                            gray
                        )

                        exact_duplicate = bool(
                            np.array_equal(previous_gray, gray)
                        )

                        mean_absolute_difference = float(
                            np.mean(difference)
                        )

                        changed_pixel_fraction = float(
                            np.mean(difference > 0)
                        )

                        if exact_duplicate:
                            duplicate_count += 1

                    horizontal_corr, vertical_corr = (
                        calculate_spatial_correlations(gray)
                    )

                    saved_frame = ""

                    if (
                        processed_count % SAVE_EVERY_N_PROCESSED == 0
                    ):
                        filename = (
                            f"frame_{frame_count:07d}.png"
                        )

                        image_path = frame_dir / filename

                        if cv2.imwrite(str(image_path), gray):
                            saved_frame = str(image_path)

                    row = {
                        "timestamp": datetime.now().isoformat(),
                        "frame_number": frame_count,
                        "width": width,
                        "height": height,
                        "mean": float(np.mean(gray)),
                        "std": float(np.std(gray)),
                        "min": int(np.min(gray)),
                        "max": int(np.max(gray)),
                        "unique_values": int(np.unique(gray).size),
                        "temporal_correlation": temporal_correlation,
                        "exact_duplicate": exact_duplicate,
                        "mean_absolute_difference": mean_absolute_difference,
                        "changed_pixel_fraction": changed_pixel_fraction,
                        "horizontal_correlation": horizontal_corr,
                        "vertical_correlation": vertical_corr,
                        "read_interval_ms": read_interval_ms,
                        "saved_frame": saved_frame,
                    }

                    writer.writerow(row)
                    csv_file.flush()

                    processed_count += 1
                    previous_gray = gray.copy()

                    correlation_text = (
                        f"{temporal_correlation:.4f}"
                        if temporal_correlation is not None
                        else "N/A"
                    )

                    print(
                        f"Frame {frame_count} | "
                        f"Mean: {row['mean']:.2f} | "
                        f"Temporal Corr: {correlation_text} | "
                        f"Duplicate: {exact_duplicate}"
                    )

                display = cv2.resize(
                    frame,
                    (FRAME_WIDTH, FRAME_HEIGHT)
                )

                cv2.putText(
                    display,
                    f"EntroChat | Frames: {frame_count}",
                    (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 255, 0),
                    2,
                )

                cv2.imshow("EntroChat Live Camera", display)

                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

        finally:
            camera.release()
            cv2.destroyAllWindows()

    duration = time.perf_counter() - start_time

    print("\n===== ENTROCHAT PHASE 2 RESULTS =====")
    print(f"Total frames received: {frame_count}")
    print(f"Frames analyzed: {processed_count}")
    print(f"Exact duplicate samples: {duplicate_count}")
    print(f"Duration: {duration:.2f} seconds")
    print(f"CSV report: {OUTPUT_FILE}")
    print(f"Saved PNG frames: {frame_dir}")


if __name__ == "__main__":
    main()
