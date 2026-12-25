
import numpy as np

from analysis.camera_analyzer import correlation

def test_identical_data():
    data = np.arange(100)
    assert correlation(data, data) > 0.99


def test_inverse_data():
    data = np.arange(100)
    assert correlation(data, -data) < -0.99


def test_constant_data():
    data = np.ones(100)
    assert correlation(data, data) is None
