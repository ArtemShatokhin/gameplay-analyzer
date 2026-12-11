import threading

import pytest

from gameplay_agent_kit.parallel import in_parallel


def test_results_come_back_in_the_items_order_whatever_order_they_finish_in():
    second_recorded = threading.Event()
    finished = []

    def slow_first(k):
        if k == 0:
            assert second_recorded.wait(5)  # item 0 finishes only once item 1's result is in
        return k * 10

    def record(k, result):
        finished.append(k)
        if k == 1:
            second_recorded.set()

    assert in_parallel(slow_first, [0, 1], workers=2, on_result=record) == [0, 10]
    assert finished == [1, 0]


def test_the_items_run_at_the_same_time_up_to_the_workers():
    both = threading.Barrier(2, timeout=5)  # breaks unless two calls are waiting on it together
    assert in_parallel(lambda k: both.wait() is not None, [0, 1], workers=2) == [True, True]


def test_on_result_runs_in_the_calling_thread():
    threads = []
    in_parallel(lambda k: k, [0, 1, 2], workers=3, on_result=lambda k, r: threads.append(threading.get_ident()))
    assert set(threads) == {threading.get_ident()}


def test_the_first_error_is_raised():
    def fail_on_one(k):
        if k == 1:
            raise ValueError("bad item")
        return k

    with pytest.raises(ValueError, match="bad item"):
        in_parallel(fail_on_one, [0, 1, 2], workers=2)


def test_no_items_give_no_results():
    assert in_parallel(lambda k: k, [], workers=4) == []
