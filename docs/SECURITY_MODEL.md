# EntroChat Security Model

## Trusted component

Python's OS-backed `secrets.token_bytes()` implementation is authoritative. Security operations must obtain randomness from this interface or an equally validated OS CSPRNG.

## Untrusted experimental components

- Laptop camera hardware and firmware
- Network camera streams
- Captured RGB/BGR pixels
- Grayscale conversion
- Gaussian blur and residual extraction
- Hash-conditioned residual bytes
- Prototype health-test outcomes

An attacker may alter the scene, light the camera, replay recorded video, control visible content, or exploit camera/driver behavior. Image movement alone does not establish independent, unpredictable noise.

## Threat model

The prototype assumes a local, authenticated operator may choose to collect diagnostic data. It does not assume that camera data is secret or unpredictable. An active attacker may substitute frames or influence changing pixels. Camera unplugging or driver failure must suspend capture.

## Security boundaries

`EntropyPipeline` processes camera data but never uses it for key generation or replaces the trusted random source. OS random material can be supplied to `OSAnchoredKeyDerivation`; residual data is not a valid input to that component.

## Why hashing is insufficient

SHA-256 maps a bit string to a 32-byte digest deterministically. It can reduce, preserve, or encode input dependence; it cannot add entropy. Hash output length must not be interpreted as min-entropy. It is not evidence of a secure source.

## Why this is not production-ready

The camera source has no validated min-entropy model, no independent NIST SP 800-90B evaluation, no replay/spoof resistance, and no demonstrated independence from attacker-controlled visual scene changes. A future implementation must combine any camera contribution in a documented design that cannot weaken OS-CSPRNG security.

## Explicit limitations

- Camera frames are processed image data, not verified raw sensor noise.
- Camera movement approximately every five seconds is a future design assumption only. Movement does not prove entropy or unpredictability.
- Repetition and proportion thresholds are experimental. They are not validated NIST SP 800-90B thresholds and passing them does not establish entropy.
- SHA-256 and SHA-512 conditioning cannot create entropy.
- The OS CSPRNG exposed by Python's `secrets` module remains the only trusted source used for cryptographic key material.
- Camera residuals and camera-conditioned outputs may never independently generate production cryptographic keys.
