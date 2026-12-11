"""The first pass's workflow rules around the model's answers (deterministic, so kept in code): which frame names a
scene, the ad rules, and the sections. The model decides what each screen is; nothing here corrects that from pixels."""

from collections.abc import Sequence

from gameplay_core.models import FrameKind, FrameRef, Section, SectionSource, Video

AD_MIN_SECONDS = 25.0  # ads usually last 30 or 60 s; Pixel Flow's shortest is 26.5 s


def scene_starts(frames: Sequence[FrameRef]) -> list[FrameRef]:
    """The frame at the start of each scene, the one the model names. Sampling keeps a first frame only for a scene
    longer than one sample, so a settled frame that does not follow its scene's first frame is a one-sample scene, named
    by that frame."""
    out, prev = [], None
    for fr in sorted((f for f in frames if f.kind in (FrameKind.first, FrameKind.settled)), key=lambda f: f.t):
        if fr.kind == FrameKind.first or prev != FrameKind.first:
            out.append(fr)
        prev = fr.kind
    return out


def join_ads(types: Sequence[str]) -> list[str]:
    """The section types with every gap between two ad sections that shows no menu turned into ad. After an ad the game
    returns the player to its own screens, so a gap without them is still the ad: a playable demo or a dimmed end card
    named gameplay, blank frames and store pages named loading or system. A real return to the game passes through the
    menu and stays (on Pixel Flow, every one of them). Not caught: an ad, a level resumed without the menu, then another
    ad; the level becomes ad."""
    out = list(types)
    last_ad = None
    for i, t in enumerate(out):
        if t == "ad":
            if last_ad is not None:
                out[last_ad + 1 : i] = ["ad"] * (i - last_ad - 1)
            last_ad = i
        elif t == "menu":
            last_ad = None
    return out


def short_ads_to_neighbours(
    types: Sequence[str], times: Sequence[float], end: float, min_s: float = AD_MIN_SECONDS
) -> list[str]:
    """The types with every ad section shorter than min_s (from its first key frame to the next section's first, the
    last one to `end`) given the type of the section before it, or after it at the start (on Monopoly GO the first
    pass called 52 sections ad and none was one). Applied after join_ads, so an ad's pieces count as one visit; a
    recording that is one short ad stays as it is."""
    runs: list[tuple[int, int]] = []  # (first, last) key frame of each run of one type
    k = 0
    while k < len(types):
        j = k
        while j + 1 < len(types) and types[j + 1] == types[k]:
            j += 1
        runs.append((k, j))
        k = j + 1
    kinds = [types[a] for a, _ in runs]
    for n, (a, b) in enumerate(runs):
        length = (times[b + 1] if b + 1 < len(times) else end) - times[a]
        if kinds[n] != "ad" or length >= min_s or len(runs) == 1:
            continue
        kinds[n] = kinds[n - 1] if n > 0 else next((x for x in kinds[n + 1 :] if x != "ad"), kinds[n])
    out = list(types)
    for kind, (a, b) in zip(kinds, runs, strict=True):
        out[a : b + 1] = [kind] * (b - a + 1)
    return out


def sections(video: Video, named: Sequence[tuple[float, str]]) -> list[Section]:
    """Sections from (start, type) in time order: one at each change of type, ending where the next starts and the
    last at the end of the video."""
    assert video.duration is not None
    starts = [(t, ty) for k, (t, ty) in enumerate(named) if k == 0 or named[k - 1][1] != ty]
    ends = [t for t, _ in starts[1:]] + [video.duration]
    return [
        Section(video_id=video.id, start=t, end=end, type=ty, source=SectionSource.first_pass)
        for (t, ty), end in zip(starts, ends, strict=True)
    ]
