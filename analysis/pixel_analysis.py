from pathlib import Path
import sys

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CAPTURE_ROOT = PROJECT_ROOT / "reports" / "captured_frames"
OUTPUT_DIR = PROJECT_ROOT / "reports" / "pixel_analysis"


def correlation(a, b):
    a = np.asarray(a, dtype=np.float64).ravel()
    b = np.asarray(b, dtype=np.float64).ravel()

    if a.size != b.size or a.size < 2:
        return None

    if np.std(a) == 0 or np.std(b) == 0:
        return None

    return float(np.corrcoef(a, b)[0, 1])


def shannon_entropy(image):
    counts = np.bincount(image.ravel(), minlength=256)
    probabilities = counts[counts > 0] / image.size
    return float(-np.sum(probabilities * np.log2(probabilities)))


def load_frames(folder):
    paths = sorted(folder.glob("*.png"))

    frames = []
    for path in paths:
        with Image.open(path) as image:
            frames.append(np.asarray(image.convert("L"), dtype=np.uint8))

    return paths, frames


def main():
    if len(sys.argv) > 1:
        capture_folder = Path(sys.argv[1]).resolve()
    else:
        if not CAPTURE_ROOT.exists():
            raise FileNotFoundError(
                f"Capture folder not found: {CAPTURE_ROOT}"
            )

        folders = [
            p for p in CAPTURE_ROOT.iterdir()
            if p.is_dir() and list(p.glob("*.png"))
        ]

        if not folders:
            raise FileNotFoundError(
                "No captured PNG frames found in reports/captured_frames."
            )

        capture_folder = max(folders, key=lambda p: p.stat().st_mtime)

    if not capture_folder.exists():
        raise FileNotFoundError(
            f"Capture folder does not exist: {capture_folder}"
        )

    paths, frames = load_frames(capture_folder)

    if len(frames) < 2:
        raise ValueError(
            "At least two PNG frames are required for Phase 3."
        )

    reference_shape = frames[0].shape
    valid = [
        (path, frame)
        for path, frame in zip(paths, frames)
        if frame.shape == reference_shape
    ]

    skipped = len(frames) - len(valid)
    paths = [item[0] for item in valid]
    frames = [item[1] for item in valid]

    if len(frames) < 2:
        raise ValueError(
            "Fewer than two frames have matching dimensions."
        )

    print(f"\nCapture folder: {capture_folder}")
    print(f"Frames loaded: {len(paths)}")
    print(f"Frames skipped due to dimension mismatch: {skipped}")
    print(f"Frame dimensions: {reference_shape[1]} x {reference_shape[0]}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Per-frame pixel statistics
    frame_results = []

    for path, frame in zip(paths, frames):
        frame_results.append({
            "filename": path.name,
            "width": frame.shape[1],
            "height": frame.shape[0],
            "mean_intensity": float(np.mean(frame)),
            "std_intensity": float(np.std(frame)),
            "min_intensity": int(np.min(frame)),
            "max_intensity": int(np.max(frame)),
            "unique_intensity_values": int(np.unique(frame).size),
            "shannon_entropy_bits_per_pixel": shannon_entropy(frame),
            "horizontal_correlation": correlation(
                frame[:, :-1], frame[:, 1:]
            ),
            "vertical_correlation": correlation(
                frame[:-1, :], frame[1:, :]
            ),
        })

    frame_df = pd.DataFrame(frame_results)
    frame_csv = OUTPUT_DIR / "per_frame_pixel_statistics.csv"
    frame_df.to_csv(frame_csv, index=False)

    # 2. Compare consecutive saved frames
    pair_results = []

    for i in range(1, len(frames)):
        previous = frames[i - 1]
        current = frames[i]

        difference = np.abs(
            current.astype(np.int16) - previous.astype(np.int16)
        )

        pair_results.append({
            "previous_frame": paths[i - 1].name,
            "current_frame": paths[i].name,
            "same_position_temporal_correlation": correlation(
                previous, current
            ),
            "mean_absolute_difference": float(np.mean(difference)),
            "median_absolute_difference": float(np.median(difference)),
            "p95_absolute_difference": float(np.percentile(difference, 95)),
            "changed_pixel_fraction": float(np.mean(difference > 0)),
            "exact_duplicate": bool(np.array_equal(previous, current)),
        })

    pair_df = pd.DataFrame(pair_results)
    pair_csv = OUTPUT_DIR / "consecutive_frame_comparison.csv"
    pair_df.to_csv(pair_csv, index=False)

    # 3. Combined pixel intensity distribution
    all_pixels = np.concatenate([frame.ravel() for frame in frames])
    histogram = np.bincount(all_pixels, minlength=256)
    probabilities = histogram / histogram.sum()

    combined_entropy = shannon_entropy(
        all_pixels.reshape(-1, 1)
    )

    histogram_csv = OUTPUT_DIR / "pixel_intensity_histogram.csv"
    pd.DataFrame({
        "intensity": np.arange(256),
        "pixel_count": histogram,
        "probability": probabilities,
    }).to_csv(histogram_csv, index=False)

    # 4. Save histogram visualization
    plt.figure(figsize=(10, 5))
    plt.bar(np.arange(256), histogram, width=1.0)
    plt.title("Combined Pixel Intensity Distribution")
    plt.xlabel("Grayscale intensity (0–255)")
    plt.ylabel("Pixel count")
    plt.tight_layout()

    histogram_image = OUTPUT_DIR / "pixel_intensity_histogram.png"
    plt.savefig(histogram_image, dpi=150)
    plt.close()

    # 5. Save a concise summary
    summary = [
        "ENTROCHAT - PHASE 3 PIXEL ANALYSIS",
        "=" * 42,
        f"Capture folder: {capture_folder}",
        f"Frames analyzed: {len(frames)}",
        f"Frames skipped: {skipped}",
        f"Frame dimensions: {reference_shape[1]} x {reference_shape[0]}",
        f"Total pixel samples: {all_pixels.size:,}",
        "",
        "COMBINED INTENSITY STATISTICS",
        f"Mean intensity: {np.mean(all_pixels):.4f}",
        f"Standard deviation: {np.std(all_pixels):.4f}",
        f"Unique intensity values: {np.unique(all_pixels).size}",
        f"Shannon entropy: {combined_entropy:.4f} bits/pixel",
        "",
        "SPATIAL CORRELATION",
        f"Mean horizontal correlation: "
        f"{frame_df['horizontal_correlation'].mean():.6f}",
        f"Mean vertical correlation: "
        f"{frame_df['vertical_correlation'].mean():.6f}",
        "",
        "CONSECUTIVE SAVED FRAME COMPARISON",
        f"Mean temporal correlation: "
        f"{pair_df['same_position_temporal_correlation'].mean():.6f}",
        f"Mean absolute difference: "
        f"{pair_df['mean_absolute_difference'].mean():.4f}",
        f"Mean changed-pixel fraction: "
        f"{pair_df['changed_pixel_fraction'].mean():.6f}",
        f"Exact duplicate frame pairs: "
        f"{pair_df['exact_duplicate'].sum()}",
        "",
        "IMPORTANT LIMITATION",
        "These are descriptive image statistics, not a validated",
        "cryptographic entropy estimate or NIST SP 800-90B assessment.",
        "The frames are processed webcam images, not raw sensor samples.",
    ]

    summary_path = OUTPUT_DIR / "phase3_summary.txt"
    summary_path.write_text("\n".join(summary), encoding="utf-8")

    print("\n".join(summary))
    print("\nFiles generated:")
    print(f"- {frame_csv}")
    print(f"- {pair_csv}")
    print(f"- {histogram_csv}")
    print(f"- {histogram_image}")
    print(f"- {summary_path}")


if __name__ == "__main__":
    main()