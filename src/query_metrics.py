"""Request-local timings, with no questions, source text or identity in telemetry."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import time

_current = ContextVar('km_query_metrics', default=None)


@contextmanager
def measurements(initial=None):
    value = dict(initial or {})
    token = _current.set(value)
    try:
        yield value
    finally:
        _current.reset(token)


@contextmanager
def stage(name):
    start = time.monotonic()
    try:
        yield
    finally:
        value = _current.get()
        if value is not None:
            row = value.setdefault(name, {'ms': 0, 'calls': 0})
            row['ms'] = round(row['ms'] + (time.monotonic()-start)*1000, 2)
            row['calls'] += 1


def measured(name):
    def decorate(fn):
        @wraps(fn)
        def run(*args, **kwargs):
            with stage(name):
                return fn(*args, **kwargs)
        return run
    return decorate


def snapshot():
    return {k: dict(v) if isinstance(v, dict) else v for k, v in (_current.get() or {}).items()}
