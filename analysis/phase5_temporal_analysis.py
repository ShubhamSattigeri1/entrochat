
from pathlib import Path

import cv2
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
CAPTURE_ROOT = ROOT / "reports" / "phase4_static"
OUTPUT_ROOT = ROOT / "reports" / "phase5_analysis"

GRID_STEP = 20


def autocorrelation(series, lag):
    a = series[:-lag].astype(np.float64)
    b = series[lag:].astype(np.float64)

    if len(a) < 2 or np.std(a) == 0 or np.std(b) == 0:
        return np.nan

    return float(np.corrcoef(a, b)[0, 1])


def main():
    runs = [
        p for p in CAPTURE_ROOT.iterdir()
        if p.is_dir() and (p / "metadata.csv").exists()
    ]

    if not runs:
        raise FileNotFoundError("No Phase 4 capture found.")

    capture_dir = max(runs, key=lambda p: p.stat().st_mtime)
    metadata = pd.read_csv(capture_dir / "metadata.csv")

    raw_samples = []
    residual_samples = []
    coordinates = []

    first_shape = None

    print(f"Reading capture: {capture_dir}")

    for row in metadata.itertuples(index=False):
        path = capture_dir / row.saved_filename
        frame = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)

        if frame is None:
            continue

        if first_shape is None:
            first_shape = frame.shape
            height, width = first_shape

            ys = list(range(GRID_STEP, height - GRID_STEP, GRID_STEP))
            xs = list(range(GRID_STEP, width - GRID_STEP, GRID_STEP))

            coordinates = [(x, y) for y in ys for x in xs]

        if frame.shape != first_shape:
            continue

        blurred = cv2.GaussianBlur(frame, (5, 5), 0)
        residual = frame.astype(np.int16) - blurred.astype(np.int16)

        raw_samples.append([
            int(frame[y, x]) for x, y in coordinates
        ])

        residual_samples.append([
            int(residual[y, x]) for x, y in coordinates
        ])

    if len(raw_samples) < 10:
        raise ValueError("Not enough readable frames.")

    raw = np.asarray(raw_samples, dtype=np.float32)
    residual = np.asarray(residual_samples, dtype=np.float32)

    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    output_dir = OUTPUT_ROOT / capture_dir.name
    output_dir.mkdir(parents=True, exist_ok=True)

    rows = []

    for index, (x, y) in enumerate(coordinates):
        raw_series = raw[:, index]
        residual_series = residual[:, index]

        rows.append({
            "x": x,
            "y": y,
            "raw_temporal_std": float(np.std(raw_series)),
            "residual_temporal_std": float(np.std(residual_series)),
            "raw_lag1_correlation": autocorrelation(raw_series, 1),
            "raw_lag2_correlation": autocorrelation(raw_series, 2),
            "raw_lag5_correlation": autocorrelation(raw_series, 5),
            "residual_lag1_correlation": autocorrelation(
                residual_series, 1
            ),
            "residual_lag2_correlation": autocorrelation(
                residual_series, 2
            ),
            "residual_lag5_correlation": autocorrelation(
                residual_series, 5
            ),
        })

    df = pd.DataFrame(rows)
    report = output_dir / "fixed_pixel_temporal_analysis.csv"
    df.to_csv(report, index=False)

    summary = [
        "ENTROCHAT - PHASE 5 TEMPORAL ANALYSIS",
        "=" * 45,
        f"Frames analyzed: {len(raw)}",
        f"Pixel locations sampled: {len(coordinates)}",
        f"Grid spacing: {GRID_STEP} pixels",
        "",
        "RAW PIXEL TEMPORAL STANDARD DEVIATION",
        f"Mean: {df['raw_temporal_std'].mean():.6f}",
        f"Median: {df['raw_temporal_std'].median():.6f}",
        "",
        "RESIDUAL PIXEL TEMPORAL STANDARD DEVIATION",
        f"Mean: {df['residual_temporal_std'].mean():.6f}",
        f"Median: {df['residual_temporal_std'].median():.6f}",
        "",
        "RAW PIXEL AUTOCORRELATION",
        f"Lag 1: {df['raw_lag1_correlation'].mean():.6f}",
        f"Lag 2: {df['raw_lag2_correlation'].mean():.6f}",
        f"Lag 5: {df['raw_lag5_correlation'].mean():.6f}",
        "",
        "RESIDUAL PIXEL AUTOCORRELATION",
        f"Lag 1: {df['residual_lag1_correlation'].mean():.6f}",
        f"Lag 2: {df['residual_lag2_correlation'].mean():.6f}",
        f"Lag 5: {df['residual_lag5_correlation'].mean():.6f}",
        "",
        "LIMITATION",
        "These measurements characterize processed webcam output.",
        "They do not establish independent or cryptographically",
        "unpredictable sensor noise.",
    ]

    summary_path = output_dir / "phase5_summary.txt"
    summary_path.write_text("\n".join(summary), encoding="utf-8")

    print("\n".join(summary))
    print(f"\nDetailed CSV: {report}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    main()
