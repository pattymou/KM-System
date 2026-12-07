"""One place that turns 'these report ids and a question' into a comparison pack plus a verified cause analysis.
Used by the Celery task (so the web process never waits for the model) and by tests; it has no web or Celery dependency."""
from __future__ import annotations

from typing import Callable

from . import compare, rca
from ..knowledge_access import AccessDenied


def analyze(connect: Callable, roles: list[str], llm: Callable[[list[dict]], str], run_ids: list[str], question: str = "", focus: dict | None = None, *, knowledge: Callable | None = None) -> dict:
    """Raises compare.CompareError for a bad selection. A model failure never loses the comparison: it is reported as status 'unavailable'."""
    with connect() as conn:
        pack = compare.build_pack(conn, run_ids, roles, focus)
    from .engineering import strategy
    material=knowledge(pack,question) if knowledge else {'texts':{},'cases':[],'graph_evidence':[]}
    try:
        out = rca.run_rca(pack, llm, texts=material.get('texts'), question=(question or "").strip())
    except AccessDenied:
        raise
    except Exception as exc:  # noqa: BLE001 - network, timeout, malformed client reply
        name = type(exc).__name__
        reason = "查詢步數、Token 或時間預算已用完，請縮小報告範圍" if name=="RagBudgetExceeded" else "模型回應逾時" if "Timeout" in name else "模型暫時無法使用（" + name + "）"
        out = {"status": "unavailable", "analysis": None, "violations": [reason], "warnings": [], "attempts": 0}
    return {"pack": pack, "rca": out, "knowledge":{k:v for k,v in material.items() if k!="texts"}, "text_evidence":material.get("texts",{}), "validation_strategy":(strategy(pack["runs"],pack)+material.get("validation_strategy",[]))[:12]}
