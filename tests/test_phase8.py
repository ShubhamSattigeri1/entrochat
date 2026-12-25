import csv
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import pytest

from entrochat.capture.base import CameraCapture
from entrochat.capture.frame import CapturedFrame
from entrochat.config.settings import Settings
from entrochat.exceptions.errors import FrameReadError
from entrochat.phase8.analysis import analyze_dataset, run_comparative_analysis
from entrochat.phase8.capture import collect_real_session
from entrochat.phase8.layout import DatasetLayout, SIMULATION_CATEGORIES
from entrochat.phase8.manifest import MANIFEST_FIELDS, read_manifest, write_manifest
from entrochat.phase8.simulation import simulate_dataset, transform_image


class FakeCamera(CameraCapture):
    def __init__(self, frames: list[np.ndarray], fail_after: bool = True) -> None:
        self.frames = frames
        self.fail_after = fail_after
        self.started = False
        self.stopped = False
        self.index = 0

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def read_frame(self) -> CapturedFrame:
        if self.index >= len(self.frames):
            if self.fail_after:
                raise FrameReadError("simulated read failure")
            return CapturedFrame.now(self.frames[-1], self.index + 1, "fake")
        image = self.frames[self.index]
        self.index += 1
        return CapturedFrame(
            image,
            datetime.now(timezone.utc),
            self.index,
            "fake",
        )


def _write_source_dataset(directory: Path, images: list[np.ndarray]) -> None:
    directory.mkdir(parents=True)
    rows = []
    for index, image in enumerate(images, start=1):
        filename = f"frame_{index:06d}.png"
        assert cv2.imwrite(str(directory / filename), image)
        rows.append({
            "dataset_id": "synthetic-real",
            "session_id": "session-a",
            "source_type": "real",
            "original_source_frame": f"camera-frame-{index}",
            "frame_number": index,
            "capture_timestamp": "",
            "resolution_width": image.shape[1],
            "resolution_height": image.shape[0],
            "transformation_name": "",
            "transformation_parameters": "",
            "random_seed": "",
            "filename": filename,
        })
    write_manifest(directory / "manifest.csv", rows)


def test_layout_creates_real_simulated_and_analysis_roots(tmp_path: Path) -> None:
    layout = DatasetLayout(tmp_path / "phase8").ensure()
    assert layout.real_baseline.is_dir()
    assert layout.repeated_sessions.is_dir()
    assert all((layout.simulated / category).is_dir() for category in SIMULATION_CATEGORIES)
    assert layout.metadata.is_dir()
    assert layout.analysis.is_dir()
    assert layout.plots.is_dir()
    assert layout.summaries.is_dir()


def test_manifest_contains_required_metadata_and_reads_legacy_metadata(tmp_path: Path) -> None:
    data = tmp_path / "dataset"
    data.mkdir()
    image = np.zeros((3, 4), dtype=np.uint8)
    assert cv2.imwrite(str(data / "frame.png"), image)
    with (data / "metadata.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["frame_number", "timestamp", "saved_filename"],
        )
        writer.writeheader()
        writer.writerow({
            "frame_number": 1,
            "timestamp": "2026-01-01T00:00:00Z",
            "saved_filename": "frame.png",
        })
    row = read_manifest(data)[0]
    assert row["source_type"] == "real"
    assert row["filename"] == "frame.png"
    assert row["capture_timestamp"] == "2026-01-01T00:00:00Z"
    assert set(MANIFEST_FIELDS).issuperset({
        "dataset_id", "session_id", "source_type", "original_source_frame",
        "frame_number", "capture_timestamp", "transformation_name",
        "transformation_parameters", "random_seed",
        "processing_pipeline_version",
    })


def test_real_capture_saves_duplicate_frames_and_releases_after_read_failure(
    tmp_path: Path,
) -> None:
    image = np.full((4, 5, 3), 90, dtype=np.uint8)
    camera = FakeCamera([image, image])
    output = tmp_path / "real-session"
    result = collect_real_session(
        camera,
        output,
        Settings(resolution=(5, 4)),
        warmup_seconds=0,
        recording_seconds=5,
        dataset_id="capture-test",
        session_id="session-test",
    )
    assert camera.started and camera.stopped
    assert result.status == "failed"
    assert result.frames_saved == 2
    rows = read_manifest(output)
    assert len(rows) == 2
    assert all(row["source_type"] == "real" for row in rows)
    assert rows[0]["original_source_frame"] == "camera-frame-1"
    saved = cv2.imread(str(output / rows[0]["filename"]), cv2.IMREAD_UNCHANGED)
    np.testing.assert_array_equal(saved, image)


def test_real_capture_releases_camera_when_start_fails(tmp_path: Path) -> None:
    class StartFailureCamera(FakeCamera):
        def start(self) -> None:
            raise RuntimeError("access denied")

    camera = StartFailureCamera([])
    result = collect_real_session(
        camera,
        tmp_path / "failed-session",
        Settings(resolution=(5, 4)),
        warmup_seconds=0,
        recording_seconds=1,
    )
    assert result.status == "failed"
    assert camera.stopped
    assert result.frames_saved == 0


@pytest.mark.parametrize(
    ("name", "parameters"),
    [
        ("brightness", {"offset": 12}),
        ("gamma", {"gamma": 0.8}),
        ("contrast", {"alpha": 1.2, "beta": -2}),
        ("translation", {"dx": 2, "dy": -1}),
        ("rotation", {"angle_degrees": 3}),
        ("perspective", {"max_offset": 1}),
        ("crop", {"crop_fraction": 0.75}),
        ("texture", {"noise_std": 2}),
    ],
)
def test_simulation_transform_is_deterministic_and_records_parameters(
    name: str,
    parameters: dict,
) -> None:
    image = np.arange(10 * 12, dtype=np.uint8).reshape(10, 12)
    first, first_parameters = transform_image(image, name, parameters, seed=77)
    second, second_parameters = transform_image(image, name, parameters, seed=77)
    np.testing.assert_array_equal(first, second)
    assert first_parameters == second_parameters
    assert first.shape == image.shape
    assert first_parameters


