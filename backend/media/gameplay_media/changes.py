"""How much a screen changed between two samples, as PySceneDetect's ContentDetector measures it: on small HSV images.
Sampling scores scene cuts and writes the per-pixel change maps with these; the heatmap compares screens with them."""

import cv2
import numpy as np

DIFF_WIDTH = 64  # px: the width the HSV difference is computed at, as PySceneDetect's ContentDetector does
SCENE_CUT = 27.0  # a score above this is a new scene, PySceneDetect's default; the default set's return trips use it
#                   too: a screen within it of an earlier one is that screen again


def small_hsv(frame: np.ndarray) -> np.ndarray:
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (DIFF_WIDTH, round(DIFF_WIDTH * h / w)), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(small, cv2.COLOR_BGR2HSV).astype(np.int16)


def change(a: np.ndarray, b: np.ndarray) -> float:
    """The whole-screen score: mean absolute HSV difference."""
    return float(np.abs(a - b).mean())


def pixel_change(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The same difference per pixel (mean over the 3 HSV channels, rounded): the change maps' values."""
    return np.round(np.abs(a - b).mean(-1)).astype(np.uint8)
