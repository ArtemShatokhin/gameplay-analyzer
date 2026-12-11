"""The heatmap's rule as functions over one recording's change maps: activity maps per section type, the event
trigger, and the lasting filter.

Arrays are per change-map row: row i is the change between 10/s samples i and i + 1, at the later one's time.
"""

from collections.abc import Mapping, Sequence

import numpy as np
from skimage.filters import threshold_otsu

from gameplay_core.models import Section
from gameplay_core.roles import SKIPPED_SECTIONS
from gameplay_core.sections import section_indices
from gameplay_media.changes import pixel_change

NOISE = 5  # 4 is the lowest level that keeps all known events on Pixel Flow and Clash of Clans; 5 adds one level of
#            margin. 0 left busy screens with no still zone.
SKIP = (*SKIPPED_SECTIONS, "")  # no map and no frames; "" is a sample before the first section, which has no type

type Zones = dict[str, np.ndarray]


def starts(types: np.ndarray) -> np.ndarray:
    """True where a visit (a run of one section type) starts."""
    return np.r_[True, types[1:] != types[:-1]]


def visits(types: np.ndarray, key: np.ndarray | None = None) -> dict[str, int]:
    """{section type: number of visits}. With key (scene-cut samples), a visit also starts at every one of them: one
    visit per scene."""
    begin = starts(types) if key is None else starts(types) | np.asarray(key, bool)
    out: dict[str, int] = {}
    for t in types[begin]:
        out[str(t)] = out.get(str(t), 0) + 1
    return out


def occurrences(D: np.ndarray, key: np.ndarray, types: np.ndarray, noise: int = NOISE) -> Zones:
    """{section type: per-pixel count of separate changes above noise}: the starts of runs of changed samples, reset
    at each visit, key samples left out. D is (samples, H, W)."""
    occ = {str(t): np.zeros(D.shape[1:], np.int32) for t in set(types)}
    prev = np.zeros(D.shape[1:], bool)
    for i, new in enumerate(starts(types)):
        ch = np.asarray(D[i]) > noise
        if new:
            prev[:] = False
        if not key[i]:
            occ[str(types[i])][ch & ~prev] += 1
        prev = ch
    return occ


def static_zones(occ: Zones, n_visits: Mapping[str, int]) -> Zones:
    """{section type: pixels that change less than once per visit}."""
    return {t: occ[t] < n_visits[t] for t in occ}


def still_zones(D: np.ndarray, key: np.ndarray, start: np.ndarray, types: np.ndarray, noise: int = NOISE) -> Zones:
    """Each section type's still zone, visits counted per scene (`start`); the types in SKIP get none."""
    zones = static_zones(occurrences(D, key, types, noise), visits(types, start))
    return {t: z for t, z in zones.items() if t not in SKIP}


def signal(D: np.ndarray, static: Zones, types: np.ndarray, noise: int = NOISE) -> np.ndarray:
    """Changed still-zone pixels per sample; 0 for a type with no zone (a skipped type)."""
    return np.array(
        [int(((np.asarray(D[i]) > noise) & static[t]).sum()) if t in static else 0 for i, t in enumerate(types)]
    )


def above(sig: np.ndarray, cut: np.ndarray, key: np.ndarray) -> np.ndarray:
    """Samples whose signal is above their type's cut, outside key samples: the runs of the trigger."""
    return (sig > cut) & ~key


