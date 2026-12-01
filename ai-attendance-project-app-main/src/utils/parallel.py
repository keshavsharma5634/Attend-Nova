"""Runs several independent database reads at the same time, so the waiting time is not added up."""
import threading
from concurrent.futures import ThreadPoolExecutor

from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx


def run_parallel(*calls, workers=8):
    """calls: zero-argument functions. Returns finished futures in the same order; read each with result_or(future, default)."""
    if not calls:
        return []
    ctx = get_script_run_ctx()
    try:
        from src.utils import perf
        shared_stats = getattr(perf._LOCAL, "stats", None)
    except Exception:
        perf, shared_stats = None, None

    def wrap(call):
        def inner():
            if ctx is not None:
                add_script_run_ctx(threading.current_thread(), ctx)
            if perf is not None:
                perf._LOCAL.stats = shared_stats
            return call()
        return inner

    with ThreadPoolExecutor(max_workers=min(workers, len(calls))) as pool:
        futures = [pool.submit(wrap(call)) for call in calls]
    return futures


def result_or(future, default):
    try:
        return future.result()
    except Exception:
        return default
