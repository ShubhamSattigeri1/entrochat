"""Analyze real and simulated Phase 8 datasets separately."""

import argparse
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from entrochat.phase8.analysis import run_comparative_analysis
from entrochat.phase8.layout import DatasetLayout


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset-dir",
        type=Path,
        nargs="+",
        required=True,
        help="Dataset directories with manifest.csv or a legacy metadata.csv.",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=PROJECT_ROOT / "reports" / "phase8",
    )
    args = parser.parse_args()
    dataset_dirs = [
        path if path.is_absolute() else PROJECT_ROOT / path
        for path in args.dataset_dir
    ]
    output_root = args.output_root
    if not output_root.is_absolute():
        output_root = PROJECT_ROOT / output_root
    summaries, outputs = run_comparative_analysis(
        dataset_dirs,
        DatasetLayout(output_root),
    )
    print(f"Analyzed {len(summaries)} dataset(s):")
    for summary in summaries:
        print(
            f"  {summary['source_type']}: {summary['dataset_id']} "
            f"({summary['frame_count']} frames)"
        )
    print("Generated outputs:")
    for output in outputs:
        print(f"  {output}")
    print("Interpretation: descriptive image statistics only; entropy remains UNKNOWN.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
