import pytest

from gameplay_media.testing import make_clip


@pytest.fixture(scope="session")
def clip(tmp_path_factory):
    return make_clip(tmp_path_factory.mktemp("media") / "clip.mp4")  # 10 fps, 30 frames, 160x320
