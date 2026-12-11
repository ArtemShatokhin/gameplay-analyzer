import base64
import io

import pytest
from PIL import Image

from gameplay_agent_kit.frames import FrameTools, look_tool, metadata
from gameplay_core.models import FrameKind, FrameRef, Video
from gameplay_core.testing import FakeObjectStore
from gameplay_media.testing import make_clip

FLOOR = 70


@pytest.fixture
def tools(tmp_path):
    clip = make_clip(tmp_path / "clip.mp4")  # 10 fps, 30 frames, 160x320
    video = Video(id="v1", storage_key="videos/v1/source.mp4", filename="clip.mp4", duration=3.0, fps=10)
    frames = [FrameRef(video_id="v1", t=i / 10, kind=FrameKind.settled) for i in range(0, 30, 3)]
    return FrameTools(FakeObjectStore(), video, lambda: clip, frames, FLOOR)


def image_size(block):
    return Image.open(io.BytesIO(base64.b64decode(block["source"]["data"]))).size


def test_look_shows_the_key_frames_in_range_on_sheets_at_the_default_resolution(tools):
    out = tools.look(0, 1.0)
    assert out[0]["text"].startswith("4 key frames from 0:00.0 to 0:01.0 at 70% resolution")
    assert out[1]["text"] == "Sheet: 0.00s 0:00 to 0.90s 0:00" and out[2]["type"] == "image"
    assert tools.shown == {0.0, 0.3, 0.6, 0.9}
    assert "at 100% resolution" in tools.look(0, 1.0, resolution=100)[0]["text"]


@pytest.mark.parametrize("bad", [FLOOR - 1, 30, 0, 101])
def test_look_refuses_a_resolution_below_the_default_or_above_100(tools, bad):
    with pytest.raises(ValueError, match="from 70"):
        tools.look(0, 1.0, resolution=bad)


def test_look_with_no_key_frames_points_to_grab(tools):
    assert "grab(t) shows any moment" in tools.look(0.31, 0.5)


def test_grab_shows_the_frame_at_full_size_with_its_own_time_and_rejects_times_outside(tools):
    out = tools.grab(0.74)  # round(7.4) = frame 7
    assert out[0]["text"] == "0.70s 0:00 at full size"
    assert image_size(out[1]) == (160, 320 + 28)  # full size plus the time strip
    assert 0.7 in tools.shown
    with pytest.raises(ValueError, match="between 0 and 3.0"):
        tools.grab(3.5)


def test_with_a_default_set_look_shows_it_and_all_frames_adds_every_other_key_frame(tmp_path):
    clip = make_clip(tmp_path / "clip.mp4")
    video = Video(id="v1", storage_key="videos/v1/source.mp4", filename="clip.mp4", duration=3.0, fps=10)
    frames = [FrameRef(video_id="v1", t=i / 10, kind=FrameKind.settled) for i in range(0, 30, 3)]
    tools = FrameTools(FakeObjectStore(), video, lambda: clip, frames, FLOOR, default=[0.9, 0.0, 0.45])
    assert tools.look(0, 1.0)[0]["text"].startswith("3 key frames from 0:00.0")
    assert tools.shown == {0.0, 0.45, 0.9}  # 0.45 is no key frame (a sample after a change): shown all the same
    assert tools.look(0, 1.0, all_frames=True)[0]["text"].startswith("5 key frames from 0:00.0")
    assert tools.ref(0.45).kind == FrameKind.grab
    assert len(tools.default_frames) == 3 and len(tools.other_frames) == 8


def test_only_look_takes_a_resolution():
    assert "resolution" in look_tool(FLOOR)["input_schema"]["properties"]
    assert look_tool(FLOOR)["strict"] is True


def test_look_takes_all_frames_only_when_there_is_a_default_set():
    assert "all_frames" not in look_tool(FLOOR)["input_schema"]["properties"]
    tool = look_tool(FLOOR, all_frames=True)
    assert tool["input_schema"]["properties"]["all_frames"]["type"] == "boolean"
    assert "all_frames" not in tool["input_schema"]["required"] and "all_frames" in tool["description"]


def test_a_time_refers_to_its_key_frame_or_else_to_a_grab(tools):
    assert tools.ref(0.3) == FrameRef(video_id="v1", t=0.3, kind=FrameKind.settled)
    assert tools.ref(0.302).kind == FrameKind.settled  # rounded to 0.01 s
    assert tools.ref(0.74) == FrameRef(video_id="v1", t=0.74, kind=FrameKind.grab)


def test_the_metadata_names_the_file_and_the_videos_properties():
    video = Video(
        id="v1",
        storage_key="k",
        filename="Pixel Flow Day 1.mp4",
        duration=3950.7,
        fps=27.6056,
        width=592,
        height=1280,
        codec="h264",
    )
    assert (
        metadata(video) == "The video: file 'Pixel Flow Day 1.mp4', 65:50.7 long, 592x1280 px, 27.61 fps, codec h264."
    )
