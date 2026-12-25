
from pathlib import Path
import hashlib
import numpy as np
import pandas as pd
from PIL import Image, ImageStat

DATA_DIR = Path("data/phone_A")
REPORT_DIR = Path("reports")

SUPPORTED_FORMATS = {".jpg", ".jpeg", ".png", ".heic"}


def load_frame(path):
    """Load an image as grayscale."""
    with Image.open(path) as image:
        image = image.convert("L")
        return np.asarray(image, dtype=np.uint8)


def correlation(a, b):
    """Calculate Pearson correlation."""
    a = np.asarray(a).flatten()
    b = np.asarray(b).flatten()

    if a.size != b.size or a.size < 2:
        return None

    if np.std(a) == 0 or np.std(b) == 0:
        return None

    return float(np.corrcoef(a, b)[0, 1])


def file_hash(path):
    """Calculate SHA-256 for duplicate-file detection."""
    digest = hashlib.sha256()

    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def analyze():
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    files = sorted(
        p for p in DATA_DIR.iterdir()
        if p.suffix.lower() in SUPPORTED_FORMATS
    )

    if len(files) < 3:
        raise ValueError("Please provide at least 3 images.")

    rows = []
    previous_frame = None

    for index, path in enumerate(files):
        frame = load_frame(path)

        height, width = frame.shape
        pixels = frame.astype(np.float32)

        row = {
            "filename": path.name,
            "width": width,
            "height": height,
            "mean": float(np.mean(pixels)),
            "std": float(np.std(pixels)),
            "min": int(np.min(frame)),
            "max": int(np.max(frame)),
            "unique_values": int(np.unique(frame).size),
            "sha256": file_hash(path),
        }


    if previous_frame is not None:
        if frame.shape == previous_frame.shape:
        
            row["dimensions_match_previous"] = True
    
            row["temporal_correlation"] = correlation(
                previous_frame, frame
            )
    
            difference = (
                frame.astype(np.int16)
                - previous_frame.astype(np.int16)
            )
    
            row["difference_mean"] = float(np.mean(difference))
            row["difference_std"] = float(np.std(difference))
    
            row["identical_pixels"] = bool(
                np.array_equal(previous_frame, frame)
            )

    else:
        row["dimensions_match_previous"] = False
        row["temporal_correlation"] = None
        row["difference_mean"] = None
        row["difference_std"] = None
        row["identical_pixels"] = None

        print(
            f"Skipping frame comparison: "
            f"dimension mismatch in {path.name}"
        )


        rows.append(row)
        previous_frame = frame

        print(f"Analyzed: {path.name}")

    report = pd.DataFrame(rows)

    report.to_csv(
        REPORT_DIR / "advanced_camera_analysis.csv",
        index=False
    )

    hashes = report["sha256"]
    duplicate_count = int(hashes.duplicated().sum())

    print("\n===== ENTROCHAT CAMERA ANALYSIS =====")
    print(f"Images analyzed: {len(files)}")
    print(f"Image dimensions: {width} x {height}")
    print(f"Duplicate files: {duplicate_count}")
    print(f"Average pixel mean: {report['mean'].mean():.3f}")
    print(f"Average pixel std: {report['std'].mean():.3f}")
    print(f"Average unique values: {report['unique_values'].mean():.2f}")

    print("\nReport saved to:")
    print(REPORT_DIR / "advanced_camera_analysis.csv")

    print("\nNOTE: These are image statistics,")
    print("not validated cryptographic entropy estimates.")


if __name__ == "__main__":
    analyze()
