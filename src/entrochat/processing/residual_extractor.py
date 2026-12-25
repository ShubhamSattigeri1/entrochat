import cv2
import numpy as np


class ResidualExtractor:
    def __init__(self, kernel: tuple[int, int] = (5, 5)) -> None:
        if len(kernel) != 2 or kernel[0] <= 0 or kernel[1] <= 0:
            raise ValueError("Gaussian kernel must contain two positive values")
        if kernel[0] % 2 == 0 or kernel[1] % 2 == 0:
            raise ValueError("Gaussian kernel values must be odd")
        self.kernel = kernel

    def extract(self, grayscale: np.ndarray) -> np.ndarray:
        if grayscale.dtype != np.uint8 or grayscale.ndim != 2:
            raise ValueError("Residual extraction requires a 2-D uint8 grayscale frame")
        blurred = cv2.GaussianBlur(grayscale, self.kernel, 0)
        # int16 prevents unsigned underflow and retains signed residual values.
        return grayscale.astype(np.int16) - blurred.astype(np.int16)
