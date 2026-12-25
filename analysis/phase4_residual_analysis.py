
from pathlib import Path
import csv

import cv2
import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CAPTURE_ROOT = PROJECT_ROOT / "reports" / "phase4_static"
OUTPUT_ROOT = PROJECT_ROOT / "reports" / "phase4_analysis"


def safe_correlation(a, b):
    a = np.asarray(a, dtype=np.float64).ravel()
    b = np.asarray(b, dtype=np.float64).ravel()

    if np.std(a) == 0 or np.std(b) == 0:
        return None

    return float(np.corrcoef(a, b)[0, 1])


def main():
    if not CAPTURE_ROOT.exists():
        raise FileNotFoundError(f"Missing folder: {CAPTURE_ROOT}")

    runs = [
        folder for folder in CAPTURE_ROOT.iterdir()
        if folder.is_dir() and (folder / "metadata.csv").exists()
    ]

    if not runs:
        raise FileNotFoundError("No Phase 4 capture runs found.")

    capture_dir = max(runs, key=lambda p: p.stat().st_mtime)
    output_dir = OUTPUT_ROOT / capture_dir.name
    output_dir.mkdir(parents=True, exist_ok=True)

    metadata = pd.read_csv(capture_dir / "metadata.csv")

    results = []
    residual_histogram = np.zeros(511, dtype=np.int64)

    previous_raw = None
    previous_residual = None

    print(f"Analyzing: {capture_dir}")
    print(f"Frames listed in metadata: {len(metadata)}")

    for row in metadata.itertuples(index=False):
        image_path = capture_dir / row.saved_filename

        if not image_path.exists():
            print(f"Missing frame: {image_path.name}")
            continue

        raw = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)

        if raw is None:
            print(f"Could not read: {image_path.name}")
            continue

        # Remove local image structure using Gaussian smoothing.
        blurred = cv2.GaussianBlur(raw, (5, 5), 0)

        # Signed high-pass residual.
        residual = (
            raw.astype(np.int16) -
            blurred.astype(np.int16)
        )

        # Residual histogram: values range from -255 to +255.
        counts = np.bincount(
            (residual.ravel() + 255),
            minlength=511
        )
        residual_histogram += counts

        result = {
            "frame_number": row.frame_number,
            "filename": row.saved_filename,
            "raw_mean": float(np.mean(raw)),
            "raw_std": float(np.std(raw)),
            "residual_mean": float(np.mean(residual)),
            "residual_std": float(np.std(residual)),
            "residual_mean_absolute": float(
                np.mean(np.abs(residual))
            ),
        }

        if previous_raw is not None:
            raw_diff = (
                raw.astype(np.int16) -
                previous_raw.astype(np.int16)
            )

            residual_diff = residual - previous_residual

            result.update({
                "raw_temporal_correlation": safe_correlation(
                    raw, previous_raw
                ),
                "residual_temporal_correlation": safe_correlation(
                    residual, previous_residual
                ),
                "raw_mean_absolute_difference": float(
                    np.mean(np.abs(raw_diff))
                ),
                "residual_mean_absolute_difference": float(
                    np.mean(np.abs(residual_diff))
                ),
            })
        else:
            result.update({
                "raw_temporal_correlation": None,
                "residual_temporal_correlation": None,
                "raw_mean_absolute_difference": None,
                "residual_mean_absolute_difference": None,
            })

        results.append(result)

        previous_raw = raw.copy()
        previous_residual = residual.copy()

    if len(results) < 2:
        raise ValueError("At least two readable frames are required.")

    df = pd.DataFrame(results)

    report_path = output_dir / "residual_frame_analysis.csv"
    df.to_csv(report_path, index=False)

    histogram_path = output_dir / "residual_histogram.csv"
    pd.DataFrame({
        "residual_value": np.arange(-255, 256),
        "pixel_count": residual_histogram,
    }).to_csv(histogram_path, index=False)

    summary = [
        "ENTROCHAT - PHASE 4 RESIDUAL ANALYSIS",
        "=" * 45,
        f"Capture directory: {capture_dir}",
        f"Frames analyzed: {len(results)}",
        "",
        "RAW IMAGE",
        f"Mean intensity: {df['raw_mean'].mean():.4f}",
        f"Mean frame standard deviation: {df['raw_std'].mean():.4f}",
        f"Mean raw temporal correlation: "
        f"{df['raw_temporal_correlation'].mean():.6f}",
        f"Mean raw frame difference: "
        f"{df['raw_mean_absolute_difference'].mean():.6f}",
        "",
        "HIGH-PASS RESIDUAL",
        f"Mean residual standard deviation: "
        f"{df['residual_std'].mean():.6f}",
        f"Mean absolute residual: "
        f"{df['residual_mean_absolute'].mean():.6f}",
        f"Mean residual temporal correlation: "
        f"{df['residual_temporal_correlation'].mean():.6f}",
        f"Mean residual frame difference: "
        f"{df['residual_mean_absolute_difference'].mean():.6f}",
        "",
        "IMPORTANT",
        "Residuals are produced by subtracting a Gaussian-blurred",
        "image from each processed webcam frame.",
        "They are not isolated sensor noise and are not a validated",
        "cryptographic entropy estimate.",
    ]

    summary_path = output_dir / "phase4_summary.txt"
    summary_path.write_text("\n".join(summary), encoding="utf-8")

    print("\n".join(summary))
    print("\nGenerated files:")
    print(report_path)
    print(histogram_path)
    print(summary_path)


if __name__ == "__main__":
    main()
