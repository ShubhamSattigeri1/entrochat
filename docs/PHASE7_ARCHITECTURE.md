# EntroChat Phase 7 Architecture

## Scope

Phase 7 adds a modular experimental camera-data pipeline. It does not validate camera entropy or implement messaging or encryption.

## Data flow

```text
CameraCapture
  -> CapturedFrame
  -> FrameValidator
  -> FramePreprocessor
  -> ResidualExtractor
  -> SampleCollector
  -> SourceHealthMonitor
  -> CryptographicConditioner
  -> EntropyAccounting
  -> JSON report
```

The `PythonSecretsRandomSource` is separate and remains authoritative for cryptographic randomness.

## Corrected processing and shutdown flow

For each accepted frame:

1. Validate and preprocess the frame.
2. Extract signed int16 residual samples.
3. Run the experimental repetition and proportion checks.
4. Only if both checks pass, append residual samples to the collector.
5. Conditionally hash only complete batches.

A health failure is recorded and raises `HealthFailureError` before collector state is changed. No failed-frame samples enter pending buffers, conditioned outputs, or entropy accounting.

At shutdown, the collector flushes only after checking pending residual values. If health passes, the partial batch is conditioned and accounted. If health fails, the partial sample count is recorded in the report and discarded explicitly. Repeated flushes return no work.

Conditioned digests are retained in a bounded deque. Reports do not retain or serialize the complete digest history.

## Key derivation boundary

`OSAnchoredKeyDerivation` accepts `TrustedKeyMaterial`, not arbitrary bytes. Trusted material is obtained only through `TrustedKeyMaterial.from_os(...)` over `SecureRandomSource`; in the current implementation this is `PythonSecretsRandomSource`.

Python cannot cryptographically prove an application's provenance at runtime. The boundary is a type-level and API-level separation that prevents accidental direct use of camera bytes; applications must not construct trusted wrappers from camera data or experimental conditioning output.

## Module responsibilities

- `config/settings.py`: camera, batch, residual, health, output, and timeout settings.
- `capture/base.py`: hardware-independent capture interface.
- `capture/frame.py`: timestamped, identified frame object.
- `capture/webcam.py`: Windows/OpenCV webcam adapter.
- `processing/validator.py`: dtype, dimensions, resolution, empty-frame, and duplicate-frame checks.
- `processing/preprocessor.py`: grayscale conversion while preserving the original frame.
- `processing/residual_extractor.py`: signed `original - GaussianBlur(original)` residual extraction.
- `processing/sample_collector.py`: chronological, bounded, int16 residual batching and diagnostics.
- `health/repetition.py`: prototype consecutive-repeat health check.
- `health/proportion.py`: prototype adaptive window proportion check.
- `health/monitor.py`: startup/runtime status and suspended-on-failure behavior.
- `conditioning/conditioner.py`: deterministic, versioned SHA-256/SHA-512 input encoding and hashing.
- `entropy/estimator.py`: explicit unknown, experimental, and validated estimator states.
- `entropy/accounting.py`: conservative records of samples, source, conditioning, and output length.
- `security/random_source.py`: OS-backed `secrets.token_bytes()` interface.
- `security/key_derivation.py`: derivation only from caller-supplied trusted key material.
- `pipeline/engine.py`: orchestration, logging, structured reports, and shutdown.

## Residual interpretation

Residuals are processed image data: subtraction removes only local spatial structure. They are not isolated sensor noise and have no established min-entropy. Unit tests use synthetic data only.

## Security boundaries

Camera frames, residuals, conditioning output, health results, and entropy records are untrusted with respect to cryptographic security. `secrets.token_bytes()` is the trusted randomness source. Webcam data must not directly generate encryption keys.

## Health limitations

The repetition and adaptive-proportion tests are prototype staleness/frequency guards. They are not an implementation or proof of NIST SP 800-90B compliance. Thresholds require a justified source model and an assessed adversarial environment. Passing either test, or all tests, does not establish unpredictability.

## Entropy accounting

The default estimator returns `unknown` and a justification. Experimental estimates must require an explicit estimator implementation and documented methodology. Validated estimates require an independently performed evaluation. SHA-256 output length is a digest length, not an entropy estimate.

## Conditioning

The conditioner prepends a fixed magic value, encoding version, metadata lengths, source and session identifiers, payload length, and payload. This prevents ambiguous concatenation and makes output deterministic for identical input. Hashing is not entropy generation.

Camera movement every five seconds is a future iPhone design assumption, not evidence that camera residuals contain entropy.

## Future iPhone integration

Implement a network-stream adapter behind `CameraCapture` and preserve frame timestamps, source identifiers, session separation, and disconnection behavior. No iPhone capture protocol is implemented in this phase.

## NIST SP 800-90B evaluation requirements

A future evaluation must define the raw noise source and postprocessing boundary, collect independent IID-vs-correlated evidence, use approved estimators on the defined source, model restart and health behavior, address attacker control and spoofing, and document confidence intervals and model assumptions. Any camera contribution requires reassessment after hardware, firmware, processing, or deployment changes.