def trigger(sig: np.ndarray, types: np.ndarray, key: np.ndarray) -> tuple[np.ndarray, dict[str, float]]:
    """(extra key frames as a bool array, {section type: cut}). The cut is Otsu's method on log10 of the type's
    non-zero signals, 0 with 2 or fewer of them. A run is consecutive samples above their type's cut, outside key
    samples; each keeps its sample with the largest signal, the earliest on a tie (a run's first sample is often
    before a tooltip is drawn)."""
    cut, cuts = np.zeros(len(sig)), {}
    for t in set(types):
        m = ~key & (types == t) & (sig > 0)
        cuts[str(t)] = float(10 ** threshold_otsu(np.log10(sig[m]))) if m.sum() > 2 else 0.0
        cut[types == t] = cuts[str(t)]
    on = above(sig, cut, key)
    new = on & ~np.r_[False, on[:-1]]
    idx = np.flatnonzero(on)
    run = np.cumsum(new)[idx]
    order = np.lexsort((-sig[idx], run))  # by run, then largest signal; stable, so ties keep time order
    ev = np.zeros(len(sig), bool)
    if len(idx):
        ev[idx[order[np.r_[True, run[order][1:] != run[order][:-1]]]]] = True
    return ev, cuts


def section_types(sections: Sequence[Section], t: np.ndarray) -> np.ndarray:
    """The section type at each sample time, "" before the first section."""
    names = [s.type for s in sorted(sections, key=lambda s: s.start)] + [""]  # index -1 reads ""
    return np.array([names[i] for i in section_indices(sections, np.asarray(t).tolist())], dtype=str)


def keys_from(
    t: np.ndarray, key_sample_t: Sequence[float], key_cut_t: Sequence[float]
) -> tuple[np.ndarray, np.ndarray]:
    """(key, start) on the 10/s timeline t from the 2/s pass (the first pass names the 2/s key frames, the heatmap reads
    10/s maps). A scene cut there at k means the screen changed after that pass's previous sample p, so every sample
    here with p < t <= k is part of the change (key); the scene starts at the last of them (start). Times are compared
    at 0.01 s."""
    t, other_t = np.round(np.asarray(t, float), 2), np.round(np.asarray(key_sample_t, float), 2)
    key, start = np.zeros(len(t), bool), np.zeros(len(t), bool)
    for k in np.round(np.asarray(key_cut_t, float), 2):
        j = np.searchsorted(other_t, k)
        p = other_t[j - 1] if j > 0 else -np.inf
        lo, hi = np.searchsorted(t, p, side="right"), np.searchsorted(t, k, side="right")
        if hi > lo:
            key[lo:hi], start[hi - 1] = True, True
    return key, start


def runs_of(on: np.ndarray) -> list[tuple[int, int]]:
    """(start, end) of each run of consecutive True samples."""
    out = []
    for s in np.flatnonzero(on & ~np.r_[False, on[:-1]]):
        e = s
        while e + 1 < len(on) and on[e + 1]:
            e += 1
        out.append((int(s), int(e)))
    return out


def images_needed(on: np.ndarray) -> set[int]:
    """The 10/s samples the lasting filter compares: the one before each run and the one after it, indexed as sample k
    for row k. The sample just before row s's change would be s; the filter uses s - 1, the indexing it was measured
    with."""
    return {s - 1 for s, _ in runs_of(on) if s > 0} | {e + 1 for _, e in runs_of(on) if e + 1 < len(on)}


def lasting(before: np.ndarray, after: np.ndarray, still: np.ndarray, noise: int, cut: float) -> bool:
    """True when the still zone differs between two screens by more than the cut (pixels above the noise level)."""
    return int(((pixel_change(before, after) > noise) & still).sum()) > cut


def keep_lasting(
    ev: np.ndarray,
    on: np.ndarray,
    types: np.ndarray,
    images: Mapping[int, np.ndarray],
    static: Zones,
    cuts: Mapping[str, float],
    noise: int = NOISE,
) -> np.ndarray:
    """ev keeping only the peaks of runs whose change lasts: a passing pig leaves the screen as it was, a tooltip stays.
    `images` holds the small HSV images of images_needed(on). A run at either end of the recording cannot be judged and
    is kept."""
    kept = ev.copy()
    for s, e in runs_of(on):
        if s > 0 and e + 1 < len(on):
            t = str(types[s])
            if not lasting(images[s - 1], images[e + 1], static[t], noise, cuts[t]):
                kept[s : e + 1] = False
    return kept
