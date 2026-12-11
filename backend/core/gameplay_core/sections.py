"""Which first-pass section a time falls in, for the preprocessing steps that work per section."""

from bisect import bisect_right
from collections.abc import Iterable, Sequence

from gameplay_core.models import Section

# a time within this of a section's start belongs to that section: times are written to 0.01 s, so this only absorbs
# float noise
TOLERANCE = 1e-6


def section_indices(sections: Sequence[Section], times: Iterable[float]) -> list[int]:
    """The index (in time order) of the section each time falls in; -1 before the first section."""
    starts = sorted(s.start for s in sections)
    return [bisect_right(starts, t + TOLERANCE) - 1 for t in times]
