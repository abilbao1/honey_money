"""Per-company work in parallel worker processes.

Results come back in input order, so the output is the same as a sequential run.
FEDERALES_WORKERS sets the number of processes (default: one per core; 1 = sequential).
"""
import logging
import os
from concurrent.futures import ProcessPoolExecutor
from typing import Any, Callable, Iterator, List, Sequence


def worker_count() -> int:
    return max(1, int(os.getenv("FEDERALES_WORKERS") or os.cpu_count() or 1))


def chunked(items: Sequence[Any], min_per_worker: int = 20, max_chunk: int = 50) -> List[Sequence[Any]]:
    workers = min(worker_count(), max(1, len(items) // min_per_worker))
    size = max(1, min(max_chunk, len(items) // (workers * 4) or 1))
    return [items[i:i + size] for i in range(0, len(items), size)]


def _init_process(initializer: Callable, initargs: tuple) -> None:
    # Workers only log warnings; progress is logged by the parent process.
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s [%(levelname)s] %(message)s")
    logging.getLogger().setLevel(logging.WARNING)
    if initializer:
        initializer(*initargs)


def parallel_map(fn: Callable[[Any], Any], chunks: Sequence[Any],
                 initializer: Callable = None, initargs: tuple = ()) -> Iterator[Any]:
    """fn(chunk) for every chunk, in order. fn and initializer must be module-level functions."""
    workers = min(worker_count(), len(chunks))
    if workers <= 1:
        if initializer:
            initializer(*initargs)
        yield from map(fn, chunks)
        return
    with ProcessPoolExecutor(max_workers=workers, initializer=_init_process, initargs=(initializer, initargs)) as pool:
        yield from pool.map(fn, chunks)
