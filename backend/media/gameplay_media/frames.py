"""Frames cached in the object store: the UI's proof frames, the agents' thumbnails, and the key frames sampling saves
while it decodes. A cache hit never reads the video."""

from collections.abc import Callable
from pathlib import Path
from typing import Literal
from uuid import uuid4

import numpy as np

from gameplay_core.models import Video
from gameplay_core.protocols import ObjectStore
from gameplay_media.images import GRAB_QUALITY, THUMB_QUALITY, encode_jpeg, thumbnail
from gameplay_media.video import frame_at

Size = Literal["thumb", "full"]


def frame_key(video_id: str, t: float, size: Size) -> str:
    return f"frames/{video_id}/{t:.3f}_{size}.jpg"


def copy_dir(cache_dir: Path, video_id: str) -> Path:
    """The folder of a video's local copy in a cache folder."""
    return Path(cache_dir) / "videos" / video_id


def local_copy(objects: ObjectStore, video: Video, cache_dir: Path) -> Path:
    """The video in a local cache folder, downloaded once. Named after its storage key, never the uploaded file name
    (user input). The download goes to a temporary name first, so a concurrent reader never sees half a file."""
    path = copy_dir(cache_dir, video.id) / Path(video.storage_key).name
    if not path.exists():
        part = path.with_name(f"{path.name}.{uuid4().hex}.part")
        objects.get_file(video.storage_key, part)
        part.replace(path)
    return path


def encode_frame(img: np.ndarray, size: Size) -> bytes:
    """A decoded frame as the cache stores it: `thumb` is 180 px on its short side at quality 80, `full` is the frame
    as is at quality 95."""
    return encode_jpeg(thumbnail(img), THUMB_QUALITY) if size == "thumb" else encode_jpeg(img, GRAB_QUALITY)


def save_frame(objects: ObjectStore, video_id: str, t: float, img: np.ndarray, size: Size) -> bytes:
    """Stores a decoded frame under its cache key (encode_frame)."""
    data = encode_frame(img, size)
    objects.put_bytes(frame_key(video_id, t, size), data, "image/jpeg")
    return data


def cached_frame(objects: ObjectStore, video: Video, t: float, size: Size, video_path: Callable[[], Path]) -> bytes:
    """JPEG of the frame at `t`, cut from the video only on a cache miss. `video_path` gives a local copy of the video
    and is called only then (the API downloads one, the worker already has the job's copy)."""
    key = frame_key(video.id, t, size)
    if objects.exists(key):
        return objects.get_bytes(key)
    img, _ = frame_at(video_path(), t)
    return save_frame(objects, video.id, t, img, size)
