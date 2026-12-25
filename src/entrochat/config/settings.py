from dataclasses import dataclass, field
from pathlib import Path
import os


@dataclass(frozen=True)
class HealthSettings:
    repetition_threshold: int = 64
    proportion_window: int = 1024
    proportion_threshold: int = 900


@dataclass(frozen=True)
class Settings:
    camera_index: int = 0
    resolution: tuple[int, int] = (640, 480)
    fps_target: int = 24
    processing_batch_size: int = 307200
    gaussian_kernel: tuple[int, int] = (5, 5)
    capture_timeout_seconds: float = 10.0
    output_dir: Path = Path("reports") / "phase7"
    diagnostic_logging: bool = True
    max_conditioned_outputs: int = 64
    health: HealthSettings = field(default_factory=HealthSettings)
    source_id: str = "laptop_webcam"

    @classmethod
    def from_environment(cls) -> "Settings":
        health = HealthSettings(
            repetition_threshold=int(os.getenv("ENTROCHAT_REPETITION_THRESHOLD", "64")),
            proportion_window=int(os.getenv("ENTROCHAT_PROPORTION_WINDOW", "1024")),
            proportion_threshold=int(os.getenv("ENTROCHAT_PROPORTION_THRESHOLD", "900")),
        )
        return cls(
            camera_index=int(os.getenv("ENTROCHAT_CAMERA_INDEX", "0")),
            fps_target=int(os.getenv("ENTROCHAT_FPS_TARGET", "24")),
            processing_batch_size=int(os.getenv("ENTROCHAT_BATCH_SIZE", "307200")),
            capture_timeout_seconds=float(os.getenv("ENTROCHAT_CAPTURE_TIMEOUT", "10")),
            output_dir=Path(os.getenv("ENTROCHAT_OUTPUT_DIR", "reports/phase7")),
            diagnostic_logging=os.getenv("ENTROCHAT_DIAGNOSTIC_LOGGING", "1") != "0",
            health=health,
        )
