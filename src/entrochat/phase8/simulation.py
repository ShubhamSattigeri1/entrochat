import json
from pathlib import Path
import re
from typing import Iterable

import cv2
import numpy as np

from . import PHASE8_PIPELINE_VERSION
from .layout import DatasetLayout
from .manifest import read_manifest, write_manifest


TRANSFORM_CATEGORIES = {
    "brightness": "lighting",
    "gamma": "lighting",
    "contrast": "contrast",
    "texture": "contrast",
    "translation": "translation",
    "rotation": "rotation",
    "perspective": "perspective",
    "crop": "cropping",
}


def _validate_image(image: np.ndarray, path: Path | None = None) -> None:
    if not isinstance(image, np.ndarray) or image.size == 0:
        raise ValueError(f"Image is empty or invalid: {path or '<array>'}")
    if image.dtype != np.uint8:
        raise ValueError(f"Image must be uint8: {path or '<array>'}")
    if image.ndim not in (2, 3) or (image.ndim == 3 and image.shape[2] != 3):
        raise ValueError(f"Unsupported image shape {image.shape}: {path or '<array>'}")


def transform_image(
    image: np.ndarray,
    name: str,
    parameters: dict,
    seed: int,
) -> tuple[np.ndarray, dict]:
    _validate_image(image)
    if not isinstance(parameters, dict):
        raise ValueError("Transformation parameters must be a JSON object")
    if not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if not isinstance(name, str) or name not in TRANSFORM_CATEGORIES:
        raise ValueError(f"Unsupported transformation: {name}")
    rng = np.random.default_rng(seed)
    height, width = image.shape[:2]
    exact = dict(parameters)

    if name == "brightness":
        offset = float(parameters["offset"])
        result = np.clip(image.astype(np.float32) + offset, 0, 255).astype(np.uint8)
        exact["offset"] = offset
    elif name == "gamma":
        gamma = float(parameters["gamma"])
        if gamma <= 0:
            raise ValueError("gamma must be positive")
        lookup = np.clip(
            ((np.arange(256, dtype=np.float64) / 255.0) ** gamma) * 255.0,
            0,
            255,
        ).astype(np.uint8)
        result = cv2.LUT(image, lookup)
        exact["gamma"] = gamma
    elif name == "contrast":
        alpha = float(parameters["alpha"])
        beta = float(parameters.get("beta", 0))
        if alpha < 0:
            raise ValueError("contrast alpha cannot be negative")
        result = np.clip(image.astype(np.float32) * alpha + beta, 0, 255).astype(np.uint8)
        exact.update({"alpha": alpha, "beta": beta})
    elif name == "texture":
        noise_std = float(parameters["noise_std"])
        if noise_std < 0:
            raise ValueError("noise_std cannot be negative")
        noise = rng.normal(0.0, noise_std, size=image.shape)
        result = np.clip(image.astype(np.float32) + noise, 0, 255).astype(np.uint8)
        exact["noise_std"] = noise_std
    elif name == "translation":
        dx = float(parameters["dx"])
        dy = float(parameters["dy"])
        matrix = np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]], dtype=np.float32)
        result = cv2.warpAffine(
            image,
            matrix,
            (width, height),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REFLECT_101,
        )
        exact.update({"dx": dx, "dy": dy, "border_mode": "reflect_101"})
    elif name == "rotation":
        angle = float(parameters["angle_degrees"])
        center = (width / 2.0, height / 2.0)
        matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
        result = cv2.warpAffine(
            image,
            matrix,
            (width, height),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REFLECT_101,
        )
        exact.update({
            "angle_degrees": angle,
            "center": list(center),
            "border_mode": "reflect_101",
        })
    elif name == "perspective":
        max_offset = float(parameters["max_offset"])
        if max_offset < 0:
            raise ValueError("max_offset cannot be negative")
        source = np.float32([
            [0, 0],
            [width - 1, 0],
            [width - 1, height - 1],
            [0, height - 1],
        ])
        offsets = rng.uniform(-max_offset, max_offset, size=(4, 2)).astype(np.float32)
        destination = source + offsets
        matrix = cv2.getPerspectiveTransform(source, destination)
        result = cv2.warpPerspective(
            image,
            matrix,
            (width, height),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REFLECT_101,
        )
        exact.update({
            "max_offset": max_offset,
            "destination_corners": destination.tolist(),
            "border_mode": "reflect_101",
        })
    else:
        fraction = float(parameters.get("crop_fraction", 0.8))
        if not 0 < fraction <= 1:
            raise ValueError("crop_fraction must be in (0, 1]")
        crop_width = max(1, int(round(width * fraction)))
        crop_height = max(1, int(round(height * fraction)))
        max_x = width - crop_width
        max_y = height - crop_height
        x = int(parameters.get("x", rng.integers(0, max_x + 1)))
        y = int(parameters.get("y", rng.integers(0, max_y + 1)))
        if x < 0 or y < 0 or x + crop_width > width or y + crop_height > height:
            raise ValueError("crop x/y and crop_fraction exceed image bounds")
        crop = image[y:y + crop_height, x:x + crop_width]
        result = cv2.resize(crop, (width, height), interpolation=cv2.INTER_LINEAR)
        exact.update({
            "crop_fraction": fraction,
            "x": x,
            "y": y,
            "crop_width": crop_width,
            "crop_height": crop_height,
            "resize_interpolation": "linear",
        })

    return result, exact


