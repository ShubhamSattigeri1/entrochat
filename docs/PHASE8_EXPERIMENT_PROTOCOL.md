# Phase 8 Controlled Dataset Experiment Protocol

## Purpose and scope

Phase 8 records stationary webcam image sequences and compares them with
explicitly simulated image transformations. It is an image-processing research
workflow, not an entropy-source validation, key-generation feature, or
cryptographic security claim.

Processed webcam images are not raw sensor measurements. The existing Phase 4
baseline at `reports/phase4_static/20261128_010628` contains 488 grayscale PNG
images and a legacy `metadata.csv`; the analysis reads those files in place and
does not convert or overwrite them.

## Recommended sequence

1. Keep the laptop and camera stationary, and note the room, lighting, camera,
   operating system, and any automatic exposure/focus settings in the lab
   notebook.
2. Record a short real baseline:

   ```powershell
   python phase8_collect.py --camera-index 0 --width 640 --height 480 --warmup-seconds 2 --duration-seconds 10 --collection baseline
   ```

3. Repeat separate sessions without moving the laptop. The default destination
   is `reports/phase8/real_dataset/repeated_sessions/`; `--collection
   repeated_sessions` is the default.
4. Generate simulated variations from the historical baseline (or another
   recorded dataset):

   ```powershell
   python phase8_simulate.py reports\phase4_static\20261128_010628 --seed 202603 --output-root reports\phase8\run_202603
   ```

   The default deterministic set includes brightness, gamma, contrast,
   translation, rotation, perspective, cropping, and texture changes. To select
   transformations and parameters, pass `--config path\to\transformations.json`.
   The JSON file is a list of objects, for example:

   ```json
   [
     {"name": "brightness", "parameters": {"offset": -15}},
     {"name": "translation", "parameters": {"dx": 4, "dy": -2}},
     {"name": "crop", "parameters": {"crop_fraction": 0.9}}
   ]
   ```

   Each generated frame records its effective parameters and per-frame seed.
   The original dataset is read-only and all variants are written below
   `<output-root>/simulated_dataset/`. Existing variant directories are not
   overwritten; use a new `--output-root` for another run.
5. Analyze a real and a simulated dataset separately and together:

   ```powershell
   python phase8_analyze.py --dataset-dir reports\phase4_static\20261128_010628 reports\phase8\real_dataset\repeated_sessions\SESSION_FOLDER reports\phase8\run_202603\simulated_dataset\lighting\VARIANT_FOLDER
   ```

   Substitute the actual session and variant directory names printed by the
   collection/simulation commands. Repeat `--dataset-dir` arguments as needed.
   Legacy Phase 4 `metadata.csv` manifests are read directly.
6. Preserve generated manifests, CSV analysis, plots, and Markdown report with
   the run. Record the command, seed, source dataset, and environment in the
   lab notebook before comparing sessions.

## Capture behavior

The collector uses the Phase 7 `OpenCVWebcamCapture` adapter and `FrameValidator`
for camera reads and frame shape/type checks. Dataset validation does not reject
identical consecutive images: repeated frames are retained because their
occurrence is itself a measurement. The requested resolution must be delivered
by the configured camera adapter. Frames are written losslessly as PNG, with
timestamps and source frame IDs recorded in each session manifest.

The Phase 8 recorder is a dataset acquisition path, not the Phase 7
health-gated entropy pipeline. It does not collect conditioned samples, assign
entropy credit, or create key material. Health-test behavior and thresholds are
not altered; they are not used to filter research images because that would
remove observations from the dataset.

Warmup frames are read and discarded; the configured recording clock starts
after warmup. Read, validation, and save failures are reported in the capture
summary, and the camera adapter is stopped in every exit path. OpenCV native
reads may block and cannot always be interrupted by a Python timeout.

## Interpretation rules

- Keep real-capture and simulated results labeled and analyzed separately.
- A transformed image is a dependent observation of its source frame, not a new
  independent sample. Random seeds make simulation repeatable; they do not
  model physical camera randomness.
- Intensity Shannon entropy and the other image statistics are descriptive.
  They are not min-entropy estimates, do not establish independence, and do not
  validate a noise source.
- Camera movement every five seconds is a future design assumption, not proof
  of entropy.
- SHA-256/SHA-512 conditioning cannot create entropy. OS-backed Python
  `secrets` remains the trusted source for cryptographic randomness; camera
  samples must not independently generate production keys.
- No NIST SP 800-90B compliance or camera entropy credit is claimed.
