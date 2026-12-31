"""Stage 3D Deep Engineering Analysis integration over existing Phase 2 & Stage 3A/3B/3C primitives.

Strictly gated by KM_STAGE3D_ENGINEERING_ANALYSIS (default OFF) or server-side verified
trial allowlist KM_STAGE3D_TRIAL_SUBJECTS (never controllable from frontend parameters).

Principles:
- Adaptive on-demand: NEVER runs on pure general knowledge, streaming, live business, or simple lookups.
- Zero query-time Vision AI calls; zero external Vision; zero LLM-generated SQL.
- Strict evidence separation: native verified facts vs structured comparability vs OCR/Vision
  non-official records vs graph associations vs parameterized TimescaleDB trends.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Callable

STAGE3D_VERSION = "km-stage3d-1"
MAX_STAGE3D_CONTEXT_CHARS = 2800

_ENG_COMPARE_RE = re.compile(
    r"比較|差異|差距|對比|表格|數值|單位|測試條件|頻段|頻寬|溫度|韌體|版本|產品|門檻|工程分析|改善建議|異常|根因|趨勢|歷次|歷史"
    r"|\b(?:compar\w*|versus|vs\.?|table|metric|unit|condition|band|bandwidth|temperature|firmware|version|threshold|trend|benchmark|rca|root\s+cause)\b",
    re.I,
)
_MULTIMODAL_HINT_RE = re.compile(
    r"圖表|曲線|頻譜|場型|截圖|架構圖|方塊圖|掃描|圖片|原圖|附圖|RvR"
    r"|\b(?:chart|curve|spectrum|antenna|pattern|screenshot|diagram|figure|image|scan|ocr|rvr)\b",
    re.I,
)
_GRAPH_HINT_RE = re.compile(
    r"關聯|圖譜|根因|因果|多跳|跨文件|產品.*韌體|韌體.*測試|設備.*測試|測試.*結果"
    r"|\b(?:graph|multi[- ]?hop|root\s+cause|rca|relationship|association|firmware.*test|product.*test)\b",
    re.I,
)
_TREND_HINT_RE = re.compile(
    r"趨勢|跨版本|跨產品|歷次|歷史.*(?:數據|測試|結果|量測)|量測.*(?:差異|比較|統計)|平均|最大|最小|百分位|吞吐量.*比較|通過率"
    r"|\b(?:trend|historical|cross[- ]?(?:version|product)|measurement.*compar|throughput.*compar|average|median|p95|pass\s*rate)\b",
    re.I,
)
_MODEL_OR_METRIC_RE = re.compile(
    r"\b(?:[A-Z]{2,}[0-9][A-Za-z0-9._-]{1,}|FW[-_ ]?[0-9][A-Za-z0-9._-]*|v\d+(?:\.\d+)+|2\.4\s*GHz|5\s*GHz|6\s*GHz|\d+\s*MHz|CH\d+|TRP|TRS|RSRP|RSRQ|SINR|EVM|RSSI|RvR|Throughput|Latency)\b",
    re.I,
)
_CELLULAR_DOMAIN_RE = re.compile(
    r"\b(?:5G\s*NR|5G\s*SA|5G\s*NSA|EN-DC|NR-DC|LTE|3GPP|RSRP|RSRQ|SINR|n\d{1,3})\b|行動通訊|蜂巢",
    re.I,
)
_WIFI_DOMAIN_RE = re.compile(
    r"\b(?:Wi-?Fi|WLAN|802\.11[a-z]*|SSID|AP)\b|無線區域網路",
    re.I,
)
_NON_APPLICABLE_MIX_RE = re.compile(r"並非\s*Wi-?Fi\s*實測|不得混用判定|非\s*5G\s*實測|not\s+applicable\s+to", re.I)


def tag_cross_domain_passages(question: str, passages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Generic cross-technology domain applicability tagging (e.g., Wi-Fi SOP vs 5G NR evidence).

    Never hides authorized sources; explicitly tags mismatched technology sources so engineering
    recommendations never directly apply Wi-Fi-only rules to 5G NR (or vice versa).
    """
    q = question or ""
    q_wifi = bool(_WIFI_DOMAIN_RE.search(q))
    q_cell = bool(_CELLULAR_DOMAIN_RE.search(q))

    # Infer primary technical domain from non-self-disclaiming passages when question names models without radio tech
    primary_cell = q_cell
    primary_wifi = q_wifi
    if not (primary_cell or primary_wifi):
        cell_votes = 0
        wifi_votes = 0
        for p in passages or ():
            title = str(p.get("source") or "") + " " + str(p.get("original_file_name") or "")
            body = str(p.get("content") or "")
            if _CELLULAR_DOMAIN_RE.search(title) or (not _WIFI_DOMAIN_RE.search(title) and _CELLULAR_DOMAIN_RE.search(body)):
                cell_votes += 1
            if _WIFI_DOMAIN_RE.search(title) and not _NON_APPLICABLE_MIX_RE.search(body):
                wifi_votes += 1
        primary_cell = cell_votes > 0 and wifi_votes == 0
        primary_wifi = wifi_votes > 0 and cell_votes == 0

    flagged: list[dict[str, str]] = []
    out: list[dict[str, Any]] = []
    for idx, p in enumerate(passages or ()):
        title = str(p.get("source") or "") + " " + str(p.get("original_file_name") or "")
        body = str(p.get("content") or "")
        warning = None
        if primary_cell and not q_wifi and _WIFI_DOMAIN_RE.search(title) and not _CELLULAR_DOMAIN_RE.search(title):
            warning = "此為 Wi-Fi 專屬文件，不得直接套用於 5G NR／行動通訊判定或主要驗證步驟；僅可於獨立「跨情境參考限制」提及並標明不適用。"
        elif primary_wifi and not q_cell and _CELLULAR_DOMAIN_RE.search(title) and not _WIFI_DOMAIN_RE.search(title):
            warning = "此為 5G NR／行動通訊專屬文件，不得直接套用於 Wi-Fi 判定或主要驗證步驟；僅可於獨立「跨情境參考限制」提及並標明不適用。"
        if warning:
            out.append({**p, "cross_domain_warning": warning})
            flagged.append({"ref": f"S{idx + 1}", "source": str(p.get("source") or ""), "warning": warning})
        else:
            out.append(p)
    return out, flagged


