import csv
import re
from pathlib import Path

import cv2
import numpy as np

from ..processing.residual_extractor import ResidualExtractor
from .layout import DatasetLayout
from .manifest import read_manifest


_METRIC_FIELDS = (
    "mean_intensity",
    "std_intensity",
    "unique_pixel_values",
    "shannon_intensity_entropy_bits",
    "residual_std",
    "temporal_correlation",
    "spatial_horizontal_correlation",
    "spatial_vertical_correlation",
    "frame_mean_absolute_difference",
    "changed_pixel_fraction",
)
CORRELATION_MAX_SAMPLES = 16384


def _correlation(left: np.ndarray, right: np.ndarray) -> float | None:
    if left.size != right.size or left.size < 2:
        return None
    left_values = left.ravel()
    right_values = right.ravel()
    if left_values.size > CORRELATION_MAX_SAMPLES:
        stride = int(np.ceil(left_values.size / CORRELATION_MAX_SAMPLES))
        left_values = left_values[::stride][:CORRELATION_MAX_SAMPLES]
        right_values = right_values[::stride][:CORRELATION_MAX_SAMPLES]
    left_values = left_values.astype(np.float64)
    right_values = right_values.astype(np.float64)
    if np.std(left_values) == 0 or np.std(right_values) == 0:
        return None
    return float(np.corrcoef(left_values, right_values)[0, 1])


def _grayscale(image: np.ndarray, image_path: Path) -> np.ndarray:
    if image.dtype != np.uint8 or image.size == 0:
        raise ValueError(f"Image must be nonempty uint8 data: {image_path}")
    if image.ndim == 2:
        return image
    if image.ndim == 3 and image.shape[2] == 3:
        return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    raise ValueError(f"Expected grayscale or three-channel BGR image: {image_path}")


def _mean(values: list[float | int | None]) -> float | None:
    valid = [float(value) for value in values if value is not None]
    return float(np.mean(valid)) if valid else None


def analyze_dataset(dataset_dir: Path, output_dir: Path) -> dict:
    manifest_rows = read_manifest(dataset_dir)
    if not manifest_rows:
        raise ValueError(f"Dataset is empty: {dataset_dir}")
    dataset_ids = {row["dataset_id"] for row in manifest_rows}
    if len(dataset_ids) != 1:
        raise ValueError(f"Dataset manifest contains multiple dataset IDs: {dataset_dir}")
    source_types = {row["source_type"] for row in manifest_rows}
    if not source_types.issubset({"real", "simulated"}) or len(source_types) != 1:
        raise ValueError(f"Dataset must contain only real or only simulated rows: {dataset_dir}")
    source_type = next(iter(source_types))
    dataset_id = manifest_rows[0]["dataset_id"]
    manifest_rows.sort(key=lambda row: int(row["frame_number"]))
    residual_extractor = ResidualExtractor()
    previous: np.ndarray | None = None
    per_frame: list[dict] = []
    intensity_hist = np.zeros(256, dtype=np.int64)
    residual_hist = np.zeros(511, dtype=np.int64)

    for row in manifest_rows:
        image_path = dataset_dir / (row.get("filename") or row["saved_filename"])
        image = cv2.imread(str(image_path), cv2.IMREAD_UNCHANGED)
        if image is None:
            raise ValueError(f"Could not read dataset image: {image_path}")
        gray = _grayscale(image, image_path)
        counts = np.bincount(gray.ravel(), minlength=256)
        intensity_hist += counts
        probabilities = counts[counts > 0] / gray.size
        intensity_entropy = float(-np.sum(probabilities * np.log2(probabilities)))
        residual = residual_extractor.extract(gray)
        residual_counts = np.bincount(residual.astype(np.int32).ravel() + 255, minlength=511)
        residual_hist += residual_counts
        horizontal = _correlation(gray[:, :-1], gray[:, 1:]) if gray.shape[1] > 1 else None
        vertical = _correlation(gray[:-1, :], gray[1:, :]) if gray.shape[0] > 1 else None
        temporal = None
        frame_mad = None
        changed_fraction = None
        if previous is not None and previous.shape == gray.shape:
            temporal = _correlation(previous, gray)
            delta = np.abs(gray.astype(np.int16) - previous.astype(np.int16))
            frame_mad = float(np.mean(delta))
            changed_fraction = float(np.mean(delta != 0))

        per_frame.append({
            "dataset_id": dataset_id,
            "session_id": row["session_id"],
            "source_type": source_type,
            "original_source_frame": row["original_source_frame"],
            "frame_number": row["frame_number"],
            "capture_timestamp": row["capture_timestamp"],
            "transformation_name": row["transformation_name"],
            "transformation_parameters": row["transformation_parameters"],
            "random_seed": row["random_seed"],
            "mean_intensity": float(np.mean(gray)),
            "std_intensity": float(np.std(gray)),
            "unique_pixel_values": int(np.unique(gray).size),
            "shannon_intensity_entropy_bits": intensity_entropy,
            "residual_std": float(np.std(residual)),
            "temporal_correlation": temporal,
            "spatial_horizontal_correlation": horizontal,
            "spatial_vertical_correlation": vertical,
            "frame_mean_absolute_difference": frame_mad,
            "changed_pixel_fraction": changed_fraction,
            "correlation_sample_count": min(gray.size, CORRELATION_MAX_SAMPLES),
        })
        previous = gray.copy()

    dataset_output = output_dir / re.sub(r"[^A-Za-z0-9_.-]+", "-", dataset_id)
    dataset_output.mkdir(parents=True, exist_ok=True)
    with (dataset_output / "per_frame.csv").open("w", newline="", encoding="utf-8") as file:
        fields = list(per_frame[0].keys())
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(per_frame)
    with (dataset_output / "intensity_histogram.csv").open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file)
        writer.writerow(("intensity", "pixel_count"))
        writer.writerows((value, int(count)) for value, count in enumerate(intensity_hist))
    with (dataset_output / "residual_histogram.csv").open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.writer(file)
        writer.writerow(("residual", "pixel_count"))
        writer.writerows((value - 255, int(count)) for value, count in enumerate(residual_hist))

    return {
        "dataset_id": dataset_id,
        "session_id": manifest_rows[0]["session_id"],
        "source_type": source_type,
        "frame_count": len(per_frame),
        "per_frame": per_frame,
        "intensity_hist": intensity_hist,
        "residual_hist": residual_hist,
        "output_dir": dataset_output,
        "means": {
            field: _mean([row[field] for row in per_frame])
            for field in _METRIC_FIELDS
        },
    }


