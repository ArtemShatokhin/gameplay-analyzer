import threading
import time

import pytest

from gameplay_media.parallel import ordered_map


def test_results_come_in_the_items_order_though_they_finish_out_of_order():
    def slow_first(x):
        time.sleep(0.05 if x == 0 else 0)
        return x * 10

    assert list(ordered_map(slow_first, range(6), workers=3)) == [0, 10, 20, 30, 40, 50]


def test_the_work_runs_on_several_threads_at_once():
    barrier = threading.Barrier(3, timeout=5)  # passes only if 3 calls are running together

    def wait(x):
        barrier.wait()
        return x

    assert list(ordered_map(wait, range(3), workers=3)) == [0, 1, 2]


def test_it_reads_no_more_items_ahead_than_it_has_workers():
    """A stream of full-size frames must not pile up in memory."""
    read = []

    def items():
        for k in range(100):
            read.append(k)
            yield k

    out = ordered_map(lambda x: x, items(), workers=4)
    assert next(out) == 0
    assert len(read) <= 5  # 4 in flight, and the one that pushed the first out
    out.close()


def test_an_error_in_the_work_reaches_the_caller():
    def boom(x):
        if x == 2:
            raise ValueError("bad frame")
        return x

    with pytest.raises(ValueError, match="bad frame"):
        list(ordered_map(boom, range(5), workers=2))
