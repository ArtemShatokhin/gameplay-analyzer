"""Bursts, sheets and the merge pass."""

import pytest

from gameplay_segments.bursts import (
    NOTHING_NEW,
    Burst,
    bursts,
    context_times,
    make_bursts,
    merge_pairs,
    merged,
    pause_cuts,
    sheet_times,
)


def test_bursts_split_at_a_gap_longer_than_the_cut():
    assert bursts([1.0, 1.2, 1.4, 5.0, 5.3], [0] * 5, ["menu"] * 5, {"menu": 1.0}) == [[1.0, 1.2, 1.4], [5.0, 5.3]]


def test_bursts_split_where_the_section_changes():
    assert bursts([1.0, 1.2], [0, 1], ["menu", "menu"], {"menu": 1.0}) == [[1.0], [1.2]]


def test_each_type_uses_its_own_cut():
    got = bursts(
        [1.0, 2.0, 10.0, 11.0], [0, 0, 1, 1], ["menu", "menu", "gameplay", "gameplay"], {"menu": 1.5, "gameplay": 0.5}
    )
    assert got == [[1.0, 2.0], [10.0], [11.0]]


def test_bursts_sort_their_input():
    assert bursts([5.0, 1.0, 1.2], [0] * 3, ["menu"] * 3, {"menu": 1.0}) == [[1.0, 1.2], [5.0]]


def test_pause_cut_falls_between_short_and_long_gaps():
    times = [0.0, 0.2, 0.4, 5.0, 5.2, 5.4, 10.0, 10.2, 10.4]
    cut = pause_cuts(times, [0] * 9, ["menu"] * 9)["menu"]
    assert 0.2 < cut < 4.6


def test_gaps_across_sections_are_not_used():
    times = [0.0, 0.2, 0.4, 100.0, 100.2, 100.4]
    assert pause_cuts(times, [0, 0, 0, 1, 1, 1], ["menu"] * 6)["menu"] == 0.0  # one distinct gap (0.2): no cut


@pytest.mark.parametrize("times", [[1.0], [1.0, 2.0], [1.0, 2.0, 3.0]])
def test_without_two_distinct_gaps_there_is_no_cut_and_nothing_is_grouped(times):
    n = len(times)
    cuts = pause_cuts(times, [0] * n, ["menu"] * n)
    assert cuts.get("menu", 0.0) == 0.0
    assert bursts(times, [0] * n, ["menu"] * n, cuts) == [[t] for t in times]


def test_context_is_n_samples_before_the_burst_starts_and_after_it_ends():
    assert context_times(10.0, 12.0, 2, 0.5) == ([9.0, 9.5], [12.5, 13.0])


def test_a_burst_spans_from_its_first_runs_start_to_its_last_runs_end():
    runs = {1.0: (0.8, 1.3), 2.0: (1.9, 2.4), 9.0: (9.0, 9.1)}
    got = make_bursts([[1.0, 2.0], [9.0]], runs, [3, 4], ["menu", "gameplay"])
    assert got == [
        Burst(frames=[1.0, 2.0], start=0.8, end=2.4, section=3, section_type="menu"),
        Burst(frames=[9.0], start=9.0, end=9.1, section=4, section_type="gameplay"),
    ]


def _burst(frames, section=0, kind="tutorial", start=None, end=None):
    start = frames[0] if start is None else start
    end = frames[-1] if end is None else end
    return Burst(frames=frames, start=start, end=end, section=section, section_type="menu", kind=kind)


def test_a_sheet_shows_the_context_before_every_heatmap_frame_and_the_context_after():
    assert sheet_times(_burst([2.0, 2.6, 3.0], start=1.8, end=3.4), 2, 0.5) == [0.8, 1.3, 2.0, 2.6, 3.0, 3.9, 4.4]


def test_a_sheet_never_starts_before_the_video():
    assert sheet_times(_burst([0.4], start=0.3, end=0.5), 2, 0.5) == [0.4, 1.0, 1.5]


def test_merge_pairs_are_consecutive_bursts_of_one_section_within_the_window():
    segs = [_burst([1.0, 2.0]), _burst([11.5]), _burst([30.0]), _burst([31.0], section=1)]
    assert merge_pairs(segs, 10.0) == [(0, 1)]  # 2.0 -> 11.5 is 9.5 s; 11.5 -> 30.0 too far; 30 -> 31 other section


def test_a_burst_with_nothing_new_is_skipped_so_its_neighbours_become_consecutive():
    segs = [_burst([1.0]), _burst([3.0], kind=NOTHING_NEW), _burst([6.0])]
    assert merge_pairs(segs, 10.0) == [(0, 2)]


def test_bursts_judged_one_are_joined_in_a_chain():
    segs = [_burst([1.0, 2.0]), _burst([5.0]), _burst([9.0], kind="dialog"), _burst([30.0])]
    assert merged(segs, {(0, 1): True, (1, 2): True}) == [[0, 1, 2], [3]]


def test_bursts_judged_two_stay_apart_and_nothing_new_leaves():
    segs = [_burst([1.0]), _burst([3.0], kind=NOTHING_NEW), _burst([5.0])]
    assert merged(segs, {(0, 2): False}) == [[0], [2]]
