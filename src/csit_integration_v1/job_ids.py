"""Opaque cross-system IDs; existing rows and idempotency keys are never rewritten."""
import os
import re
import uuid


def new_job_id(kind: str, sequence: int) -> str:
    if kind not in {"ING", "EQAGG", "DOC", "DEL", "CHANGE"} or sequence < 1:
        raise ValueError("invalid job identity")
    namespace = os.getenv("KM_JOB_NAMESPACE") or os.getenv("KM_INSTANCE_ID") or "unscoped"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", namespace):
        raise ValueError("invalid KM_JOB_NAMESPACE")
    # UUID also separates restored/cloned databases and simultaneously running instances.
    return f"KM-{kind}-{namespace}-{sequence:06d}-{uuid.uuid4().hex}"
