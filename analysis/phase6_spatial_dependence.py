
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CAPTURE_ROOT = ROOT / "reports" / "phase4_static"
SAMPLE_ROOT = ROOT / "reports" / "phase6_analysis"

GRID_STEP = 20


def safe_correlation(a, b):
    a = a.astype(np.float64)
    b = b.astype(np.float64)

    if np.std(a) == 0 or np.std(b) == 0:
        return np.nan

    return float(np.corrcoef(a, b)[0, 1])


def summarize(values):
    values = np.asarray(values, dtype=np.float64)
    values = values[np.isfinite(values)]

    if len(values) == 0:
        return None

    return {
        "count": len(values),
        "mean": float(np.mean(values)),
        "median": float(np.median(values)),
        "mean_absolute": float(np.mean(np.abs(values))),
        "p90_absolute": float(np.quantile(np.abs(values), 0.90)),
    }


def main():
    sample_runs = [
        p for p in SAMPLE_ROOT.iterdir()
        if p.is_dir() and (p / "residual_samples.npy").exists()
    ]

    if not sample_runs:
        raise FileNotFoundError("No Phase 6.1 sample matrix found.")

    run_dir = max(sample_runs, key=lambda p: p.stat().st_mtime)
    data = np.load(run_dir / "residual_samples.npy")

    capture_dir = CAPTURE_ROOT / run_dir.name
    metadata = capture_dir / "metadata.csv"

    if not metadata.exists():
        raise FileNotFoundError("Matching Phase 4 capture not found.")

    import pandas as pd
    metadata_df = pd.read_csv(metadata)

    first_frame = cv2.imread(
        str(capture_dir / metadata_df.iloc[0]["saved_filename"]),
        cv2.IMREAD_GRAYSCALE
    )

    if first_frame is None:
        raise ValueError("Could not read first capture frame.")

    height, width = first_frame.shape

    xs = list(range(GRID_STEP, width - GRID_STEP, GRID_STEP))
    ys = list(range(GRID_STEP, height - GRID_STEP, GRID_STEP))

    coordinates = [(x, y) for y in ys for x in xs]

    if len(coordinates) != data.shape[1]:
        raise ValueError("Pixel coordinate count does not match sample matrix.")

    columns = len(xs)

    horizontal = []
    vertical = []

    for index in range(data.shape[1]):
        row = index // columns
        col = index % columns

        # Compare each location with its right-hand neighbor.
        if col + 1 < columns:
            horizontal.append(
                safe_correlation(data[:, index], data[:, index + 1])
            )

        # Compare each location with its lower neighbor.
        if row + 1 < len(ys):
            vertical.append(
                safe_correlation(
                    data[:, index],
                    data[:, index + columns]
                )
            )

    horizontal_stats = summarize(horizontal)
    vertical_stats = summarize(vertical)

    # Check whether the average residual shifts across frames.
    frame_means = np.mean(data.astype(np.float64), axis=1)

    summary = [
        "ENTROCHAT - PHASE 6.3 SPATIAL DEPENDENCE",
        "=" * 52,
        f"Frames: {data.shape[0]}",
        f"Pixel locations: {data.shape[1]}",
        f"Grid dimensions: {len(ys)} rows x {columns} columns",
        "",
        "HORIZONTAL NEIGHBOR CORRELATION",
    ]

    for key, value in horizontal_stats.items():
        summary.append(f"{key}: {value:.6f}" if isinstance(value, float)
                       else f"{key}: {value}")

    summary.extend([
        "",
        "VERTICAL NEIGHBOR CORRELATION",
    ])

    for key, value in vertical_stats.items():
        summary.append(f"{key}: {value:.6f}" if isinstance(value, float)
                       else f"{key}: {value}")

    summary.extend([
        "",
        "FRAME-WISE MEAN RESIDUAL",
        f"Mean: {frame_means.mean():.6f}",
        f"Standard deviation: {frame_means.std():.6f}",
        f"Minimum: {frame_means.min():.6f}",
        f"Maximum: {frame_means.max():.6f}",
        "",
        "LIMITATIONS",
        "Neighbor correlation checks only selected spatial relationships.",
        "Low correlation does not prove independence.",
        "These are processed webcam residuals, not validated",
        "independent entropy samples.",
    ])

    output_path = run_dir / "phase6_3_summary.txt"
    output_path.write_text("\n".join(summary), encoding="utf-8")

    print("\n".join(summary))
    print(f"\nSummary: {output_path}")


if __name__ == "__main__":
    main()