def stage3d_global_enabled() -> bool:
    """Global Feature Flag for Stage 3D Engineering Analysis (default OFF)."""
    return os.getenv("KM_STAGE3D_ENGINEERING_ANALYSIS", "0").strip().lower() in {"1", "true", "yes", "on"}


def stage3d_trial_subjects() -> frozenset[str]:
    """Server-side allowlist of verified OIDC subject IDs permitted for controlled Stage 3D trial."""
    raw = os.getenv("KM_STAGE3D_TRIAL_SUBJECTS", "")
    return frozenset(part.strip() for part in raw.split(",") if part.strip())


def stage3d_enabled_for_access(access=None) -> tuple[bool, str]:
    """Server-side authorization gate for Stage 3D activation; never reads client flags."""
    if stage3d_global_enabled():
        return True, "global"
    subjects = stage3d_trial_subjects()
    if not subjects:
        return False, "disabled"
    if access is None:
        from ..knowledge_access import _context
        access = _context.get()
    if access is None or getattr(access, "principal", None) is None:
        return False, "disabled"
    subject = str(getattr(access.principal, "subject", "") or "").strip()
    if subject and subject in subjects:
        return True, "controlled_trial_subject"
    return False, "disabled"


def should_activate_stage3d(
    plan: dict[str, Any],
    strategy: dict[str, Any],
    question: str,
    passages: list[dict[str, Any]],
    *,
    has_graph: bool = False,
    has_timescale: bool = False,
) -> dict[str, Any]:
    """Adaptive on-demand trigger: never activates on general technical knowledge or simple lookups."""
    off = {
        "active": False,
        "use_compiled": False,
        "use_structured": False,
        "use_multimodal": False,
        "use_graph": False,
        "use_timescale": False,
        "use_rerank": False,
        "reason": "not_applicable",
    }
    if not plan or plan.get("general_only") or plan.get("denied") or plan.get("direct"):
        return off
    if plan.get("strategy") in {"public_technical", "system_time", "live_business"}:
        return off

    mode = (strategy or {}).get("mode", "explanation")
    q = question or ""
    has_compiled_mm = any(
        isinstance(((p.get("document_intelligence") or p.get("_document_intelligence") or {}).get("multimodal")), dict)
        and bool((((p.get("document_intelligence") or p.get("_document_intelligence") or {}).get("multimodal")) or {}).get("items"))
        for p in (passages or ())
    )
    has_compiled_se = any(
        isinstance((((p.get("document_intelligence") or p.get("_document_intelligence") or {}).get("engineering_tables") or {}).get("structured_evidence")), list)
        and bool((((p.get("document_intelligence") or p.get("_document_intelligence") or {}).get("engineering_tables") or {}).get("structured_evidence")))
        for p in (passages or ())
    )
    has_compiled_di = any(bool(p.get("compiled") or p.get("_compiled_properties") or p.get("document_intelligence") or p.get("_document_intelligence")) for p in (passages or ()))

    eng_signal = bool(
        mode in {"analysis", "comparison", "formula", "values", "limitations"}
        or plan.get("numeric")
        or plan.get("graph")
        or _ENG_COMPARE_RE.search(q)
    )
    mm_signal = bool(has_compiled_mm or _MULTIMODAL_HINT_RE.search(q))
    graph_signal = bool(has_graph and (plan.get("graph") or _GRAPH_HINT_RE.search(q)))
    ts_signal = bool(has_timescale and (plan.get("numeric") or _TREND_HINT_RE.search(q)))

    if not (eng_signal or has_compiled_se or mm_signal or graph_signal or ts_signal):
        return off

    use_rerank = bool(len(passages or ()) >= 4 and len(_MODEL_OR_METRIC_RE.findall(q)) >= 1)
    return {
        "active": True,
        "use_compiled": has_compiled_di,
        "use_structured": bool(has_compiled_se or eng_signal),
        "use_multimodal": mm_signal,
        "use_graph": graph_signal,
        "use_timescale": ts_signal,
        "use_rerank": use_rerank,
        "reason": "engineering_analysis_on_demand",
    }


