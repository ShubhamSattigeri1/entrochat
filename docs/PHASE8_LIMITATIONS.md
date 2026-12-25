# Phase 8 Limitations

- A webcam frame is processed image data, not a raw sensor measurement. Camera
  firmware, automatic exposure, denoising, compression, ISP behavior, host
  buffering, and operating-system drivers can affect the observed pixels.
- The legacy 488-frame Phase 4 baseline consists of grayscale saved images.
  Phase 8 analyzes it read-only; it cannot recover information discarded by the
  earlier capture path.
- Synthetic translations, rotations, perspective warps, crops, brightness,
  gamma, contrast, and texture changes are simulated effects. Copies derived
  from the same source frame are dependent and are not independent samples.
- Descriptive Shannon intensity entropy, residual distributions, spatial
  correlations, and temporal statistics do not estimate cryptographic
  min-entropy. Low correlation is not proof of independence.
- Camera movement every five seconds is a future design assumption, not proof
  of entropy. Stationary recordings do not establish the behavior of moving or
  changing scenes.
- A deterministic seed makes simulations reproducible; it does not create
  physical unpredictability. The simulated noise transformation is not a
  physical sensor model.
- The experimental health checks are not validated NIST thresholds. This
  workflow does not claim NIST SP 800-90B compliance or validated entropy.
- SHA-256/SHA-512 conditioning cannot create entropy. Camera-derived data is
  never accepted as trusted key material and must not independently generate
  production cryptographic keys. Python `secrets` / the OS CSPRNG remains the
  only trusted cryptographic random source.
- OpenCV native camera reads may block beyond Python-level timeout checks.
  Camera permissions, backend behavior, resolution support, and automatic
  camera controls vary by platform and hardware.
- Physical-camera collection is not part of automated tests. Unit and
  integration tests use synthetic images and fake capture adapters.