def simulate_dataset(
    source_dir: Path,
    layout: DatasetLayout,
    transformations: Iterable[dict],
    seed: int,
) -> list[Path]:
    if not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    source_rows = read_manifest(source_dir)
    if not source_rows:
        raise ValueError(f"No images found in source dataset: {source_dir}")
    if len({row["dataset_id"] for row in source_rows}) != 1:
        raise ValueError(f"Source manifest contains multiple dataset IDs: {source_dir}")
    layout.ensure()
    generated: list[Path] = []
    source_dataset_id = source_rows[0]["dataset_id"]
    occurrences: dict[str, int] = {}
    used_variant_ids: set[str] = set()

    for spec in transformations:
        if not isinstance(spec, dict):
            raise ValueError("Each transformation config entry must be an object")
        name = spec.get("name")
        if not isinstance(name, str) or name not in TRANSFORM_CATEGORIES:
            raise ValueError(f"Unsupported transformation in config: {name}")
        if not isinstance(spec.get("parameters", {}), dict):
            raise ValueError(f"Parameters for {name} must be a JSON object")
        safe_name = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-")
        occurrences[name] = occurrences.get(name, 0) + 1
        variant = spec.get("variant")
        if variant is not None and not isinstance(variant, str):
            raise ValueError("Transformation variant labels must be strings")
        suffix = variant or (
            str(occurrences[name]) if occurrences[name] > 1 else ""
        )
        safe_suffix = re.sub(r"[^A-Za-z0-9_-]+", "-", suffix).strip("-")
        variant_id = f"{source_dataset_id}--{safe_name}"
        if safe_suffix:
            variant_id += f"-{safe_suffix}"
        if variant_id in used_variant_ids:
            variant_id += f"-{occurrences[name]}"
        if variant_id in used_variant_ids:
            raise ValueError(f"Duplicate simulated dataset identifier: {variant_id}")
        used_variant_ids.add(variant_id)
        variant_dir = (
            layout.simulated / TRANSFORM_CATEGORIES[name] / variant_id
        )
        variant_dir.mkdir(parents=True, exist_ok=False)
        rows: list[dict] = []

        for index, source_row in enumerate(source_rows):
            source_filename = (
                source_row.get("filename") or source_row.get("saved_filename")
            )
            image_path = source_dir / source_filename
            image = cv2.imread(str(image_path), cv2.IMREAD_UNCHANGED)
            if image is None:
                raise ValueError(f"Could not read source image: {image_path}")
            _validate_image(image, image_path)
            image_seed = int(seed) + index
            transformed, exact_parameters = transform_image(
                image,
                name,
                spec.get("parameters", {}),
                image_seed,
            )
            filename = f"frame_{index + 1:06d}.png"
            target = variant_dir / filename
            if not cv2.imwrite(str(target), transformed):
                raise OSError(f"Could not save simulated image: {target}")
            height, width = transformed.shape[:2]
            rows.append({
                "dataset_id": variant_id,
                "session_id": f"{source_row['session_id']}--sim",
                "source_type": "simulated",
                "original_source_frame": (
                    source_row.get("original_source_frame") or source_filename
                ),
                "frame_number": source_row.get("frame_number") or index + 1,
                "capture_timestamp": source_row.get("capture_timestamp", ""),
                "resolution_width": width,
                "resolution_height": height,
                "transformation_name": name,
                "transformation_parameters": exact_parameters,
                "random_seed": image_seed,
                "processing_pipeline_version": PHASE8_PIPELINE_VERSION,
                "filename": filename,
            })
        manifest_path = variant_dir / "manifest.csv"
        write_manifest(manifest_path, rows)
        generated.append(variant_dir)
    return generated


def load_transform_config(path: Path | None) -> list[dict]:
    if path is None:
        return [
            {"name": "brightness", "parameters": {"offset": 20}},
            {"name": "gamma", "parameters": {"gamma": 1.2}},
            {"name": "contrast", "parameters": {"alpha": 1.15, "beta": 0}},
            {"name": "translation", "parameters": {"dx": 5, "dy": 0}},
            {"name": "rotation", "parameters": {"angle_degrees": 2}},
            {"name": "perspective", "parameters": {"max_offset": 4}},
            {"name": "crop", "parameters": {"crop_fraction": 0.9}},
            {"name": "texture", "parameters": {"noise_std": 2}},
        ]
    with path.open("r", encoding="utf-8") as file:
        config = json.load(file)
    if not isinstance(config, list) or not all(isinstance(item, dict) for item in config):
        raise ValueError("Transformation config must be a JSON list of objects")
    return config
