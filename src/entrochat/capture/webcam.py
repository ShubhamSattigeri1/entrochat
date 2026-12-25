import logging
import time
from datetime import datetime, timezone

import cv2
import numpy as np

from ..exceptions.errors import CameraUnavailableError, FrameReadError
from .base import CameraCapture
from .frame import CapturedFrame


LOGGER = logging.getLogger("entrochat.capture.webcam")


class OpenCVWebcamCapture(CameraCapture):
    def __init__(
        self,
        camera_index: int = 0,
        resolution: tuple[int, int] = (640, 480),
        fps_target: int = 24,
        timeout_seconds: float = 10.0,
        source_id: str = "laptop_webcam",
    ) -> None:
        self.camera_index = camera_index
        self.resolution = resolution
        self.fps_target = fps_target
        self.timeout_seconds = timeout_seconds
        self.source_id = source_id
        self._capture: cv2.VideoCapture | None = None
        self._frame_id = 0
        self.actual_resolution: tuple[int, int] | None = None
        self.actual_fps: float | None = None
        self.actual_backend: str | None = None

    def start(self) -> None:
        if self._capture is not None:
            return
        started_at = datetime.now(timezone.utc).isoformat()
        LOGGER.info(
            "Opening webcam index=%d backend=requested-default started_at=%s",
            self.camera_index,
            started_at,
        )
        self._capture = cv2.VideoCapture(self.camera_index)
        if not self._capture.isOpened():
            self._capture.release()
            self._capture = None
            LOGGER.error("Webcam index=%d failed to open", self.camera_index)
            raise CameraUnavailableError(
                f"Webcam index {self.camera_index} could not be opened"
            )
        width, height = self.resolution
        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self._capture.set(cv2.CAP_PROP_FPS, self.fps_target)
        actual_width = int(round(self._capture.get(cv2.CAP_PROP_FRAME_WIDTH)))
        actual_height = int(round(self._capture.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        reported_fps = float(self._capture.get(cv2.CAP_PROP_FPS))
        self.actual_resolution = (actual_width, actual_height)
        self.actual_fps = reported_fps if reported_fps > 0 else None
        try:
            self.actual_backend = self._capture.getBackendName()
        except cv2.error:
            self.actual_backend = None
        LOGGER.info(
            "Webcam ready index=%d backend=%s resolution=%s fps=%s",
            self.camera_index,
            self.actual_backend or "unreported",
            self.actual_resolution,
            self.actual_fps,
        )
        if actual_width != width or actual_height != height:
            self.stop()
            raise CameraUnavailableError(
                f"Webcam resolution is {actual_width}x{actual_height}; "
                f"requested {width}x{height}"
            )

    def stop(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    def read_frame(self) -> CapturedFrame:
        """Read a frame.

        OpenCV native reads may block independently of Python timing; the
        timeout here is a bounded retry policy after completed read calls,
        and is not guaranteed to interrupt a blocked native read call.
        """
        if self._capture is None:
            raise FrameReadError("Capture session has not been started")
        deadline = time.monotonic() + self.timeout_seconds
        attempt = 0
        while time.monotonic() < deadline:
            attempt += 1
            read_started_at = datetime.now(timezone.utc).isoformat()
            read_started = time.monotonic()
            LOGGER.info(
                "Camera read attempt=%d started_at=%s",
                attempt,
                read_started_at,
            )
            try:
                ok, pixels = self._capture.read()
            except Exception:
                LOGGER.exception(
                    "Camera read attempt=%d raised an exception",
                    attempt,
                )
                raise
            read_ended = time.monotonic()
            read_ended_at = datetime.now(timezone.utc).isoformat()
            shape = tuple(pixels.shape) if isinstance(pixels, np.ndarray) else None
            dtype = str(pixels.dtype) if isinstance(pixels, np.ndarray) else None
            LOGGER.info(
                "Camera read attempt=%d ended_at=%s elapsed_seconds=%.6f "
                "ret=%s shape=%s dtype=%s",
                attempt,
                read_ended_at,
                read_ended - read_started,
                ok,
                shape,
                dtype,
            )
            if ok and pixels is not None:
                if not isinstance(pixels, np.ndarray):
                    raise FrameReadError("OpenCV returned a non-array frame")
                if pixels.dtype != np.uint8:
                    raise FrameReadError(
                        f"OpenCV returned unsupported dtype {pixels.dtype}; expected uint8"
                    )
                if pixels.ndim == 2:
                    pass
                elif pixels.ndim == 3 and pixels.shape[2] == 3:
                    pass
                else:
                    raise FrameReadError(
                        f"OpenCV returned unsupported frame shape {pixels.shape}; "
                        "expected grayscale 2-D or 3-channel BGR"
                    )
                self._frame_id += 1
                return CapturedFrame.now(pixels, self._frame_id, self.source_id)
            if not self._capture.isOpened():
                raise CameraUnavailableError("Webcam disconnected")
        raise FrameReadError("Timed out while waiting for a camera frame")
