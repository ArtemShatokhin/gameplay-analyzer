import numpy as np

from gameplay_media.changes import pixel_change, small_hsv


def test_pixel_change_is_the_rounded_mean_over_channels():
    a = np.zeros((1, 2, 3), np.int16)
    b = np.array([[[3, 0, 0], [6, 6, 7]]], np.int16)
    out = pixel_change(b, a)
    assert out.dtype == np.uint8 and out.tolist() == [[1, 6]]


def test_small_hsv_is_64_px_wide_keeping_the_aspect():
    assert small_hsv(np.zeros((320, 160, 3), np.uint8)).shape == (128, 64, 3)
