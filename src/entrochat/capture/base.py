from abc import ABC, abstractmethod

from .frame import CapturedFrame


class CameraCapture(ABC):
    """Hardware-independent interface for camera capture."""

    @abstractmethod
    def start(self) -> None:
        """Start the capture session."""

    @abstractmethod
    def stop(self) -> None:
        """Safely stop capture and release hardware resources."""

    @abstractmethod
    def read_frame(self) -> CapturedFrame:
        """Read and timestamp one frame."""
