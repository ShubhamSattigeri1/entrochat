# Phase 8 Controlled Dataset Analysis

## Observed measurements

- Real datasets analyzed: 1; frames: 488.
- Simulated datasets analyzed: 1; transformed frames: 488.
- CSV outputs contain per-frame intensity, residual, spatial, and available temporal metrics.

## Simulated effects

- Simulated variants are transformations of identified source frames. They are dependent observations, not new independent camera captures.
- Transformation effects are descriptive comparisons only.

## Interpretations

- Intensity and residual distributions, spatial correlations, and frame-to-frame metrics describe these image files only.
- Correlation values use at most 16384 deterministic evenly spaced pixel pairs per frame to bound computation; they are descriptive approximations.
- Low measured correlation does not prove independence. Shannon intensity entropy is not a min-entropy estimate.
- Entropy status remains UNKNOWN; no camera entropy is validated or credited.

## Limitations

- Processed webcam images are not raw sensor measurements. The legacy Phase 4 baseline was saved as grayscale images.
- Simulated transformations cannot establish real-world camera entropy or create independent entropy.
- No cryptographic entropy credit or NIST SP 800-90B compliance is claimed. OS-backed Python `secrets` remains the trusted random source.
- Camera movement every five seconds is a future design assumption, not evidence of entropy.

## Generated plots

- `intensity_distributions.png`
- `residual_distributions.png`
- `real_temporal_correlations.png`
- `spatial_correlations.png`
- `session_comparison.png`
