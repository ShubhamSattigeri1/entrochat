"""Create reproducible simulated image variants from an existing dataset."""

import argparse
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from entrochat.phase8.layout import DatasetLayout
from entrochat.phase8.simulation import load_transform_config, simulate_dataset


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--seed", type=int, default=202603)
    parser.add_argument(
        "--output-root",
        type=Path,
        default=PROJECT_ROOT / "reports" / "phase8",
    )
    args = parser.parse_args()
    source_dir = args.source_dir
    if not source_dir.is_absolute():
        source_dir = PROJECT_ROOT / source_dir
    config_path = args.config
    if config_path is not None and not config_path.is_absolute():
        config_path = PROJECT_ROOT / config_path
    output_root = args.output_root
    if not output_root.is_absolute():
        output_root = PROJECT_ROOT / output_root

    variants = simulate_dataset(
        source_dir,
        DatasetLayout(output_root),
        load_transform_config(config_path),
        args.seed,
    )
    for path in variants:
        print(path)
    print(f"Generated {len(variants)} simulated dataset(s), seed={args.seed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
