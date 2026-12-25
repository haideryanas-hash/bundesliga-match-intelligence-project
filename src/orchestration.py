"""Task / flow wrappers: Prefect (retries = 3) with an automatic plain-Python fallback.

`python -m src.pipeline --runner prefect` (default) uses Prefect when it is installed and
working; otherwise a small runner with the same retry behaviour is used.
"""
from __future__ import annotations

import functools
import logging
import time

from src.quality.rules import DataQualityError

log = logging.getLogger(__name__)
RETRIES = 3
RETRY_DELAY_SECONDS = 2


def simple_task(retries: int = RETRIES, delay: float = RETRY_DELAY_SECONDS):
    """Retry decorator written by hand (used when Prefect is not available)."""
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            for attempt in range(1, retries + 2):
                try:
                    return fn(*args, **kwargs)
                except DataQualityError:
                    raise                                  # deterministic failure: never retry
                except Exception as error:                 # noqa: BLE001
                    if attempt > retries:
                        raise
                    log.warning("%s failed (%s). Retry %s/%s", fn.__name__, error, attempt, retries)
                    time.sleep(delay)
        return wrapper
    return decorator


def make_runner(kind: str = "prefect"):
    """Return (task_decorator, flow_decorator, runner_name)."""
    if kind == "prefect":
        try:
            from prefect import flow, task
            try:
                from prefect.cache_policies import NO_CACHE
                extra = {"cache_policy": NO_CACHE}
            except ImportError:                              # Prefect 2
                extra = {}

            def prefect_task(retries: int = RETRIES, name: str | None = None):
                def decorator(fn):
                    return task(fn, name=name or fn.__name__, retries=retries,
                                retry_delay_seconds=RETRY_DELAY_SECONDS, persist_result=False, **extra)
                return decorator

            def prefect_flow(name: str):
                def decorator(fn):
                    return flow(fn, name=name)
                return decorator
            return prefect_task, prefect_flow, "prefect"
        except Exception as error:                           # noqa: BLE001
            log.warning("Prefect unavailable (%s) - using the plain Python runner", error)

    def plain_task(retries: int = RETRIES, name: str | None = None):
        return simple_task(retries)

    def plain_flow(name: str):
        return lambda fn: fn
    return plain_task, plain_flow, "simple"
