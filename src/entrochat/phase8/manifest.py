import csv
import json
from pathlib import Path
from typing import Iterable

from . import PHASE8_PIPELINE_VERSION


MANIFEST_FIELDS = (
    "dataset_id",
    "session_id",
    "source_type",
    "original_source_frame",
    "frame_number",
    "capture_timestamp",
    "resolution_width",
    "resolution_height",
    "transformation_name",
    "transformation_parameters",
    "random_seed",
    "processing_pipeline_version",
    "filename",
)


def write_manifest(path: Path, rows: Iterable[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        for row in rows:
            normalized = {field: row.get(field, "") for field in MANIFEST_FIELDS}
            params = normalized["transformation_parameters"]
            if isinstance(params, (dict, list)):
                normalized["transformation_parameters"] = json.dumps(
                    params,
                    sort_keys=True,
                    separators=(",", ":"),
                )
            if not normalized["processing_pipeline_version"]:
                normalized["processing_pipeline_version"] = PHASE8_PIPELINE_VERSION
            writer.writerow(normalized)


def read_manifest(dataset_dir: Path) -> list[dict]:
    candidates = (dataset_dir / "manifest.csv", dataset_dir / "metadata.csv")
    manifest_path = next((path for path in candidates if path.is_file()), None)
    if manifest_path is None:
        image_paths = sorted(
            path
            for path in dataset_dir.iterdir()
            if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg"}
        )
        return [
            {
                "dataset_id": dataset_dir.name,
                "session_id": dataset_dir.name,
                "source_type": "real",
                "original_source_frame": path.name,
                "frame_number": index,
                "capture_timestamp": "",
                "resolution_width": "",
                "resolution_height": "",
                "transformation_name": "",
                "transformation_parameters": "",
                "random_seed": "",
                "processing_pipeline_version": "legacy-import",
                "filename": path.name,
                "saved_filename": path.name,
            }
            for index, path in enumerate(image_paths, start=1)
        ]

    with manifest_path.open("r", newline="", encoding="utf-8-sig") as file:
        raw_rows = list(csv.DictReader(file))
    rows = []
    for index, raw in enumerate(raw_rows, start=1):
        filename = raw.get("filename") or raw.get("saved_filename")
        if not filename:
            raise ValueError(
                f"Manifest {manifest_path} row {index} has no filename/saved_filename"
            )
        rows.append({
            "dataset_id": raw.get("dataset_id") or dataset_dir.name,
            "session_id": raw.get("session_id") or dataset_dir.name,
            "source_type": raw.get("source_type") or "real",
            "original_source_frame": (
                raw.get("original_source_frame")
                or raw.get("source_frame")
                or filename
            ),
            "frame_number": raw.get("frame_number") or index,
            "capture_timestamp": (
                raw.get("capture_timestamp") or raw.get("timestamp") or ""
            ),
            "resolution_width": raw.get("resolution_width") or raw.get("width") or "",
            "resolution_height": raw.get("resolution_height") or raw.get("height") or "",
            "transformation_name": raw.get("transformation_name") or "",
            "transformation_parameters": raw.get("transformation_parameters") or "",
            "random_seed": raw.get("random_seed") or "",
            "processing_pipeline_version": (
                raw.get("processing_pipeline_version") or "legacy-import"
            ),
            "filename": filename,
            "saved_filename": filename,
        })
    return rows