def test_simulation_separates_outputs_preserves_original_and_records_seed(
    tmp_path: Path,
) -> None:
    source = tmp_path / "real-source"
    original = np.arange(64, dtype=np.uint8).reshape(8, 8)
    _write_source_dataset(source, [original])
    before = cv2.imread(str(source / "frame_000001.png"), cv2.IMREAD_UNCHANGED)
    layout = DatasetLayout(tmp_path / "phase8")
    outputs = simulate_dataset(
        source,
        layout,
        [{"name": "perspective", "parameters": {"max_offset": 1}}],
        seed=123,
    )
    after = cv2.imread(str(source / "frame_000001.png"), cv2.IMREAD_UNCHANGED)
    np.testing.assert_array_equal(before, after)
    rows = read_manifest(outputs[0])
    assert rows[0]["source_type"] == "simulated"
    assert rows[0]["original_source_frame"] == "camera-frame-1"
    assert rows[0]["random_seed"] == "123"
    assert "destination_corners" in rows[0]["transformation_parameters"]
    assert outputs[0].is_relative_to(layout.simulated)


def test_multiple_crop_variants_create_distinct_region_datasets(tmp_path: Path) -> None:
    source = tmp_path / "real-source"
    image = np.arange(100, dtype=np.uint8).reshape(10, 10)
    _write_source_dataset(source, [image])
    outputs = simulate_dataset(
        source,
        DatasetLayout(tmp_path / "phase8"),
        [
            {"name": "crop", "parameters": {"crop_fraction": 0.5, "x": 0, "y": 0}},
            {
                "name": "crop",
                "variant": "bottom-right",
                "parameters": {"crop_fraction": 0.5, "x": 5, "y": 5},
            },
        ],
        seed=7,
    )
    assert outputs[0] != outputs[1]
    assert read_manifest(outputs[0])[0]["transformation_parameters"] != (
        read_manifest(outputs[1])[0]["transformation_parameters"]
    )


def test_simulation_rejects_malformed_image(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="uint8"):
        transform_image(np.zeros((2, 2), dtype=np.float32), "brightness", {"offset": 1}, 1)
    with pytest.raises(ValueError, match="Unsupported image shape"):
        transform_image(np.zeros((2, 2, 2), dtype=np.uint8), "brightness", {"offset": 1}, 1)


def test_empty_dataset_is_rejected(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ValueError, match="empty"):
        analyze_dataset(empty, tmp_path / "analysis")
    with pytest.raises(ValueError, match="No images"):
        simulate_dataset(
            empty,
            DatasetLayout(tmp_path / "phase8"),
            [{"name": "brightness", "parameters": {"offset": 2}}],
            seed=1,
        )


def test_large_frame_correlations_use_configured_deterministic_sample(
    tmp_path: Path,
) -> None:
    source = tmp_path / "large-source"
    image = np.arange(256 * 256, dtype=np.uint32).reshape(256, 256)
    image = (image % 256).astype(np.uint8)
    _write_source_dataset(source, [image, np.roll(image, 1, axis=0)])
    result = analyze_dataset(source, tmp_path / "analysis")
    assert result["per_frame"][0]["correlation_sample_count"] == 16384
    assert result["per_frame"][1]["temporal_correlation"] is not None


def test_analysis_calculates_metrics_and_writes_comparative_report(
    tmp_path: Path,
) -> None:
    source = tmp_path / "real-source"
    base = np.arange(64, dtype=np.uint8).reshape(8, 8)
    _write_source_dataset(source, [base, np.roll(base, 1, axis=1)])
    layout = DatasetLayout(tmp_path / "phase8")
    simulated = simulate_dataset(
        source,
        layout,
        [{"name": "brightness", "parameters": {"offset": 8}}],
        seed=5,
    )[0]
    result = analyze_dataset(source, layout.analysis)
    assert result["frame_count"] == 2
    assert result["per_frame"][0]["unique_pixel_values"] == 64
    assert result["per_frame"][0]["shannon_intensity_entropy_bits"] == pytest.approx(6)
    assert result["per_frame"][1]["temporal_correlation"] is not None
    summaries, outputs = run_comparative_analysis([source, simulated], layout)
    assert [row["source_type"] for row in summaries] == ["real", "simulated"]
    assert any(path.name == "phase8_research_report.md" for path in outputs)
    report = (layout.summaries / "phase8_research_report.md").read_text(encoding="utf-8")
    assert "not new independent camera captures" in report
    assert "UNKNOWN" in report
    assert (layout.plots / "intensity_distributions.png").is_file()
    assert (layout.plots / "real_temporal_correlations.png").is_file()


def test_constant_frames_report_undefined_correlations_without_plot_failure(
    tmp_path: Path,
) -> None:
    source = tmp_path / "constant-real"
    _write_source_dataset(source, [np.zeros((8, 8), dtype=np.uint8)])
    result = analyze_dataset(source, tmp_path / "analysis")
    assert result["per_frame"][0]["spatial_horizontal_correlation"] is None
    summaries, outputs = run_comparative_analysis(
        [source],
        DatasetLayout(tmp_path / "phase8"),
    )
    assert summaries[0]["mean_intensity"] == 0
    assert outputs
