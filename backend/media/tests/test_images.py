import io

import numpy as np
from PIL import Image

from gameplay_media.images import STRIP, encode_jpeg, label, stamped, thumbnail


def test_clock_is_minutes_and_seconds_to_a_tenth_with_minutes_past_60():
    from gameplay_media.images import clock

    assert clock(75.25) == "1:15.2" and clock(3896.02) == "64:56.0" and clock(0) == "0:00.0"


def test_label_is_seconds_and_minutes():
    assert label(75.25) == "75.25s 1:15"
    assert label(3601.0) == "3601.00s 60:01"


def test_thumbnail_has_a_180_px_short_side_keeping_the_aspect():
    assert thumbnail(np.zeros((320, 160, 3), np.uint8)).shape == (360, 180, 3)  # portrait: 180 px wide
    assert thumbnail(np.zeros((720, 1600, 3), np.uint8)).shape == (180, 400, 3)  # landscape: 180 px high


def test_stamped_adds_a_strip_above_and_is_deterministic():
    jpeg = encode_jpeg(np.full((100, 60, 3), 128, np.uint8), quality=95)
    a, b = stamped(jpeg, 12.5), stamped(jpeg, 12.5)
    assert a == b
    im = Image.open(io.BytesIO(a))
    assert im.size == (60, 100 + STRIP)


def test_stamped_scales_the_frame_but_keeps_the_strip_height():
    jpeg = encode_jpeg(np.full((100, 60, 3), 128, np.uint8), quality=95)
    im = Image.open(io.BytesIO(stamped(jpeg, 1.0, resolution=50)))
    assert im.size == (30, 50 + STRIP)
