"""Request-local timings, with no questions, source text or identity in telemetry."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import time
import threading

_current = ContextVar('km_query_metrics', default=None)
_models = ContextVar('km_query_models', default=None)
_lock = threading.Lock()


@contextmanager
def measurements(initial=None):
    value = dict(initial or {})
    token = _current.set(value)
    model_token = _models.set([])
    try:
        yield value
    finally:
        _current.reset(token)
        _models.reset(model_token)


@contextmanager
def stage(name):
    start = time.monotonic()
    try:
        yield
    finally:
        value = _current.get()
        if value is not None:
            with _lock:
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
    with _lock:
        return {k: dict(v) if isinstance(v, dict) else v for k, v in (_current.get() or {}).items()}


def record_model(provider, requested, actual, usage, elapsed_ms, first_token_ms=None, streaming=False):
    calls=_models.get()
    if calls is None:return
    usage=usage if isinstance(usage,dict) else {}
    counts={k:v for k,v in usage.items() if k in {'prompt_tokens','completion_tokens','total_tokens'} and type(v) is int and v>=0}
    row=dict(provider=provider,requested_model=requested,actual_model=actual,usage=counts,http_ms=round(elapsed_ms,2))
    if streaming:row['streaming']=True
    if first_token_ms is not None:row['first_token_ms']=round(first_token_ms,2)
    with _lock:
        calls.append(row)


def model_calls():
    with _lock:return [dict(row) for row in (_models.get() or [])]
