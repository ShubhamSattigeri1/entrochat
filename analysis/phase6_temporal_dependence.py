
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_ROOT = ROOT / "reports" / "phase6_analysis"

LAGS = [1, 2, 5, 10]


def correlation_at_lag(series, lag):
    a = series[:-lag].astype(np.float64)
    b = series[lag:].astype(np.float64)

    if np.std(a) == 0 or np.std(b) == 0:
        return np.nan

    return float(np.corrcoef(a, b)[0, 1])


def main():
    runs = [
        p for p in SAMPLE_ROOT.iterdir()
        if p.is_dir() and (p / "residual_samples.npy").exists()
    ]

    if not runs:
        raise FileNotFoundError(
            "No residual_samples.npy found. Run Phase 6.1 first."
        )

    run_dir = max(runs, key=lambda p: p.stat().st_mtime)

    data = np.load(run_dir / "residual_samples.npy")

    if data.ndim != 2 or data.shape[0] < 11:
        raise ValueError("Unexpected sample matrix shape.")

    print(f"Loaded: {run_dir}")
    print(f"Matrix shape: {data.shape}")

    rows = []

    # Each column represents one fixed pixel location.
    for pixel_index in range(data.shape[1]):
        series = data[:, pixel_index]

        row = {
            "pixel_index": pixel_index,
            "temporal_std": float(np.std(series)),
        }

        for lag in LAGS:
            row[f"lag_{lag}_correlation"] = correlation_at_lag(
                series, lag
            )

        rows.append(row)

    df = pd.DataFrame(rows)

    output_path = run_dir / "temporal_dependence.csv"
    df.to_csv(output_path, index=False)

    summary = [
        "ENTROCHAT - PHASE 6.2 TEMPORAL DEPENDENCE",
        "=" * 52,
        f"Frames: {data.shape[0]}",
        f"Pixel locations: {data.shape[1]}",
        f"Total samples: {data.size}",
        "",
        "TEMPORAL CORRELATION ACROSS FIXED PIXELS",
    ]

    for lag in LAGS:
        column = f"lag_{lag}_correlation"
        values = df[column].dropna()

        summary.extend([
            "",
            f"LAG {lag}",
            f"Valid pixel locations: {len(values)}",
            f"Mean correlation: {values.mean():.6f}",
            f"Median correlation: {values.median():.6f}",
            f"Mean absolute correlation: {values.abs().mean():.6f}",
            f"90th percentile absolute correlation: "
            f"{values.abs().quantile(0.90):.6f}",
        ])

    summary.extend([
        "",
        "LIMITATIONS",
        "Correlation tests detect some forms of linear dependence.",
        "Low correlation does not prove statistical independence.",
        "These are processed webcam residuals, not validated",
        "independent entropy samples.",
    ])

    summary_path = run_dir / "phase6_2_summary.txt"
    summary_path.write_text("\n".join(summary), encoding="utf-8")

    print("\n".join(summary))
    print(f"\nDetailed CSV: {output_path}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    main()