def rerank_engineering_passages(question: str, passages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
    """Deterministic, zero-model-call lexical/entity/unit boost when multi-doc engineering recall needs ordering."""
    if len(passages) < 4:
        return passages, False
    tokens = list(dict.fromkeys(t.casefold() for t in _MODEL_OR_METRIC_RE.findall(question or "") if len(t) >= 2))
    req_pages = {int(a or b) for a, b in re.findall(r'(?:第\s*(\d{1,4})\s*頁|\b(?:page|p\.?)\s*(\d{1,4})\b)', question or '', re.I)}
    if not tokens and not req_pages:
        return passages, False

    def score(item: tuple[int, dict[str, Any]]) -> tuple[float, int]:
        idx, p = item
        if p.get("evidence_kind") in {"database_calculation", "user_condition"}:
            return (1000.0 - idx, -idx)
        blob = " ".join(str(p.get(k) or "") for k in ("source", "original_file_name", "content", "compiled_summary")).casefold()
        hits = sum(1 for tok in tokens if tok in blob)
        di = p.get("document_intelligence") or p.get("_document_intelligence") or {}
        et = di.get("engineering_tables") or {}
        mm_items = (di.get("multimodal") or {}).get("items") or []
        struct_bonus = 0.5 if et.get("structured_evidence") or p.get("_compiled_properties") else 0.0
        mm_bonus = 0.35 if mm_items and _MULTIMODAL_HINT_RE.search(question or "") else 0.0
        loc_nums = {int(n) for n in re.findall(r'\d+', str(p.get("location_label") or ""))}
        page_bonus = 1.5 if (req_pages and (req_pages & loc_nums)) else 0.0
        # Preserve original RRF rank heavily so we never displace strong semantic top hits without clear token overlap
        return (hits * 2.0 + struct_bonus + mm_bonus + page_bonus - idx * 0.35, -idx)

    indexed = list(enumerate(passages))
    ordered = [p for _, p in sorted(indexed, key=score, reverse=True)]
    changed = [id(p) for p in ordered] != [id(p) for p in passages]
    return ordered, changed


def query_timescale_engineering_trends(
    connect_factory: Callable[[], Any],
    question: str,
    *,
    max_rows: int = 24,
) -> dict[str, Any]:
    """Read-only, strictly parameterized, ACL-scoped TimescaleDB cross-product/version trend summary.

    Uses src.knowledge_sources.numeric_scope so ONLY ACL-authorized published test runs are ever read.
    Never executes LLM-generated SQL.
    """
    from ..knowledge_sources import numeric_scope
    from ..knowledge_access import AccessDenied

    sql = """
        SELECT r.dut_model, r.report_type, r.document_id, r.document_version, r.test_date,
               m.metric_name, m.unit, m.band, m.bandwidth_mhz, m.direction,
               count(*) AS sample_count,
               round(avg(m.value)::numeric, 2)::float AS avg_value,
               min(m.value) AS min_value,
               max(m.value) AS max_value
        FROM km_test.test_measurement m
        JOIN km_test.test_run r USING (test_run_id)
        WHERE r.access_roles && %(roles)s AND r.publish_status = 'published'
        GROUP BY r.dut_model, r.report_type, r.document_id, r.document_version, r.test_date,
                 m.metric_name, m.unit, m.band, m.bandwidth_mhz, m.direction
        ORDER BY r.dut_model, r.test_date NULLS LAST, m.metric_name, m.band NULLS LAST, m.bandwidth_mhz NULLS LAST
        LIMIT %(lim)s
    """
    try:
        with connect_factory() as conn:
            scoped_sql, scoped_params = numeric_scope(conn, sql, {"roles": ["csit_internal"], "lim": max(1, min(int(max_rows), 40))})
            cur = conn.execute(scoped_sql, scoped_params)
            cols = [d.name for d in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    except AccessDenied:
        raise
    except Exception as exc:  # noqa: BLE001 - degrade gracefully to insufficient evidence
        return {"status": "unavailable", "rows": [], "error": type(exc).__name__}

    if not rows:
        return {"status": "insufficient_evidence", "rows": [], "note": "目前獲授權的 TimescaleDB 測試報告量測資料不足，無法計算跨產品或跨版本趨勢。"}

    # Narrow to models/metrics mentioned in question when possible (keep all authorized rows if none match specifically)
    q_low = (question or "").casefold()
    matched = [r for r in rows if (r.get("dut_model") or "").casefold() in q_low or (r.get("metric_name") or "").casefold() in q_low]
    selected = (matched or rows)[:16]
    for r in selected:
        if r.get("test_date") is not None:
            r["test_date"] = str(r["test_date"])
    models = sorted({r["dut_model"] for r in selected if r.get("dut_model")})
    versions = sorted({f"{r.get('dut_model')}:{r.get('document_version')}" for r in selected if r.get("dut_model")})
    return {
        "status": "ok",
        "rows": selected,
        "distinct_models": models,
        "distinct_model_versions": versions,
        "total_authorized_rows": len(rows),
    }


def timescale_trend_passage(ts_data: dict[str, Any], access=None) -> dict[str, Any] | None:
    """Convert parameterized TimescaleDB trend summary into a verifiable database_calculation passage."""
    if not isinstance(ts_data, dict) or ts_data.get("status") != "ok" or not ts_data.get("rows"):
        return None
    from dataclasses import asdict
    deps = []
    if access is not None:
        deps = [asdict(access.references[k]) for k in getattr(access, "dependencies", ()) if k in getattr(access, "references", {})]
    lines = ["以下為已授權 TimescaleDB 測試報告量測統計（參數化查詢，各設備／版本／頻段條件分開列出，未混合計算）："]
    for row in ts_data["rows"][:12]:
        cond = "/".join(str(x) for x in (row.get("band"), f"{row['bandwidth_mhz']}MHz" if row.get("bandwidth_mhz") else None, row.get("direction")) if x)
        lines.append(
            f"- 設備 {row.get('dut_model')}（報告 {row.get('document_id')}，版本 {row.get('document_version') or '未標示'}，日期 {row.get('test_date') or '未標示'}）"
            f" {row.get('metric_name')} [{cond or '未標示條件'}]：平均 {row.get('avg_value')} {row.get('unit')}，"
            f"最小 {row.get('min_value')}，最大 {row.get('max_value')}，筆數 {row.get('sample_count')}"
        )
    return {
        "source": "TimescaleDB 授權測試量測趨勢彙總",
        "revision_id": "timescale:stage3d-trends",
        "location_label": "資料庫（已授權測試報告參數化統計）",
        "publisher": "資料庫彙總",
        "analysis_eligible": True,
        "evidence_kind": "database_calculation",
        "source_reference": None,
        "source_dependencies": deps,
        "content": "\n".join(lines),
        "limit": 4000,
    }


def build_stage3d_bundle(
    *,
    question: str,
    passages: list[dict[str, Any]],
    activation: dict[str, Any],
    mode_label: str,
    compiled_chunks_reused: int = 0,
    graph_items: list[dict[str, Any]] | None = None,
    timescale_trends: dict[str, Any] | None = None,
    reranked: bool = False,
    cross_domain_flagged: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Assemble deterministic Stage 3D evidence bundle across Compile/Structured/Multimodal/Graph/Timescale."""
    from .facts import structured_evidence_records, compare_passage_evidence, multimodal_evidence_records
    from .structured_fastpath import detect_table_summary_discrepancies

    structured_all: list[dict[str, Any]] = []
    structured_comps: list[dict[str, Any]] = []
    table_discrepancies: list[dict[str, Any]] = []
    if activation.get("use_structured"):
        structured_all = structured_evidence_records(passages, include_unresolved=True, allow_stage3d_trial=True)
        structured_comps = compare_passage_evidence(passages, allow_stage3d_trial=True)
    table_discrepancies = detect_table_summary_discrepancies(passages)

    mm_records: list[dict[str, Any]] = []
    if activation.get("use_multimodal"):
        mm_records = multimodal_evidence_records(passages, include_unresolved=True, allow_stage3d_trial=True)

    graph_items = list(graph_items or [])
    ts_data = timescale_trends if isinstance(timescale_trends, dict) else {"status": "not_requested", "rows": []}

    se_resolved = [r for r in structured_all if r.get("status") == "resolved"]
    se_unresolved = [r for r in structured_all if r.get("status") == "unresolved"]
    mm_ocr = [r for r in mm_records if r.get("evidence_type") == "ocr_candidate"]
    mm_vis = [r for r in mm_records if r.get("evidence_type") == "vision_description"]
    mm_unr = [r for r in mm_records if r.get("evidence_type") == "unresolved"]

    lines: list[str] = []
    if se_resolved or structured_comps:
        lines.append("[Stage 3D 結構化工程證據與條件可比性（程式確定性驗算，非猜測）]")
        for r in se_resolved[:10]:
            ref = f"S{int(r['passage_index']) + 1}"
            cond_parts = [f"{k}={v}" for k, v in (r.get("conditions") or {}).items() if k not in {"other", "evidence_quotes"} and v]
            cond_parts += list((r.get("conditions") or {}).get("other") or [])[:3]
            cond_txt = f"（條件：{', '.join(cond_parts[:5])}）" if cond_parts else "（條件未明示）"
            lines.append(f"- [{ref}] {r.get('metric')}: {r.get('value')} {r.get('unit')} {cond_txt}")
        for c in structured_comps[:6]:
            tier = c.get("comparability")
            tier_zh = {
                "direct_comparable": "可直接比較",
                "conditional_comparable": "僅能條件式比較",
                "not_comparable_or_insufficient": "條件不足或不可直接比較",
            }.get(tier, str(tier))
            delta = c.get("numeric_delta")
            delta_txt = f"，確定性差值={delta['difference']} {delta['unit']}" if isinstance(delta, dict) else ""
            reasons = f"，原因={','.join(c.get('reasons') or [])}" if c.get("reasons") else ""
            lines.append(f"- 可比性判定｜{c.get('metric')}：{tier_zh}{delta_txt}{reasons}")
        if se_unresolved:
            lines.append(f"- 注意：另有 {len(se_unresolved)} 筆結構化表格項目因缺單位／單位衝突／公式錯誤維持 unresolved，不得猜測補值。")

    if mm_records:
        req_pages = {int(a or b) for a, b in re.findall(r'(?:第\s*(\d{1,4})\s*頁|\b(?:page|p\.?)\s*(\d{1,4})\b)', question or '', re.I)}
        if req_pages:
            matched_mm = [item for item in mm_records if item.get("page") in req_pages]
            if matched_mm:
                mm_records = sorted(matched_mm, key=lambda x: (x.get("page") or 99999, str(x.get("image_id") or "")))
                mm_ocr = [r for r in mm_records if r.get("evidence_type") == "ocr_candidate"]
                mm_vis = [r for r in mm_records if r.get("evidence_type") == "vision_description"]
                mm_unr = [r for r in mm_records if r.get("evidence_type") == "unresolved"]
        _mm_boilerplate = re.compile(
            r'(?i)^(?:confidential|askey|@.*|[*•].*|page\s*[:：]\s*\d+\s*/\s*\d+|the information contained.*|and proprietary.*|used in any manner.*|\d{4}/\d{1,2}/\d{1,2}|[A-Z]{2,5}(?:-[A-Z0-9]+){3,}(?:\s+\d{4}/\d{1,2}/\d{1,2})?)$'
        )
        lines.append("[Stage 3D 多模態圖片證據（嚴格區分原文實測；OCR／Vision 不可作為正式量測或 PASS/FAIL 依據）]")
        for item in mm_records[:6]:
            ref = f"S{int(item['passage_index']) + 1}"
            ev_type = item.get("evidence_type")
            page_txt = f"第 {item['page']} 頁" if item.get("page") else "獨立圖片"
            tag = (
                "OCR 候選（未經驗證）"
                if ev_type == "ocr_candidate"
                else "Vision 視覺描述（非實測值）"
                if ev_type == "vision_description"
                else "無法可靠判讀（unresolved）"
            )
            detail = (item.get("visual_description") or item.get("ocr_text") or "內容無法可靠判讀")[:520].replace("\n", " ").strip()
            clean_labels = []
            seen_lbl = set()
            for lbl in (item.get("recognized_labels") or ()):
                s = re.sub(r'\s+', ' ', str(lbl or '')).strip()
                if len(s) < 2 or len(s) > 100 or _mm_boilerplate.match(s):
                    continue
                if re.search(r'(?i)confidential|proprietary|reproduced|disclosed|written agreement', s):
                    continue
                k = s.casefold()
                if k not in seen_lbl:
                    seen_lbl.add(k)
                    clean_labels.append(s)
            ocr_extra = []
            for ol in str(item.get("ocr_text") or "").splitlines():
                s = re.sub(r'\s+', ' ', ol).strip()
                if len(s) < 3 or len(s) > 100 or _mm_boilerplate.match(s):
                    continue
                if re.search(r'(?i)confidential|proprietary|reproduced|disclosed|written agreement|page\s*[:：]', s):
                    continue
                if s.casefold() not in seen_lbl and s.casefold() not in detail.casefold():
                    seen_lbl.add(s.casefold())
                    ocr_extra.append(s)
            labels_txt = f"｜可見標籤：{' ; '.join(clean_labels[:12])}" if clean_labels else ""
            ocr_txt = f"｜OCR 補充標籤：{' ; '.join(ocr_extra[:6])}" if ocr_extra else ""
            units = f"｜可見單位={','.join(item.get('recognized_units') or [])}" if item.get("recognized_units") else ""
            cat = f"（{item.get('image_category')}）" if item.get("image_category") else ""
            lines.append(f"- [{ref}] {page_txt}／{item.get('image_id')}{cat}｜{tag}｜原圖定位：{page_txt}｜視覺說明：{detail}{labels_txt}{ocr_txt}{units}")

    if graph_items:
        lines.append("[Stage 3D 工程圖譜關聯（Neo4j 來源限定索引；僅作關聯線索，不得冒充文件實測事實）]")
        for gp in graph_items[:4]:
            lines.append(f"- 圖譜來源《{gp.get('source')}》：{str(gp.get('content') or '')[:240]}")

    if ts_data.get("status") == "ok" and ts_data.get("rows"):
        lines.append("[Stage 3D TimescaleDB 趨勢查詢] 已將參數化統計納入 [S] 資料庫彙總段落，引用時請直接對應其 [S] 編號並分開呈現不同設備／版本／條件。")
    elif activation.get("use_timescale") and ts_data.get("status") == "insufficient_evidence":
        lines.append("[Stage 3D TimescaleDB 趨勢查詢] 目前獲授權範圍查無對應歷史量測數據，請明示證據不足，不得補造趨勢。")

    if table_discrepancies:
        lines.append("[Stage 3D 表格彙總與分項一致性檢核（確定性算術比對，保留原文數值不自行修改）]")
        for d in table_discrepancies[:4]:
            detail_desc = "、".join(f"{lbl}={val}" for lbl, val in d["detail_items"])
            lines.append(
                f"- [{d['ref']}] {d['location_label']} 欄位「{d['column']}」：分項 {detail_desc}（合計 {d['expected_sum']}）"
                f" 與彙總列 {d['total_row_label']}={d['reported_total']} 不一致。"
            )

    cross_items = list(cross_domain_flagged or [])
    if cross_items:
        lines.append("[Stage 3D 跨技術領域來源適用性警示]")
        for item in cross_items[:4]:
            lines.append(f"- [{item['ref']}] 《{item['source']}》：{item['warning']}")

    context_block = "\n".join(lines)[:MAX_STAGE3D_CONTEXT_CHARS]
    public_summary = {
        "version": STAGE3D_VERSION,
        "activation_mode": mode_label,
        "active": bool(activation.get("active")),
        "components": {
            "compile_time_chunks_reused": compiled_chunks_reused,
            "structured_resolved": len(se_resolved),
            "structured_unresolved": len(se_unresolved),
            "structured_comparisons": [
                {"metric": c.get("metric"), "comparability": c.get("comparability"), "numeric_delta": c.get("numeric_delta"), "reasons": c.get("reasons")}
                for c in structured_comps[:10]
            ],
            "multimodal_ocr_candidates": len(mm_ocr),
            "multimodal_vision_descriptions": len(mm_vis),
            "multimodal_unresolved": len(mm_unr),
            "multimodal_anchors": [
                {"image_id": r.get("image_id"), "page": r.get("page"), "evidence_type": r.get("evidence_type"), "original_viewer_anchor": r.get("original_viewer_anchor")}
                for r in mm_records[:8]
            ],
            "graph_associations": len(graph_items),
            "timescale_trend_status": ts_data.get("status"),
            "timescale_trend_rows": len(ts_data.get("rows") or []),
            "reranked": reranked,
            "cross_domain_guarded": len(cross_items),
            "query_time_vision_calls": 0,
            "external_vision_allowed": False,
        },
        "context_injected": bool(context_block),
    }
    mm_passage_indices = sorted({int(r["passage_index"]) for r in mm_records if isinstance(r.get("passage_index"), int)})
    return {
        "active": bool(activation.get("active")),
        "context_block": context_block,
        "public_summary": public_summary,
        "mm_records": mm_records[:8],
        "mm_passage_indices": mm_passage_indices,
    }


_MM_CATEGORY_LABELS = {
    "architecture_diagram": "測試架構／方塊圖",
    "dut_photo": "設備／DUT 外觀圖片",
    "chart_or_curve": "圖表／曲線圖",
    "table_image": "表格圖片",
    "schematic": "電路／架構示意圖",
    "generic_figure": "報告附圖／圖片",
}


def build_verified_multimodal_locator_block(mm_records: list[dict[str, Any]]) -> str:
    """Deterministically format verified original-page locator lines from compiled multimodal anchors (0 LLM tokens)."""
    if not mm_records:
        return ""
    lines = ["原圖頁碼定位："]
    seen: set[tuple[int | None, int]] = set()
    for item in sorted(mm_records, key=lambda x: (x.get("page") if isinstance(x.get("page"), int) else 99999, int(x.get("passage_index", 0)))):
        pidx = item.get("passage_index")
        page = item.get("page")
        if not isinstance(pidx, int) or not isinstance(page, int):
            continue
        key = (page, pidx)
        if key in seen:
            continue
        seen.add(key)
        ref = f"S{pidx + 1}"
        cat = _MM_CATEGORY_LABELS.get(str(item.get("image_category") or ""), "圖片證據")
        lines.append(f"- 第 {page} 頁（{cat}）：原圖位於第 {page} 頁，請點擊引用 [{ref}]「開啟原文」跳轉檢視該頁原圖。[{ref}]")
    return "\n".join(lines) if len(lines) > 1 else ""


def build_visual_evidence_items(
    mm_records: list[dict[str, Any]],
    passages: list[dict[str, Any]],
    cited: list[dict[str, Any]],
    zone_page_key: str,
    *,
    max_items: int = 6,
) -> list[dict[str, Any]]:
    """Build ACL-protected visual evidence cards ONLY for verified multimodal pages actually cited in the answer.

    Never fabricates figure numbers, never exposes asset:// internal paths, and never triggers Vision AI.
    Every image URL routes through the real-time CSIT ACL-checked `/page-image` endpoint with `no-store`.
    """
    from urllib.parse import quote

    if not mm_records or not cited:
        return []
    cited_by_ref = {c["ref"]: c for c in cited if isinstance(c, dict) and c.get("ref")}
    if not cited_by_ref:
        return []
    safe_zone = re.sub(r"[^a-z0-9_-]", "", str(zone_page_key or "csit").lower()) or "csit"
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    ordered = sorted(
        mm_records,
        key=lambda x: (x.get("page") if isinstance(x.get("page"), int) else 99999, int(x.get("passage_index", 0))),
    )
    for item in ordered:
        pidx = item.get("passage_index")
        page = item.get("page")
        if not isinstance(pidx, int) or not isinstance(page, int) or page < 1:
            continue
        if not (0 <= pidx < len(passages)):
            continue
        ref = f"S{pidx + 1}"
        if ref not in cited_by_ref:
            continue
        p_item = passages[pidx]
        rev = str(p_item.get("revision_id") or (item.get("original_viewer_anchor") or {}).get("revision_id") or "")
        if not rev:
            continue
        dedupe_key = (rev, page)
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        cat_raw = str(item.get("image_category") or "generic_figure")
        cat_label = _MM_CATEGORY_LABELS.get(cat_raw, "圖片證據")
        # Extract literal figure numbers ONLY when explicitly present in verified text/labels
        fig_hits = list(dict.fromkeys(
            f"Figure {m}" for m in re.findall(r"\bFigure\s*(\d{1,2})\b", str(item.get("visual_description") or "") + " " + " ".join(str(x) for x in (item.get("recognized_labels") or ())), re.I)
        ))
        fig_suffix = f"（{', '.join(fig_hits[:4])}）" if fig_hits else ""
        src_name = str(p_item.get("original_file_name") or p_item.get("source") or "")
        src_ref = p_item.get("source_reference") if isinstance(p_item.get("source_reference"), dict) else None
        qrev = quote(rev, safe="")
        base_img = f"/api/zones/{safe_zone}/documents/{qrev}/page-image?page={page}"
        viewer_url = (item.get("original_viewer_anchor") or {}).get("viewer_url")
        if not viewer_url and src_ref and src_ref.get("source_type") and src_ref.get("document_id") and src_ref.get("version") is not None:
            viewer_url = "/api/knowledge/sources/" + "/".join(
                quote(str(x), safe="") for x in (src_ref["source_type"], src_ref["document_id"], src_ref["version"])
            ) + f"?page={page}"
        out.append({
            "ref": ref,
            "source": src_name,
            "revision_id": rev,
            "page": page,
            "image_category": cat_raw,
            "figure_label": f"第 {page} 頁｜{cat_label}{fig_suffix}",
            "caption": f"{src_name} — 第 {page} 頁原始頁面預覽（{cat_label}{fig_suffix}）",
            "image_kind": "pdf_page_snapshot",
            "thumb_url": f"{base_img}&width=960",
            "image_url": f"{base_img}&width=1600",
            "viewer_url": viewer_url,
            "source_reference": src_ref,
        })
        if len(out) >= max_items:
            break
    return out


STAGE3D_SYSTEM_ADDENDUM = (
    "\n[Stage 3D 工程分析依據規範] 若資料含 Stage 3D 結構化證據、可比性判定、多模態圖片證據、圖譜關聯或 TimescaleDB 趨勢："
    "1) 嚴格區分原文實測事實（附 [Sn] 引用）、條件可比性判定、AI 工程推論與可執行改善建議，並指出尚缺證據；"
    "2) OCR 候選與 Vision 視覺描述皆標明非原文實測且不可作為正式量測或 PASS/FAIL 依據；回答圖片／架構圖／外觀問題時，應完整列出已編譯證據中可驗證的設備名稱、連接關係、外觀／環境特徵與原圖頁碼定位，每一句事實陳述與每一項頁碼定位條目皆須附對應 [Sn] 引用，未記載之細節須明示不推測並請透過原文檢視器核對對應頁碼；"
    "3) 圖譜關聯僅作實體關係線索，不得冒充原文數據；條件不足或不可比較時不得混算差值或補造數值。"
)
