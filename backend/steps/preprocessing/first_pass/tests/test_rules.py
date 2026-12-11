"""The first pass's deterministic rules."""

from gameplay_core.models import FrameKind, FrameRef, SectionSource, Video
from gameplay_first_pass.rules import AD_MIN_SECONDS, join_ads, scene_starts, sections, short_ads_to_neighbours


def test_join_ads_makes_blank_and_system_screens_between_two_ads_part_of_the_ad():
    assert join_ads(["ad", "loading", "system", "ad", "loading", "menu"]) == ["ad", "ad", "ad", "ad", "loading", "menu"]


def test_join_ads_makes_a_gap_between_two_ads_without_a_menu_part_of_the_ad():
    # a playable ad or a dimmed end card named gameplay, then store pages named loading
    assert join_ads(["ad", "gameplay", "loading", "gameplay", "ad"]) == ["ad"] * 5


def test_join_ads_keeps_gaps_that_go_back_to_the_menu_and_screens_outside_ads():
    assert join_ads(["ad", "loading", "menu", "gameplay", "loading", "ad"]) == [
        "ad", "loading", "menu", "gameplay", "loading", "ad"]  # fmt: skip
    assert join_ads(["gameplay", "ad", "gameplay", "loading"]) == ["gameplay", "ad", "gameplay", "loading"]


def test_the_shortest_ad_is_artemiis_25_seconds():
    assert AD_MIN_SECONDS == 25.0


def test_an_ad_section_shorter_than_the_minimum_takes_the_type_of_the_section_before_it():
    types = ["gameplay", "gameplay", "ad", "menu"]
    times = [0.0, 5.0, 10.0, 12.0]
    assert short_ads_to_neighbours(types, times, end=60.0) == ["gameplay", "gameplay", "gameplay", "menu"]


def test_an_ad_section_of_the_minimum_or_longer_stays_an_ad():
    types = ["menu", "ad", "ad", "loading"]
    times = [0.0, 10.0, 20.0, 35.0]
    assert short_ads_to_neighbours(types, times, end=60.0) == types


def test_the_length_runs_from_the_first_ad_frame_to_the_next_sections_first_frame_and_the_last_to_the_end():
    # 30 s to the next section: an ad; the last section runs to the end of the recording, 10 s: not an ad
    types = ["menu", "ad", "gameplay", "ad"]
    times = [0.0, 10.0, 40.0, 50.0]
    assert short_ads_to_neighbours(types, times, end=60.0) == ["menu", "ad", "gameplay", "gameplay"]


def test_a_short_ad_at_the_start_takes_the_type_of_the_section_after_it():
    types, times = ["ad", "loading", "menu"], [0.0, 3.0, 8.0]
    assert short_ads_to_neighbours(types, times, end=60.0) == ["loading", "loading", "menu"]


def test_two_short_ads_in_a_row_of_sections_both_take_the_type_before_them():
    types = ["gameplay", "ad", "loading", "ad", "menu"]
    times = [0.0, 10.0, 12.0, 13.0, 15.0]
    assert short_ads_to_neighbours(types, times, end=60.0) == ["gameplay", "gameplay", "loading", "loading", "menu"]


def test_a_recording_that_is_one_short_ad_stays_as_it_is():
    assert short_ads_to_neighbours(["ad", "ad"], [0.0, 5.0], end=10.0) == ["ad", "ad"]


def f(t, kind):
    return FrameRef(video_id="v1", t=t, kind=kind)


def test_each_scene_is_named_by_its_first_frame_or_by_its_only_frame():
    first, settled = FrameKind.first, FrameKind.settled
    frames = [f(0.0, first), f(4.5, settled), f(5.0, settled), f(6.0, first), f(9.5, settled), f(10.0, settled)]
    # sampling keeps a first frame only for a scene longer than one sample, so a settled frame after a settled frame
    # is a scene of its own, at its start
    assert [x.t for x in scene_starts(frames)] == [0.0, 5.0, 6.0, 10.0]


def test_sections_run_from_one_change_of_type_to_the_next_and_the_last_to_the_end_of_the_video():
    video = Video(id="v1", storage_key="k", filename="a.mp4", duration=90.0)
    out = sections(video, [(0.0, "menu"), (10.0, "gameplay"), (15.0, "gameplay"), (20.0, "ad"), (70.0, "menu")])
    assert [(s.start, s.end, s.type) for s in out] == [
        (0.0, 10.0, "menu"), (10.0, 20.0, "gameplay"), (20.0, 70.0, "ad"), (70.0, 90.0, "menu")]  # fmt: skip
    assert {s.source for s in out} == {SectionSource.first_pass}