def run_comparative_analysis(
    dataset_dirs: list[Path],
    layout: DatasetLayout,
) -> tuple[list[dict], list[Path]]:
    if not dataset_dirs:
        raise ValueError("At least one dataset directory is required")
    layout.ensure()
    results = [
        analyze_dataset(path, layout.analysis)
        for path in dataset_dirs
    ]
    summaries = []
    for result in results:
        summary = {
            "dataset_id": result["dataset_id"],
            "session_id": result["session_id"],
            "source_type": result["source_type"],
            "frame_count": result["frame_count"],
        }
        summary.update(result["means"])
        summaries.append(summary)
    summary_path = layout.summaries / "dataset_comparison.csv"
    with summary_path.open("w", newline="", encoding="utf-8") as file:
        fields = list(summaries[0].keys())
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(summaries)

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    generated_plots: list[Path] = []
    for metric_key, histogram_key, filename, title, xlabel in (
        ("intensity", "intensity_hist", "intensity_distributions.png",
         "Observed image intensity distributions", "Intensity (0-255)"),
        ("residual", "residual_hist", "residual_distributions.png",
         "Observed residual distributions", "Signed residual"),
    ):
        figure, axis = plt.subplots(figsize=(10, 5))
        for result in results:
            hist = result[histogram_key].astype(np.float64)
            total = hist.sum()
            if total:
                axis.plot(
                    np.arange(hist.size) if metric_key == "intensity"
                    else np.arange(hist.size) - 255,
                    hist / total,
                    linewidth=1,
                    label=f"{result['source_type']}: {result['dataset_id']}",
                )
        axis.set_title(title)
        axis.set_xlabel(xlabel)
        axis.set_ylabel("Relative frequency")
        if len(results) <= 12:
            axis.legend(fontsize="small")
        figure.tight_layout()
        target = layout.plots / filename
        figure.savefig(target, dpi=140)
        plt.close(figure)
        generated_plots.append(target)

    real_results = [result for result in results if result["source_type"] == "real"]
    figure, axis = plt.subplots(figsize=(10, 5))
    has_temporal_series = False
    for result in real_results:
        pairs = [
            row["temporal_correlation"]
            for row in result["per_frame"]
            if row["temporal_correlation"] is not None
        ]
        if pairs:
            axis.plot(range(1, len(pairs) + 1), pairs, label=result["dataset_id"])
            has_temporal_series = True
    axis.set_title("Frame-to-frame correlation (real sequences only)")
    axis.set_xlabel("Sequential frame pair")
    axis.set_ylabel("Pearson correlation")
    if has_temporal_series:
        axis.legend(fontsize="small")
    figure.tight_layout()
    target = layout.plots / "real_temporal_correlations.png"
    figure.savefig(target, dpi=140)
    plt.close(figure)
    generated_plots.append(target)

    figure, axis = plt.subplots(figsize=(10, 5))
    labels = [result["dataset_id"] for result in results]
    horizontal = [
        _mean([row["spatial_horizontal_correlation"] for row in result["per_frame"]])
        for result in results
    ]
    vertical = [
        _mean([row["spatial_vertical_correlation"] for row in result["per_frame"]])
        for result in results
    ]
    positions = np.arange(len(results))
    axis.scatter(
        positions,
        [value if value is not None else np.nan for value in horizontal],
        label="horizontal",
    )
    axis.scatter(
        positions,
        [value if value is not None else np.nan for value in vertical],
        label="vertical",
    )
    axis.set_xticks(positions)
    axis.set_xticklabels(labels, rotation=45, ha="right")
    axis.set_title("Mean spatial correlation by dataset")
    axis.set_ylabel("Pearson correlation")
    axis.legend()
    figure.tight_layout()
    target = layout.plots / "spatial_correlations.png"
    figure.savefig(target, dpi=140)
    plt.close(figure)
    generated_plots.append(target)

    figure, axes = plt.subplots(2, 1, figsize=(11, 8), sharex=True)
    axes[0].bar(labels, [result["means"]["mean_intensity"] for result in results])
    axes[0].set_ylabel("Mean intensity")
    axes[1].bar(labels, [result["means"]["residual_std"] for result in results])
    axes[1].set_ylabel("Residual standard deviation")
    axes[1].set_xticks(np.arange(len(labels)))
    axes[1].set_xticklabels(labels, rotation=45, ha="right")
    figure.suptitle("Per-dataset descriptive comparison")
    figure.tight_layout()
    target = layout.plots / "session_comparison.png"
    figure.savefig(target, dpi=140)
    plt.close(figure)
    generated_plots.append(target)

    report_path = layout.summaries / "phase8_research_report.md"
    _write_report(report_path, summaries, generated_plots)
    return summaries, generated_plots + [summary_path, report_path]


