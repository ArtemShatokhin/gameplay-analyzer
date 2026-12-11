"""The heatmap's maps, trigger and lasting filter."""

import numpy as np

from gameplay_core.models import Section, SectionSource
from gameplay_heatmap.events import (
    keep_lasting,
    keys_from,
    lasting,
    occurrences,
    runs_of,
    section_types,
    signal,
    static_zones,
    still_zones,
    trigger,
    visits,
)

F, T = False, True


def px(*values):
    """Per-pixel changes of a one-pixel frame, one value per sample."""
    return np.array(values, np.uint8).reshape(-1, 1, 1)


def img(*h):
    """A 1 x len(h) small HSV image whose three channels all hold h."""
    return np.repeat(np.array(h, np.int16).reshape(1, -1, 1), 3, axis=2)


def test_consecutive_changes_count_once():
    occ = occurrences(px(0, 9, 9, 0, 9), np.zeros(5, bool), np.array(["map"] * 5), noise=5)
    assert occ["map"].item() == 2


def test_key_samples_are_not_counted():
    occ = occurrences(px(0, 9, 0, 9), np.array([F, T, F, F]), np.array(["map"] * 4), noise=5)
    assert occ["map"].item() == 1


def test_a_new_visit_starts_a_new_occurrence():
    occ = occurrences(px(0, 9, 9), np.zeros(3, bool), np.array(["map", "map", "shop"]), noise=5)
    assert occ["map"].item() == 1 and occ["shop"].item() == 1


def test_changes_at_or_below_the_noise_level_do_not_count():
    occ = occurrences(px(0, 5, 0, 6), np.zeros(4, bool), np.array(["map"] * 4), noise=5)
    assert occ["map"].item() == 1


def test_static_zone_is_pixels_changing_less_than_once_per_visit():
    D = np.zeros((6, 1, 2), np.uint8)
    D[1] = [9, 9]  # visit 1 (map): both pixels change
    D[4] = [9, 0]  # visit 2 (map, after a shop visit): only pixel 0 changes
    types = np.array(["map", "map", "shop", "map", "map", "map"])
    zones = static_zones(occurrences(D, np.zeros(6, bool), types, noise=5), visits(types))
    assert zones["map"].tolist() == [[False, True]]


def test_visits_count_runs_of_a_type():
    assert visits(np.array(["map", "map", "shop", "map"])) == {"map": 2, "shop": 1}


def test_visits_can_also_start_at_every_key_sample():
    types = np.array(["map", "map", "map", "shop", "map"])
    assert visits(types, np.array([F, F, T, F, F])) == {"map": 3, "shop": 1}


def test_still_zones_count_visits_per_stretch_and_leave_ads_and_untyped_samples_out():
    D = np.zeros((6, 1, 1), np.uint8)
    D[1] = 9  # the pixel changes once in the map's first stretch of two
    types = np.array(["", "map", "map", "map", "ad", "ad"])
    zones = still_zones(D, np.zeros(6, bool), np.array([F, F, F, T, F, F]), types, noise=5)
    assert set(zones) == {"map"} and zones["map"].tolist() == [[True]]  # 1 change in 2 stretches: still


def test_signal_counts_changed_static_pixels():
    D = np.array([[[0, 9, 9]], [[9, 9, 0]]], np.uint8)
    static = {"map": np.array([[False, True, True]])}
    assert signal(D, static, np.array(["map", "map"]), noise=5).tolist() == [2, 1]


def test_signal_is_zero_for_a_type_without_a_static_zone():
    D = np.array([[[9, 9]], [[9, 9]]], np.uint8)
    assert signal(D, {"map": np.array([[True, True]])}, np.array(["ad", "map"]), noise=5).tolist() == [0, 2]


def test_trigger_keeps_the_peak_of_a_run_above_the_cut():
    sig = np.array([1, 1, 1, 1, 40, 60, 1, 1], float)
    events, cuts = trigger(sig, np.array(["map"] * 8), np.zeros(8, bool))
    assert np.flatnonzero(events).tolist() == [5]
    assert 1 < cuts["map"] < 40


