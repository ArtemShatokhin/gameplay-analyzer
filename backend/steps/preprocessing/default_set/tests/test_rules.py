"""The default set's rules."""

import numpy as np

from gameplay_default_set.rules import (
    after_burst_times,
    home_frames,
    innermost,
    kept_trips,
    return_trips,
    section_edges,
    shared_homes,
    trip_frames,
    uncovered_starts,
    with_reasons,
)


def flat(v):
    """A flat small HSV frame at one level; the score between two of them is the level difference."""
    return np.full((2, 2, 3), v, np.int16)


def trips(levels, sections=None):
    return return_trips([flat(v) for v in levels], sections or [0] * len(levels))


def test_popup_between_two_visits_of_one_screen_is_a_trip():
    assert trips([0, 100, 5]) == [(0, 2)]  # map, popup, map with a counter changed (5 < 27)


def test_several_stretches_away_are_one_trip():
    assert trips([0, 100, 150, 200, 0]) == [(0, 4)]  # map, shop scrolled three times, map


def test_no_return_no_trip():
    assert trips([0, 100, 150, 200]) == []  # scrolling on and on, as in an ad


def test_neighbouring_similar_stretches_are_not_a_trip():
    assert trips([0, 10]) == []  # nothing in between


def test_a_trip_ends_at_the_first_return():
    assert trips([0, 100, 0, 100, 0]) == [(0, 2), (1, 3), (2, 4)]


def test_nested_trips_are_all_found():
    assert trips([0, 100, 200, 100, 0]) == [(0, 4), (1, 3)]  # map, profile, popup, profile, map


def test_a_trip_stays_inside_one_section():
    assert trips([0, 100, 0], sections=[0, 0, 1]) == []


def test_unsigned_images_are_compared_without_wrapping_around():
    # sampling stores the settled screens as uint8; 5 - 200 must not wrap to 61
    a, b, c = (np.full((2, 2, 3), v, np.uint8) for v in (200, 5, 200))
    assert return_trips([a, b, c], [0, 0, 0]) == [(0, 2)]
    assert return_trips([a, b], [0, 0]) == []


def test_trip_frames_are_the_first_frame_after_leaving_and_the_last_before_returning():
    assert trip_frames([0.0, 1.0, 3.0, 5.0], [0.5, 2.5, 4.5, 6.0], [(0, 3)]) == {1.0, 4.5}


def test_innermost_drops_a_trip_that_contains_another():
    assert innermost([(0, 4), (1, 3), (5, 7)]) == [(1, 3), (5, 7)]  # 0..4: popup, village .. popup again


def test_innermost_keeps_trips_that_only_share_an_end():
    assert innermost([(0, 2), (2, 4)]) == [(0, 2), (2, 4)]  # village, popup, village, popup, village


def test_kept_trips_are_the_innermost_outside_skipped_sections():
    types = ["menu", "menu", "menu", "ad", "ad", "ad"]
    assert kept_trips([(0, 2), (3, 5)], types, skip=("ad",)) == [(0, 2)]


def test_a_shared_home_is_come_back_to_by_one_trip_and_left_by_the_next():
    assert shared_homes([(0, 2), (2, 4), (5, 7)]) == {2}  # popup, VILLAGE, popup; 5..7 starts elsewhere


def test_home_frames_are_the_home_stretch_first_and_settled_frames():
    assert home_frames([0.0, 1.0, 3.0], [0.5, 2.5, 4.5], {1}) == {1.0, 2.5}


def test_section_edges_are_each_sections_first_and_last_key_frame():
    assert section_edges([0.0, 1.0, 2.0, 10.0, 11.0], [0, 0, 0, 1, 1]) == {0.0, 2.0, 10.0, 11.0}


def test_a_named_burst_gets_the_first_key_sample_after_it_ends():
    assert after_burst_times([10.2, 11.0], [9.5, 10.0, 10.5, 11.0, 11.5]) == {10.5, 11.5}


def test_bursts_sharing_the_sample_after_them_give_one_frame_and_the_last_burst_may_have_none():
    assert after_burst_times([10.1, 10.3, 12.0], [10.0, 10.5, 11.0]) == {10.5}


def test_a_scene_with_no_default_frame_gets_its_first_frame():
    # the 6:47 Offers panel was a whole scene with no frame in the default set
    first, last = [0.0, 2.0, 5.0], [1.5, 4.5, 9.0]
    assert uncovered_starts(first, last, ["menu"] * 3, {0.0, 9.0}, ()) == [2.0]


def test_a_frame_between_two_scenes_counts_for_the_one_before():
    assert uncovered_starts([0.0, 2.0], [1.0, 3.0], ["menu", "menu"], {1.5}, ()) == [2.0]


def test_the_last_scene_counts_frames_up_to_its_end():
    assert uncovered_starts([0.0, 2.0], [1.0, 3.0], ["menu", "menu"], {0.0, 3.0}, ()) == []


def test_scenes_in_skipped_sections_get_nothing():
    # ads are skipped as the heatmap skips them
    assert uncovered_starts([0.0, 2.0, 5.0], [1.5, 4.5, 9.0], ["menu", "ad", "menu"], set(), ("ad",)) == [0.0, 5.0]


def test_each_time_keeps_every_reason_it_is_in_the_set_for():
    got = with_reasons({"a": {1.0, 2.0000001}, "b": {2.0}})
    assert got == [(1.0, ["a"]), (2.0, ["a", "b"])]
