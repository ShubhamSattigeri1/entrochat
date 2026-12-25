from dataclasses import dataclass
from pathlib import Path


SIMULATION_CATEGORIES = (
    "lighting",
    "translation",
    "rotation",
    "perspective",
    "cropping",
    "contrast",
)


@dataclass(frozen=True)
class DatasetLayout:
    root: Path

    @property
    def real_baseline(self) -> Path:
        return self.root / "real_dataset" / "baseline"

    @property
    def repeated_sessions(self) -> Path:
        return self.root / "real_dataset" / "repeated_sessions"

    @property
    def simulated(self) -> Path:
        return self.root / "simulated_dataset"

    @property
    def metadata(self) -> Path:
        return self.root / "metadata"

    @property
    def analysis(self) -> Path:
        return self.root / "analysis"

    @property
    def plots(self) -> Path:
        return self.root / "plots"

    @property
    def summaries(self) -> Path:
        return self.root / "summaries"

    def ensure(self) -> "DatasetLayout":
        paths = [
            self.real_baseline,
            self.repeated_sessions,
            self.simulated,
            self.metadata,
            self.analysis,
            self.plots,
            self.summaries,
        ]
        paths.extend(self.simulated / category for category in SIMULATION_CATEGORIES)
        for path in paths:
            path.mkdir(parents=True, exist_ok=True)
        return self
