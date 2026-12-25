
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

CAPTURE_ROOT = ROOT / "reports" / "phase4_static"
OUTPUT_ROOT = ROOT / "reports" / "phase6_analysis"

GRID_STEP = 20


def main():
    runs = [
        p for p in CAPTURE_ROOT.iterdir()
        if p.is_dir() and (p / "metadata.csv").exists()
    ]

    if not runs:
        raise FileNotFoundError("No Phase 4 capture found.")

    capture_dir = max(runs, key=lambda p: p.stat().st_mtime)
    metadata = pd.read_csv(capture_dir / "metadata.csv")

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

            ys = range(GRID_STEP, height - GRID_STEP, GRID_STEP)
            xs = range(GRID_STEP, width - GRID_STEP, GRID_STEP)

            coordinates = [
                (x, y) for y in ys for x in xs
            ]

        if frame.shape != first_shape:
            continue

        blurred = cv2.GaussianBlur(frame, (5, 5), 0)

        residual = (
            frame.astype(np.int16)
            - blurred.astype(np.int16)
        )

        samples = [
            int(residual[y, x])
            for x, y in coordinates
        ]

        residual_samples.append(samples)

    if len(residual_samples) < 10:
        raise ValueError("Not enough readable frames.")

    data = np.asarray(residual_samples, dtype=np.int16)

    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)

    output_dir = OUTPUT_ROOT / capture_dir.name
    output_dir.mkdir(parents=True, exist_ok=True)

    # Save the actual extracted sample matrix.
    np.save(output_dir / "residual_samples.npy", data)

    # Flattened histogram of residual values.
    values, counts = np.unique(data, return_counts=True)

    histogram = pd.DataFrame({
        "residual_value": values,
        "count": counts,
        "frequency": counts / data.size,
    })

    histogram.to_csv(
        output_dir / "residual_value_histogram.csv",
        index=False
    )

    flat = data.astype(np.float64).ravel()

    summary = [
        "ENTROCHAT - PHASE 6.1 RESIDUAL SAMPLE ANALYSIS",
        "=" * 52,
        f"Frames analyzed: {data.shape[0]}",
        f"Pixel locations: {data.shape[1]}",
        f"Total residual samples: {data.size}",
        "",
        "RESIDUAL VALUE STATISTICS",
        f"Minimum: {flat.min():.0f}",
        f"Maximum: {flat.max():.0f}",
        f"Mean: {flat.mean():.6f}",
        f"Standard deviation: {flat.std():.6f}",
        f"Unique residual values: {len(values)}",
        f"Zero-value percentage: {np.mean(flat == 0) * 100:.4f}%",
        "",
        "MOST FREQUENT RESIDUAL VALUES",
    ]

    top_indices = np.argsort(counts)[::-1][:10]

    for index in top_indices:
        summary.append(
            f"Value {values[index]}: "
            f"{counts[index]} samples "
            f"({counts[index] / data.size * 100:.4f}%)"
        )

    summary.extend([
        "",
        "IMPORTANT LIMITATION",
        "This is a distribution of processed webcam residuals.",
        "Pooling samples does not establish independence.",
        "These values are not a validated entropy estimate.",
    ])

    summary_path = output_dir / "phase6_1_summary.txt"

    summary_path.write_text(
        "\n".join(summary),
        encoding="utf-8"
    )

    print("\n".join(summary))

    print(f"\nSample matrix: {output_dir / 'residual_samples.npy'}")
    print(f"Histogram: {output_dir / 'residual_value_histogram.csv'}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    main()
