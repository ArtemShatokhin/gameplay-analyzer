"""Heatmap frames grouped into bursts, and bursts joined into segments. No model calls here.

Inside one screen the heatmap marks every step of an animation (a popup popping in, stars landing), a fraction of a
second apart, while separate events are usually seconds apart: the player reads or decides in between. So consecutive
heatmap frames of one first-pass section form a burst until a pause. The pause is not a chosen number: per section type
it is Otsu's cut on the log of the gaps between consecutive heatmap frames of one section, measured peak to peak."""

from dataclasses import dataclass

import numpy as np
from skimage.filters import threshold_otsu

TOOLTIP, NOTHING_NEW = "tooltip", "nothing_new"


@dataclass
class Burst:
    frames: list[float]  # its heatmap frames, in time order
    start: float  # where its first frame's run starts
    end: float  # where its last frame's run ends
    section: int  # index of its first-pass section
    section_type: str
    kind: str = ""  # what the model named it; NOTHING_NEW leaves it out of the segments


def _gap(a: float, b: float) -> float:
    # to the millisecond, well under one video frame (33-36 ms): only removes float noise such as 0.2 vs 0.2000001
    return round(b - a, 3)


def _sorted(times: list[float], sections: list[int], types: list[str]) -> list[tuple[float, int, str]]:
    return sorted(zip(times, sections, types, strict=True), key=lambda x: x[0])


def pause_cuts(times: list[float], sections: list[int], types: list[str]) -> dict[str, float]:
    """Per section type: Otsu's cut (in seconds) on log10 of the gaps between consecutive heatmap frames of one
    section; 0.0 when the type has fewer than two distinct gaps, so nothing of that type is grouped."""
    rows = _sorted(times, sections, types)
    gaps: dict[str, list[float]] = {}
    for (t0, s0, _), (t1, s1, ty) in zip(rows, rows[1:], strict=False):
        if s1 == s0:
            gaps.setdefault(ty, []).append(_gap(t0, t1))
    cuts = {}
    for ty in set(types):
        g = np.log10(np.array(gaps.get(ty, []), float))
        cuts[ty] = float(10 ** threshold_otsu(g)) if len(np.unique(g)) > 1 else 0.0
    return cuts


def bursts(times: list[float], sections: list[int], types: list[str], cuts: dict[str, float]) -> list[list[float]]:
    """Lists of times: a burst ends where the section changes or the gap to the next frame is longer than the type's
    cut."""
    out: list[list[float]] = []
    prev: tuple[float, int, str] | None = None
    for t, s, ty in _sorted(times, sections, types):
        if prev is not None and s == prev[1] and _gap(prev[0], t) <= cuts.get(ty, 0.0):
            out[-1].append(t)
        else:
            out.append([t])
        prev = (t, s, ty)
    return out


def make_bursts(
    groups: list[list[float]], runs: dict[float, tuple[float, float]], sections: list[int], types: list[str]
) -> list[Burst]:
    """One Burst per group of heatmap frames: from its first frame's run start to its last frame's run end (runs:
    {frame time: (run start, run end)}), with its section and that section's type."""
    return [
        Burst(frames=list(g), start=runs[g[0]][0], end=runs[g[-1]][1], section=s, section_type=ty)
        for g, s, ty in zip(groups, sections, types, strict=True)
    ]


def context_times(start: float, end: float, n: int, step: float) -> tuple[list[float], list[float]]:
    """(n sample times before start, n after end), step s apart."""
    return [round(start - step * k, 2) for k in range(n, 0, -1)], [round(end + step * k, 2) for k in range(1, n + 1)]


def sheet_times(burst: Burst, n: int, step: float) -> list[float]:
    """The times a burst's sheet shows: n samples before the burst, every heatmap frame, n samples after."""
    before, after = context_times(burst.start, burst.end, n, step)
    return sorted({round(t, 2) for t in before + burst.frames + after if t >= 0})


def merge_pairs(segs: list[Burst], window: float) -> list[tuple[int, int]]:
    """(i, j) of consecutive bursts that are not nothing_new, in one section, the second starting at most window s
    after the first ends (heatmap frame to heatmap frame)."""
    kept = [i for i, s in enumerate(segs) if s.kind != NOTHING_NEW]
    return [
        (i, j)
        for i, j in zip(kept, kept[1:], strict=False)
        if segs[i].section == segs[j].section and segs[j].frames[0] - segs[i].frames[-1] <= window
    ]


def merged(segs: list[Burst], same: dict[tuple[int, int], bool]) -> list[list[int]]:
    """The segments after the merge pass, as lists of burst indices: bursts judged one ({(i, j): True}) join in a
    chain; nothing_new bursts leave."""
    out: list[list[int]] = []
    prev = None
    for i, s in enumerate(segs):
        if s.kind == NOTHING_NEW:
            continue
        if prev is not None and same.get((prev, i)):
            out[-1].append(i)
        else:
            out.append([i])
        prev = i
    return out