def _write_report(path: Path, summaries: list[dict], plots: list[Path]) -> None:
    real = [item for item in summaries if item["source_type"] == "real"]
    simulated = [item for item in summaries if item["source_type"] == "simulated"]
    lines = [
        "# Phase 8 Controlled Dataset Analysis",
        "",
        "## Observed measurements",
        "",
        f"- Real datasets analyzed: {len(real)}; frames: {sum(item['frame_count'] for item in real)}.",
        f"- Simulated datasets analyzed: {len(simulated)}; transformed frames: "
        f"{sum(item['frame_count'] for item in simulated)}.",
        "- CSV outputs contain per-frame intensity, residual, spatial, and available temporal metrics.",
        "",
        "## Simulated effects",
        "",
        "- Simulated variants are transformations of identified source frames. They are dependent observations, not new independent camera captures.",
        "- Transformation effects are descriptive comparisons only.",
        "",
        "## Interpretations",
        "",
        "- Intensity and residual distributions, spatial correlations, and frame-to-frame metrics describe these image files only.",
        f"- Correlation values use at most {CORRELATION_MAX_SAMPLES} deterministic evenly spaced pixel pairs per frame to bound computation; they are descriptive approximations.",
        "- Low measured correlation does not prove independence. Shannon intensity entropy is not a min-entropy estimate.",
        "- Entropy status remains UNKNOWN; no camera entropy is validated or credited.",
        "",
        "## Limitations",
        "",
        "- Processed webcam images are not raw sensor measurements. The legacy Phase 4 baseline was saved as grayscale images.",
        "- Simulated transformations cannot establish real-world camera entropy or create independent entropy.",
        "- No cryptographic entropy credit or NIST SP 800-90B compliance is claimed. OS-backed Python `secrets` remains the trusted random source.",
        "- Camera movement every five seconds is a future design assumption, not evidence of entropy.",
        "",
        "## Generated plots",
        "",
    ]
    lines.extend(f"- `{plot.name}`" for plot in plots)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
