"""Synthetic EntroChat pipeline demonstration; test data, not entropy evidence."""

import logging

import numpy as np

from entrochat.capture.base import CameraCapture
from entrochat.capture.frame import CapturedFrame
from entrochat.config.settings import Settings
from entrochat.pipeline.engine import EntropyPipeline


class SyntheticCamera(CameraCapture):
    def __init__(self, count: int = 2) -> None:
        self.count = count
        self.index = 0

    def start(self) -> None:
        return

    def stop(self) -> None:
        return

    def read_frame(self) -> CapturedFrame:
        if self.index >= self.count:
            raise StopIteration
        rng = np.random.default_rng(1000 + self.index)
        pixels = rng.integers(0, 256, (480, 640, 3), dtype=np.uint8)
        frame = CapturedFrame.now(pixels, self.index + 1, "synthetic_test")
        self.index += 1
        return frame


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = Settings(
        resolution=(640, 480),
        processing_batch_size=100000,
        source_id="synthetic_test",
        health=Settings().health,
    )
    pipeline = EntropyPipeline(SyntheticCamera(2), settings, "synthetic-demo")
    print(pipeline.run(frame_limit=2))


if __name__ == "__main__":
    main()
