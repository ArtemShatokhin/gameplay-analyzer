"""Frame images: JPEG encoding, thumbnails and the time strip. Output is deterministic (the same input gives the same
bytes): the analysis agent rebuilds earlier images when it builds a request, and its prompt cache holds only if the
bytes match."""

import io

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

THUMB_EDGE = 180  # px, the short side of the key-frame images
THUMB_QUALITY = 80  # JPEG quality of those images
GRAB_QUALITY = 95  # JPEG quality of a full-size frame
STRIP = 28  # px of black strip above a frame with its time: one row of Claude's 28x28-px visual tokens (vision docs)
STRIP_PAD = 3  # px kept free around the text inside the strip
STAMP_QUALITY = 95  # JPEG quality of a stamped frame: high, so encoding a JPEG again barely changes it


def clock(t: float) -> str:
    """'1:15.2': minutes running past 60, seconds to a tenth (used in timelines and tool results)."""
    return f"{int(t // 60)}:{t % 60:04.1f}"


def label(t: float) -> str:
    """'75.25s 1:15': seconds, then minutes:seconds with minutes running past 60."""
    return f"{t:.2f}s {int(t // 60)}:{int(t % 60):02d}"


def encode_jpeg(img: np.ndarray, quality: int) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("JPEG encoding failed")
    return buf.tobytes()


def thumbnail(img: np.ndarray, short_edge: int = THUMB_EDGE) -> np.ndarray:
    """The frame shrunk to `short_edge` on its short side: popups read at the same size in portrait and landscape
    recordings, where a fixed 180 px width made a landscape frame 180 x 81."""
    h, w = img.shape[:2]
    scale = short_edge / min(h, w)
    return cv2.resize(img, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    # Pillow's bundled scalable font: the same on Windows and in Linux containers, nothing to download.
    return ImageFont.load_default(size=size)


def stamped(jpeg: bytes, t: float, resolution: int = 100) -> bytes:
    """The frame with a black strip added above it (the frame itself is not covered) and its time label in white, in
    the largest font size that fits. `resolution` is the percent of the frame's width and height kept; the strip
    keeps its height so the time stays readable."""
    frame = Image.open(io.BytesIO(jpeg)).convert("RGB")
    if resolution != 100:
        frame = frame.resize(
            (round(frame.width * resolution / 100), round(frame.height * resolution / 100)), Image.Resampling.LANCZOS
        )
    w, h = frame.size
    out = Image.new("RGB", (w, h + STRIP), (0, 0, 0))
    out.paste(frame, (0, STRIP))
    draw = ImageDraw.Draw(out)
    text = label(t)
    for size in range(STRIP, 0, -1):
        font = _font(size)
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
        if bottom - top <= STRIP - 2 * STRIP_PAD and right - left <= w - 2 * STRIP_PAD:
            break
    draw.text((STRIP_PAD - left, (STRIP - (bottom - top)) // 2 - top), text, font=font, fill=(255, 255, 255))
    buf = io.BytesIO()
    out.save(buf, format="JPEG", quality=STAMP_QUALITY)
    return buf.getvalue()
