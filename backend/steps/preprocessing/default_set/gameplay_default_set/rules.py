"""The default set's rules. No model calls.

Return trip: scenes a+1 .. b-1 inside one section, where b is the first later scene (b >= a + 2) whose settled frame is
within the scene-cut score of scene a's settled frame: the game left a screen and came back to it (map, popup, map; map,
shop scrolled, map). No new number: "came back" is sampling's own "no cut". Only the innermost trips are kept: in a hub
game a popup that shows again minutes later would otherwise make one long trip of all the play in between. A shared home
is a scene one kept trip comes back to and the next leaves from (the village between two popups); a trip never keeps the
screen it returns to, so the home's frames are kept too."""

import bisect
from collections.abc import Iterable, Sequence

import numpy as np

from gameplay_media.changes import SCENE_CUT, change

type Trip = tuple[int, int]


def return_trips(settled: Sequence[np.ndarray], sections: Sequence[int], threshold: float = SCENE_CUT) -> list[Trip]:
    """(a, b) for every scene a whose screen comes back: b is the first scene from a + 2 on, in a's section, whose
    settled frame is within threshold of a's settled frame."""
    found = []
    for a in range(len(settled)):
        for b in range(a + 2, len(settled)):
            if sections[b] != sections[a]:
                break
            if change(settled[a].astype(np.int16), settled[b].astype(np.int16)) <= threshold:
                found.append((a, b))
                break
    return found


def innermost(trips: list[Trip]) -> list[Trip]:
    """The trips that contain no other trip."""
    return [t for t in trips if not any(u != t and t[0] <= u[0] and u[1] <= t[1] for u in trips)]


def kept_trips(trips: list[Trip], scene_types: Sequence[str], skip: Iterable[str]) -> list[Trip]:
    """The innermost trips outside sections of a skipped type (a trip stays inside one section)."""
    skip = set(skip)
    return innermost([(a, b) for a, b in trips if scene_types[a] not in skip])


def shared_homes(trips: list[Trip]) -> set[int]:
    """Scenes that one trip comes back to (its b) and another trip leaves from (its a)."""
    return {b for _, b in trips} & {a for a, _ in trips}


def trip_frames(first_t: Sequence[float], last_t: Sequence[float], trips: list[Trip]) -> set[float]:
    """The first frame after leaving and the settled frame before coming back."""
    return {first_t[a + 1] for a, _ in trips} | {last_t[b - 1] for _, b in trips}


def home_frames(first_t: Sequence[float], last_t: Sequence[float], homes: set[int]) -> set[float]:
    """Each home scene's first and settled frame."""
    return {first_t[h] for h in homes} | {last_t[h] for h in homes}


def section_edges(times: Sequence[float], sections: Sequence[int]) -> set[float]:
    """Each section's first and last of these key frame times."""
    edges: dict[int, list[float]] = {}
    for t, s in zip(times, sections, strict=True):
        edges.setdefault(s, []).append(t)
    return {x for ts in edges.values() for x in (min(ts), max(ts))}


def after_burst_times(burst_ends: Iterable[float], samples: Sequence[float]) -> set[float]:
    """The first key sample after each named burst ends: a burst's heatmap frames catch a change starting (a speech
    bubble still empty, its text typing in); the sample after it shows it settled. On Monopoly GO it shows 14 of the 16
    guide lines the agent could not read."""
    out = set()
    for end in burst_ends:
        k = bisect.bisect_right(samples, end + 1e-6)
        if k < len(samples):
            out.add(samples[k])
    return out


def uncovered_starts(
    first_t: Sequence[float], last_t: Sequence[float], types: Sequence[str], covered: set[float], skip: Iterable[str]
) -> list[float]:
    """The first frame of each scene that no covered time falls in (from its first frame to the next scene's first;
    the last scene to its end), outside the section types in skip: a whole screen inside a section, such as the 6:47
    Offers panel in Clash of Clans, which the heatmap only ever covered by chance."""
    skip, cov = set(skip), sorted({round(t, 2) for t in covered})
    out = []
    for i, (a, ty) in enumerate(zip(first_t, types, strict=True)):
        if ty in skip:
            continue
        last = i + 1 == len(first_t)
        lo = bisect.bisect_left(cov, a)
        if last:
            inside = lo < len(cov) and cov[lo] <= last_t[-1]
        else:
            inside = lo < len(cov) and cov[lo] < first_t[i + 1]
        if not inside:
            out.append(a)
    return out


def with_reasons(parts: dict[str, set[float]]) -> list[tuple[float, list[str]]]:
    """Every time of every part (to 0.01 s, as the samples are written), in time order, with the parts it is in."""
    reasons: dict[float, list[str]] = {}
    for name, times in parts.items():
        for t in sorted({round(x, 2) for x in times}):
            reasons.setdefault(t, []).append(name)
    return sorted(reasons.items())
