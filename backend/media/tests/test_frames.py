import io

from PIL import Image

from gameplay_core.models import Video
from gameplay_core.testing import FakeObjectStore
from gameplay_media.frames import cached_frame, frame_key, local_copy, save_frame
from gameplay_media.video import frame_at


def test_a_frame_is_cut_once_then_served_from_the_store(clip, tmp_path):
    objects = FakeObjectStore()
    objects.put_file("videos/v1/source.mp4", clip)
    video = Video(id="v1", storage_key="videos/v1/source.mp4", filename="../../evil.mp4")

    def local():
        return local_copy(objects, video, tmp_path)

    thumb = cached_frame(objects, video, 0.7, "thumb", local)
    assert Image.open(io.BytesIO(thumb)).size == (180, 360)
    assert objects.exists("frames/v1/0.700_thumb.jpg")
    objects.objects["videos/v1/source.mp4"] = b"gone"  # a second request must not read the video again
    assert cached_frame(objects, video, 0.7, "thumb", local) == thumb
    full = cached_frame(objects, video, 0.7, "full", local)
    assert Image.open(io.BytesIO(full)).size == (160, 320)


def test_a_frame_saved_while_decoding_is_the_one_the_cache_serves_and_no_video_is_read(clip):
    objects, video = FakeObjectStore(), Video(id="v1", storage_key="videos/v1/source.mp4", filename="clip.mp4")
    img, t = frame_at(clip, 0.7)
    save_frame(objects, video.id, t, img, "thumb")  # what sampling does with the frames it already decoded
    assert frame_key("v1", t, "thumb") == "frames/v1/0.700_thumb.jpg"

    def no_video():
        raise AssertionError("the video must not be read")

    assert Image.open(io.BytesIO(cached_frame(objects, video, t, "thumb", no_video))).size == (180, 360)
