# Phase 8 Dataset Schema

## Directory layout

```text
reports/phase8/
  real_dataset/
    baseline/<session-id>/
    repeated_sessions/<session-id>/
  simulated_dataset/
    lighting/<dataset-id>--<transformation>/
    translation/<dataset-id>--<transformation>/
    rotation/<dataset-id>--<transformation>/
    perspective/<dataset-id>--<transformation>/
    cropping/<dataset-id>--<transformation>/
    contrast/<dataset-id>--<transformation>/
  metadata/
  analysis/<dataset-id>/
  plots/
  summaries/
```

Each dataset directory contains PNG frames and a `manifest.csv`. Capture also
copies the manifest into `metadata/` as a convenient session index. Analysis
outputs per-frame and histogram CSVs under `analysis/<dataset-id>/`, comparison
tables and the Markdown report under `summaries/`, and PNG charts under
`plots/`.

## Manifest columns

| Column | Meaning |
|---|---|
| `dataset_id` | Stable identifier for this dataset variant. |
| `session_id` | Capture session identifier; simulated sessions are marked with `--sim`. |
| `source_type` | Exactly `real` or `simulated`. |
| `original_source_frame` | Source camera/frame identifier, preserved in variants. |
| `frame_number` | Frame order within the dataset. |
| `capture_timestamp` | Original UTC capture timestamp when available; inherited by simulations. |
| `resolution_width`, `resolution_height` | Stored image dimensions in pixels. |
| `transformation_name` | Empty for real frames; transformation identifier for variants. |
| `transformation_parameters` | Canonical JSON object recording effective parameters. |
| `random_seed` | Per-frame deterministic simulation seed; empty for real captures. |
| `processing_pipeline_version` | Phase 8 pipeline identifier or legacy import marker. |
| `filename` | Image path relative to the dataset directory. |

Real capture manifests identify camera frames but do not assert that the pixels
are raw sensor values or entropy. The legacy Phase 4 `metadata.csv`
(`frame_number,timestamp,elapsed_seconds,read_interval_ms,mean_intensity,
std_intensity,saved_filename`) is supported read-only without rewriting its
schema or files.

## Analysis outputs

Per-frame CSVs include mean intensity, standard deviation, unique intensity
count, Shannon intensity entropy, residual standard deviation, available
temporal correlation, horizontal/vertical spatial correlation, frame-to-frame
mean absolute difference, changed-pixel fraction, and correlation sample
count. Correlations use at most 16,384 deterministic evenly spaced pixel pairs
per frame for practical compute, so they are descriptive approximations.
Histograms report intensity and signed residual counts. Dataset comparisons
retain `source_type` so simulated results are never relabeled as camera captures.

These are descriptive pixel/image measurements. They are not min-entropy
estimates and cannot establish independence.
