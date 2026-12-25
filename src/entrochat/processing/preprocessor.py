import cv2
import numpy as np

from ..capture.frame import CapturedFrame


class FramePreprocessor:
    def to_grayscale(self, frame: CapturedFrame) -> tuple[np.ndarray, np.ndarray]:
        original = frame.pixels
        if original.ndim == 2:
            gray = original.copy()
        else:
            gray = cv2.cvtColor(original, cv2.COLOR_BGR2GRAY)
        return original, gray
