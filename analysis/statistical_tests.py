
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image
from scipy.stats import chisquare, entropy
import matplotlib.pyplot as plt

DATA_DIR = Path("data/phone_A")
REPORT_DIR = Path("reports")


def load_pixels(path):
    with Image.open(path) as image:
        image = image.convert("L")
        return np.asarray(image, dtype=np.uint8).flatten()


def analyze_image(path):
    pixels = load_pixels(path)

    # Pixel-value frequency distribution
    counts = np.bincount(pixels, minlength=256)
    probabilities = counts / counts.sum()

    # Shannon entropy in bits per pixel
    shannon_entropy = entropy(probabilities, base=2)

    # Autocorrelation of consecutive flattened pixels
    if np.std(pixels[:-1]) > 0 and np.std(pixels[1:]) > 0:
        autocorrelation = np.corrcoef(
            pixels[:-1], pixels[1:]
        )[0, 1]
    else:
        autocorrelation = np.nan

    # Exploratory uniformity test.
    # Expected counts must be sufficiently large for
    # the usual chi-square approximation to be reliable.
    expected = np.full(256, pixels.size / 256)

    if np.all(expected >= 5):
        chi_stat, p_value = chisquare(counts, expected)
    else:
        chi_stat, p_value = np.nan, np.nan

    return {
        "filename": path.name,
        "pixel_count": pixels.size,
        "shannon_entropy_bits": shannon_entropy,
        "autocorrelation": autocorrelation,
        "chi_square_statistic": chi_stat,
        "chi_square_p_value": p_value,
    }, counts


def main():
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    files = sorted(
        p for p in DATA_DIR.iterdir()
        if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
    )

    if not files:
        raise ValueError("No supported images found.")

    results = []

    for path in files:
        result, counts = analyze_image(path)
        results.append(result)

        plt.figure(figsize=(9, 4))
        plt.bar(range(256), counts)
        plt.title(f"Pixel distribution: {path.name}")
        plt.xlabel("Pixel intensity")
        plt.ylabel("Frequency")
        plt.tight_layout()

        output = REPORT_DIR / f"{path.stem}_histogram.png"
        plt.savefig(output)
        plt.close()

        print(
            f"{path.name}: "
            f"Shannon entropy = "
            f"{result['shannon_entropy_bits']:.4f} bits/pixel"
        )

    report = pd.DataFrame(results)
    report.to_csv(
        REPORT_DIR / "statistical_analysis.csv",
        index=False
    )

    print("\nStatistical analysis completed.")
    print(f"Images analyzed: {len(results)}")
    print(f"Report: {REPORT_DIR / 'statistical_analysis.csv'}")
    print(f"Histograms: {REPORT_DIR}")


if __name__ == "__main__":
    main()