def test_trigger_keeps_the_first_of_equal_peaks():
    sig = np.array([1, 1, 1, 1, 40, 40, 1, 1], float)
    events, _ = trigger(sig, np.array(["map"] * 8), np.zeros(8, bool))
    assert np.flatnonzero(events).tolist() == [4]


def test_trigger_keeps_one_frame_per_run():
    sig = np.array([1, 1, 40, 1, 1, 50, 70, 1, 1, 1], float)
    events, _ = trigger(sig, np.array(["map"] * 10), np.zeros(10, bool))
    assert np.flatnonzero(events).tolist() == [2, 6]


def test_trigger_skips_key_samples():
    key = np.zeros(8, bool)
    key[4] = True
    events, _ = trigger(np.array([1, 1, 1, 1, 40, 1, 1, 1], float), np.array(["map"] * 8), key)
    assert not events.any()


def test_section_types_give_each_sample_its_section_type():
    s = [Section(video_id="v1", start=a, end=b, type=ty, source=SectionSource.first_pass) for a, b, ty in
         [(0.0, 12.5, "menu"), (12.5, 30.0, "gameplay")]]  # fmt: skip
    assert section_types(s, np.array([0.0, 5.0, 12.5, 20.0])).tolist() == ["menu", "menu", "gameplay", "gameplay"]


def test_a_sample_before_the_first_section_gets_no_type():
    # its section index is -1, which must read "" and not the last section's type
    s = [Section(video_id="v1", start=2.0, end=9.0, type="menu", source=SectionSource.first_pass)]
    assert section_types(s, np.array([1.0, 2.0])).tolist() == ["", "menu"]


def test_key_samples_from_the_2_per_second_pass_cover_the_change_since_its_previous_sample():
    t = np.round(np.arange(0, 2.01, 0.1), 2)  # 10 samples/s
    key, start = keys_from(t, [0.0, 0.5, 1.0, 1.5, 2.0], [0.0, 1.5])  # 2 samples/s with scene cuts at 0.0 and 1.5
    assert t[key].tolist() == [0.0, 1.1, 1.2, 1.3, 1.4, 1.5]
    assert t[start].tolist() == [0.0, 1.5]  # one stretch starts at each scene cut


def test_runs_of_gives_start_and_end_of_each_run():
    assert runs_of(np.array([F, T, T, F, T])) == [(1, 2), (4, 4)]


def test_lasting_counts_still_pixels_changed_above_the_noise_level_against_the_cut():
    still = np.ones((1, 3), bool)
    assert lasting(img(0, 0, 0), img(9, 9, 5), still, noise=5, cut=1)  # 2 pixels above 5, 2 > 1
    assert not lasting(img(0, 0, 0), img(9, 9, 5), still, noise=5, cut=2)  # 2 is not above 2


def test_lasting_ignores_routine_pixels():
    assert not lasting(img(0, 0), img(9, 9), np.array([[True, False]]), noise=5, cut=1)


def test_keep_lasting_drops_the_peak_of_a_run_whose_change_goes_away():
    # run 1 (samples 1-2): something passes and leaves; run 2 (sample 4): something appears and stays
    on, ev = np.array([F, T, T, F, T, F]), np.array([F, T, F, F, T, F])
    images = {0: img(0), 3: img(0), 5: img(9)}
    kept = keep_lasting(ev, on, np.array(["map"] * 6), images, {"map": np.ones((1, 1), bool)}, {"map": 0.0}, noise=5)
    assert kept.tolist() == [F, F, F, F, T, F]


def test_keep_lasting_keeps_runs_it_cannot_judge_at_the_ends_of_the_recording():
    on = ev = np.array([T, F, T])
    kept = keep_lasting(ev, on, np.array(["map"] * 3), {1: img(0)}, {"map": np.ones((1, 1), bool)}, {"map": 0.0}, 5)
    assert kept.tolist() == [T, F, T]
