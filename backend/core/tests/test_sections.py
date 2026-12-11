from gameplay_core.models import Section, SectionSource
from gameplay_core.sections import section_indices


def _sections(*starts: float) -> list[Section]:
    ends = [*starts[1:], 100.0]
    return [
        Section(video_id="v", start=s, end=e, type="menu", source=SectionSource.first_pass)
        for s, e in zip(starts, ends, strict=True)
    ]


def test_each_time_gets_the_index_of_the_section_it_falls_in():
    assert section_indices(_sections(0.0, 10.0, 20.0), [0.0, 9.99, 10.0, 25.0]) == [0, 0, 1, 2]


def test_a_time_a_float_hair_before_a_start_belongs_to_that_section():
    # times are written to 0.01 s, so 9.9999999 is the 10.0 sample
    assert section_indices(_sections(0.0, 10.0), [9.9999999]) == [1]


def test_a_time_before_the_first_section_gets_minus_one():
    assert section_indices(_sections(5.0), [1.0, 5.0]) == [-1, 0]


def test_sections_are_read_in_time_order():
    secs = _sections(0.0, 10.0)
    assert section_indices(secs[::-1], [12.0]) == [1]
