"""Model requests in parallel: they mostly wait on the network, so threads are enough. Used where a step makes many
independent requests (the first pass names every scene; sent one at a time, Monopoly GO's preprocessing took about an
hour)."""

from collections.abc import Callable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, as_completed


def in_parallel[T, R](
    fn: Callable[[T], R],
    items: Sequence[T],
    workers: int,
    on_result: Callable[[int, R], None] | None = None,
) -> list[R]:
    """fn on every item, at most `workers` at a time; the results in the items' order. on_result(index, result) runs
    in the calling thread as each one finishes, so usage and progress are recorded there, one at a time. The first
    error is raised once the requests already sent have returned; the ones not yet sent are dropped."""
    results: dict[int, R] = {}
    pool = ThreadPoolExecutor(max_workers=workers)
    try:
        futures: dict[Future[R], int] = {pool.submit(fn, item): k for k, item in enumerate(items)}
        for fut in as_completed(futures):
            k = futures[fut]
            results[k] = fut.result()
            if on_result is not None:
                on_result(k, results[k])
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    return [results[k] for k in range(len(items))]
