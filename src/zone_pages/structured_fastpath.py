"""Universal deterministic structured-table lookup, split-table stitching, and report-consistency audit.

All operations run strictly over ALREADY ACL-authorized, source-version and chunk-digest validated
passages. Zero product/filename/cell hardcoding. Every generated answer still passes through the
unchanged citation_check(), grounding(), and access.revalidate() gates; on any ambiguity or
incomplete evidence, returns None to safely fall back to the existing LLM path.
"""
from __future__ import annotations

from collections import OrderedDict
from decimal import Decimal, InvalidOperation
import re
from typing import Any

# Queries requiring open-ended reasoning, cross-product ranking, recommendations, or multimodal vision
# must NOT use the simple table-value fast path.
_OPEN_ANALYSIS_RE = re.compile(
    r"比較|差異|差距|對比|較佳|哪一個|誰比較|是否可以直接比較|可比性|改善|建議|根因|原因|為何|為什麼|趨勢|歷次|歷史"
    r"|原理|架構圖|方塊圖|外觀|圖片|原圖|附圖|照片|截圖|曲線|頻譜|場型|假設|門檻|放行|驗收簽核"
    r"|\b(?:compar\w*|versus|vs\.?|better|recommend\w*|improv\w*|root\s+cause|rca|why|trend|historical|diagram|figure|photo|image|chart|curve|spectrum|threshold|release\s+approval)\b",
    re.I,
)
_TOTAL_ROW_RE = re.compile(r"^(?:.*\b(?:total|sum)\b|合計|總計|小計)$", re.I)
_NON_SUM_HEADER_RE = re.compile(
    r"%|rate|ratio|percent|avg|average|mean|min|max|median|version|date|id|index|channel|band|bw|width|result|judgement|status|pass|fail",
    re.I,
)
_HDR_UNIT_RE = re.compile(r"[（(]\s*([A-Za-zµμ°%Ω][A-Za-z0-9µμ°%Ω/²³^._-]{0,15})\s*[）)]")
_BARE_NUM_RE = re.compile(r"(?<![A-Za-z0-9_.])[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?![A-Za-z0-9_.])")
_AUDIT_QUERY_RE = re.compile(r"不一致|矛盾|對不起來|加總|合計|總計|彙總.*細項|細項.*彙總|discrepanc|inconsisten|mismatch|contradict", re.I)
_VERSION_DATE_QUERY_RE = re.compile(r"(?:最新)?版本|日期|整體(?:測試)?結果|judgement|report\s+version", re.I)
_MISSING_QUERY_RE = re.compile(r"未量測|無數據|缺值|缺漏|空值|unmeasured|missing|no\s+data", re.I)
_VERDICT_FAIL_RE = re.compile(r"(?<![a-z])fail(?:ed)?(?![a-z])|失敗|未通過|不合格", re.I)
_VERDICT_PASS_RE = re.compile(r"(?<![a-z])pass(?:ed)?(?![a-z])|通過|合格", re.I)


def _norm(val: Any) -> str:
    return re.sub(r"\s+", " ", str(val or "")).strip().casefold()


def _parse_decimal(text: str) -> Decimal | None:
    clean = str(text or "").strip().replace(",", "")
    if not clean or "%" in clean:
        return None
    if not re.fullmatch(r"[-+]?\d+(?:\.\d+)?", clean):
        return None
    try:
        return Decimal(clean)
    except InvalidOperation:
        return None


def _doc_key(passage: dict[str, Any]) -> tuple[str, str]:
    sr = passage.get("source_reference") or {}
    return (
        str(passage.get("_source_key") or sr.get("document_id") or passage.get("source") or ""),
        str(passage.get("revision_id") or sr.get("version") or ""),
    )


def _passage_chunk_index(passage: dict[str, Any]) -> int | None:
    ci = passage.get("chunk_index")
    if isinstance(ci, int):
        return ci
    ch = passage.get("chunk")
    if isinstance(ch, dict) and isinstance(ch.get("chunk_index"), int):
        return ch["chunk_index"]
    return None


def _extract_pipe_blocks(text: str) -> list[dict[str, Any]]:
    """Extract contiguous pipe-delimited table blocks from a chunk with optional table label."""
    blocks: list[dict[str, Any]] = []
    lines = str(text or "").splitlines()
    cur_label = ""
    cur_rows: list[tuple[list[str], bool]] = []

    def flush() -> None:
        nonlocal cur_rows, cur_label
        if cur_rows:
            blocks.append({"label": cur_label, "rows": cur_rows})
            cur_rows = []
            cur_label = ""

    for ln in lines:
        s = ln.strip()
        if not s:
            flush()
            continue
        if "|" not in s:
            flush()
            if re.match(r"^(?:page-\d+-table-\d+|.+?#sub\d+)$", s, re.I) or len(s) <= 80:
                cur_label = s
            continue
        if re.fullmatch(r"[\s|:–-]+", s):
            continue
        trailing_pipe = s.endswith("|") and not s.startswith("|")
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) >= 2:
            cur_rows.append((cells, trailing_pipe))
    flush()
    return blocks


def _looks_like_header_row(cells: list[str]) -> bool:
    non_empty = [c for c in cells if c]
    if len(non_empty) < 2:
        return False
    # A header row has alphabetic/Chinese labels and is not predominantly bare numbers/pass-fail data
    numeric_cells = sum(1 for c in non_empty if _parse_decimal(c) is not None)
    if numeric_cells >= max(2, len(non_empty) // 2):
        return False
    if any(re.fullmatch(r"(?:pass|fail)", c, re.I) for c in non_empty):
        return False
    if any(re.match(r"^n?\d+[A-Z]?\s+\d+\s*MHz$", c, re.I) for c in non_empty):
        return False
    return any(re.search(r"[A-Za-z\u4e00-\u9fff]", c) for c in non_empty)


def stitch_adjacent_pipe_tables(passages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deterministically reconstruct pipe tables, stitching split rows across consecutive chunks of the same document."""
    indexed = [(i, p) for i, p in enumerate(passages or ()) if p.get("evidence_kind") == "document_fact"]
    # Group passages by document and sort by chunk_index when available
    by_doc: dict[tuple[str, str], list[tuple[int, dict[str, Any]]]] = OrderedDict()
    for i, p in indexed:
        by_doc.setdefault(_doc_key(p), []).append((i, p))

    tables: list[dict[str, Any]] = []
    for _dk, doc_items in by_doc.items():
        # Order chunks by chunk_index when present so adjacent splits align deterministically
        doc_items_sorted = sorted(
            doc_items,
            key=lambda item: (
                0 if _passage_chunk_index(item[1]) is not None else 1,
                _passage_chunk_index(item[1]) if _passage_chunk_index(item[1]) is not None else item[0],
            ),
        )
        active_table: dict[str, Any] | None = None
        prev_ci: int | None = None

        for p_idx, p in doc_items_sorted:
            ci = _passage_chunk_index(p)
            ref = f"S{p_idx + 1}"
            blocks = _extract_pipe_blocks(p.get("content") or "")
            is_consecutive = (
                active_table is not None
                and prev_ci is not None
                and ci is not None
                and ci == prev_ci + 1
            )

            for b_pos, blk in enumerate(blocks):
                rows = blk["rows"]
                if not rows:
                    continue
                first_cells, _ = rows[0]
                has_header = _looks_like_header_row(first_cells)

                # Stitch continuation block at the very start of consecutive chunk k+1
                if b_pos == 0 and is_consecutive and not has_header and active_table is not None:
                    ncols = len(active_table["headers"])
                    start_r = 0
                    if active_table.get("_pending_partial"):
                        part_cells, part_refs = active_table["_pending_partial"]
                        if len(part_cells) + len(first_cells) == ncols:
                            merged_cells = part_cells + first_cells
                            merged_refs = list(dict.fromkeys([*part_refs, ref]))
                            active_table["data_rows"].append({"cells": merged_cells, "refs": merged_refs, "page": p.get("location_label")})
                            start_r = 1
                        active_table["_pending_partial"] = None
                    for cells, trailing in rows[start_r:]:
                        if trailing and len(cells) < ncols:
                            active_table["_pending_partial"] = (cells, [active_table["header_ref"], ref])
                        elif len(cells) == ncols:
                            active_table["data_rows"].append({
                                "cells": cells,
                                "refs": list(dict.fromkeys([active_table["header_ref"], ref])),
                                "page": p.get("location_label"),
                            })
                    continue

                # Start a fresh table whenever we see a header row
                active_table = None
                if not has_header or len(rows) < 2:
                    continue
                headers = list(first_cells)
                data_start = 1
                # Merge optional second sub-header row (e.g. Theoretical* | Measured)
                if len(rows) >= 3 and len(rows[1][0]) == len(headers) and _looks_like_header_row(rows[1][0]):
                    sub = rows[1][0]
                    merged_hdr = []
                    for h, sh in zip(headers, sub):
                        if sh and sh.casefold() != h.casefold():
                            merged_hdr.append(f"{h} / {sh}" if h else sh)
                        else:
                            merged_hdr.append(h or sh)
                    headers = merged_hdr
                    data_start = 2

                col_units: dict[int, str] = {}
                for c_idx, h_txt in enumerate(headers):
                    m = _HDR_UNIT_RE.search(h_txt)
                    if m and not _BARE_NUM_RE.search(h_txt[:m.start()]):
                        col_units[c_idx] = m.group(1)

                tbl: dict[str, Any] = {
                    "label": blk["label"],
                    "source": p.get("source") or "",
                    "doc_key": _doc_key(p),
                    "header_ref": ref,
                    "header_passage_index": p_idx,
                    "location_label": p.get("location_label") or "",
                    "headers": headers,
                    "col_units": col_units,
                    "data_rows": [],
                    "_pending_partial": None,
                }
                ncols = len(headers)
                for cells, trailing in rows[data_start:]:
                    if trailing and len(cells) < ncols:
                        tbl["_pending_partial"] = (cells, [ref])
                    elif len(cells) == ncols:
                        tbl["data_rows"].append({"cells": cells, "refs": [ref], "page": p.get("location_label")})
                tables.append(tbl)
                active_table = tbl

            prev_ci = ci

    for t in tables:
        t.pop("_pending_partial", None)
    return tables


def detect_table_summary_discrepancies(passages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detect deterministic arithmetic mismatches between detail rows and a Total/Sum row in any authorized pipe table."""
    tables = stitch_adjacent_pipe_tables(passages)
    findings: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()

    for tbl in tables:
        rows = tbl["data_rows"]
        if len(rows) < 3:
            continue
        total_idx = None
        for r_idx in range(len(rows) - 1, 0, -1):
            first = str(rows[r_idx]["cells"][0] or "").strip()
            if _TOTAL_ROW_RE.match(first):
                total_idx = r_idx
                break
        if total_idx is None or total_idx < 2:
            continue

        detail_rows = [r for r in rows[:total_idx] if str(r["cells"][0] or "").strip() and not _TOTAL_ROW_RE.match(str(r["cells"][0] or "").strip())]
        if len(detail_rows) < 2:
            continue
        total_row = rows[total_idx]
        total_label = str(total_row["cells"][0]).strip()

        for col_idx in range(1, len(tbl["headers"])):
            header = tbl["headers"][col_idx]
            if not header or _NON_SUM_HEADER_RE.search(header):
                # Allow count/failed/passed/executed/hour columns even if header contains 'passed'/'failed'
                if not re.search(r"executed|cases|count|hour|bug|issue|critical|major|medium|minor|數|量|件|時", header, re.I):
                    continue
                if re.search(r"%|rate|ratio|percent|率", header, re.I):
                    continue

            total_val = _parse_decimal(total_row["cells"][col_idx])
            if total_val is None:
                continue
            detail_vals: list[tuple[str, Decimal]] = []
            ok = True
            for dr in detail_rows:
                dv = _parse_decimal(dr["cells"][col_idx])
                if dv is None:
                    ok = False
                    break
                detail_vals.append((str(dr["cells"][0]).strip(), dv))
            if not ok or len(detail_vals) < 2:
                continue

            expected = sum((v for _, v in detail_vals), Decimal("0"))
            if expected != total_val:
                key = (tbl["header_ref"], header.casefold(), total_label.casefold())
                if key in seen:
                    continue
                seen.add(key)
                def _fmt_dec(d: Decimal) -> str:
                    s = format(d, "f")
                    return s.rstrip("0").rstrip(".") if "." in s else s

                findings.append({
                    "passage_index": tbl["header_passage_index"],
                    "ref": tbl["header_ref"],
                    "refs": list(dict.fromkeys(total_row["refs"])),
                    "source": tbl["source"],
                    "location_label": tbl["location_label"],
                    "table_label": tbl["label"],
                    "column": header,
                    "detail_items": [(lbl, _fmt_dec(v)) for lbl, v in detail_vals],
                    "expected_sum": _fmt_dec(expected),
                    "reported_total": _fmt_dec(total_val),
                    "total_row_label": total_label,
                })
    return findings


def _query_structured_filters(question: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    q = question or ""
    q_low = q.casefold()
    # Discover available sheet names from records dynamically (zero hardcoding)
    sheets_avail = sorted({
        str((r.get("source_cell") or {}).get("sheet") or "").strip()
        for r in records
        if str((r.get("source_cell") or {}).get("sheet") or "").strip()
    }, key=len, reverse=True)
    matched_sheets = [s for s in sheets_avail if s.casefold() in q_low]

    attens = [f"{m.group(1)}db" for m in re.finditer(r"(?<![a-z0-9])(\d+(?:\.\d+)?)\s*dB(?![a-z0-9])", q, re.I)]
    bws = [
        f"{m.group(1)}{m.group(2).lower()}"
        for m in re.finditer(r"(?<![a-z0-9])(\d+(?:\.\d+)?)\s*(MHz|GHz|kHz|M)(?![a-z0-9])", q, re.I)
    ]
    dirs = []
    if re.search(r"(?<![a-z0-9])TX(?![a-z0-9])", q, re.I):
        dirs.append("tx")
    if re.search(r"(?<![a-z0-9])RX(?![a-z0-9])", q, re.I):
        dirs.append("rx")
    return {
        "sheets": matched_sheets,
        "attens": list(dict.fromkeys(attens)),
        "bws": list(dict.fromkeys(bws)),
        "dirs": dirs,
        "asks_missing": bool(_MISSING_QUERY_RE.search(q)),
    }


def _record_matches_filters(rec: dict[str, Any], flt: dict[str, Any]) -> bool:
    sc = rec.get("source_cell") or {}
    cond = rec.get("conditions") or {}
    sheet = str(sc.get("sheet") or "").strip().casefold()
    if flt["sheets"] and sheet not in {s.casefold() for s in flt["sheets"]}:
        return False

    if flt["attens"]:
        cfg_blob = " ".join(
            [str(rec.get("metric") or "")]
            + [str(x) for x in (cond.get("test_configuration") or [])]
            + [str(q.get("quote") or "") for q in (cond.get("evidence_quotes") or []) if isinstance(q, dict)]
        ).casefold()
        if not any(
            (a in cfg_blob.replace(" ", "") or f"attenuation:{a}" in cfg_blob.replace(" ", ""))
            for a in flt["attens"]
        ):
            return False

    if flt["bws"]:
        rec_bws = {str(x).strip().casefold().replace(" ", "") for x in (cond.get("bandwidth") or [])}
        if not any(b in rec_bws for b in flt["bws"]):
            return False

    if flt["dirs"]:
        m_low = str(rec.get("metric") or "").casefold()
        t_cfg = {str(x).strip().casefold() for x in (cond.get("test_configuration") or [])}
        if not any((re.search(rf"(?<![a-z0-9]){d}(?![a-z0-9])", m_low) or d in t_cfg) for d in flt["dirs"]):
            return False

    return True


def _try_structured_table_lookup(
    question: str,
    passages: list[dict[str, Any]],
    *,
    allow_stage3d_trial: bool = False,
) -> dict[str, Any] | None:
    if _OPEN_ANALYSIS_RE.search(question or ""):
        return None
    from .facts import structured_evidence_records

    records = structured_evidence_records(passages, include_unresolved=True, allow_stage3d_trial=allow_stage3d_trial)
    if not records:
        return None

    # Keep only resolved values and explicit missing-marker cells
    usable = [
        r for r in records
        if r.get("status") == "resolved" or r.get("unresolved_reason") == "missing_or_unmeasured_marker"
    ]
    if not usable:
        return None

    flt = _query_structured_filters(question, usable)
    # Require at least 2 explicit structured criteria (e.g., sheet+bw or atten+bw or sheet+atten) so broad questions still use LLM
    specificity = int(bool(flt["sheets"])) + int(bool(flt["attens"])) + int(bool(flt["bws"]))
    if specificity < 2:
        return None

    matched = [r for r in usable if _record_matches_filters(r, flt)]
    if not matched:
        return None

    # Must belong to a single authorized document (never mix two products in simple lookup)
    doc_ids = {
        str((r.get("source") or r.get("source_version") or {}).get("document_id") or "")
        for r in matched
    }
    if len(doc_ids) != 1:
        return None

    resolved_count = sum(1 for r in matched if r.get("status") == "resolved")
    if resolved_count < 2:
        return None

    # Group by (sheet, row_entity) preserving sheet row order
    grouped: OrderedDict[tuple[str, str], dict[str, Any]] = OrderedDict()
    all_units: set[str] = set()
    used_refs: list[int] = []
    for r in matched:
        sc = r.get("source_cell") or {}
        cond = r.get("conditions") or {}
        sheet = str(sc.get("sheet") or "").strip()
        ch = (cond.get("channel") or [None])[0]
        band = (cond.get("band") or [None])[0]
        row_label = f"Channel {ch}" if ch else (str(band) if band else f"Row {sc.get('row')}")
        gkey = (sheet, row_label)
        entry = grouped.setdefault(gkey, {"sheet": sheet, "row_label": row_label, "row_num": sc.get("row") or 0, "metrics": OrderedDict(), "cells": [], "refs": []})
        p_idx = int(r["passage_index"])
        if p_idx not in used_refs:
            used_refs.append(p_idx)
        ref_str = f"S{p_idx + 1}"
        if ref_str not in entry["refs"]:
            entry["refs"].append(ref_str)

        cell_addr = ((sc.get("cell") or {}).get("cell")) if isinstance(sc.get("cell"), dict) else None
        if cell_addr and cell_addr not in entry["cells"]:
            entry["cells"].append(cell_addr)

        # Normalize concise column name (TX / RX / leaf header)
        hpath = sc.get("header_path") or []
        col_name = str(hpath[-1]).strip() if hpath else str(r.get("metric") or "").split("/")[-1].strip()
        if r.get("status") == "resolved":
            unit = str(r.get("unit") or "").strip()
            if unit:
                all_units.add(unit)
            entry["metrics"][col_name] = {
                "resolved": True,
                "value": str(r.get("value")),
                "unit": unit,
                "cell": cell_addr,
                "ref": ref_str,
            }
        else:
            raw_m = str(r.get("raw_value") or "-").strip() or "-"
            entry["metrics"][col_name] = {
                "resolved": False,
                "raw": raw_m,
                "cell": cell_addr,
                "ref": ref_str,
            }

    if len(grouped) < 2:
        return None

    # Sort rows by original spreadsheet row number
    ordered_rows = sorted(grouped.values(), key=lambda x: (x["sheet"], x["row_num"]))
    primary_ref = f"S{used_refs[0] + 1}"
    p0 = passages[used_refs[0]]
    p0_content = str(p0.get("content") or "")
    cond_tags = []
    if flt["sheets"] and any(s.casefold() in p0_content.casefold() for s in flt["sheets"]):
        cond_tags.append("／".join(flt["sheets"]))
    if flt["attens"] and any(a in p0_content.casefold().replace(" ", "") for a in flt["attens"]):
        cond_tags.append("／".join(a.replace("db", "dB") for a in flt["attens"]))
    if flt["bws"] and any(b in p0_content.casefold().replace(" ", "") for b in flt["bws"]):
        cond_tags.append("／".join(b.upper() if b.endswith("m") else b for b in flt["bws"]))
    cond_header = ("（" + " ".join(cond_tags) + "）") if cond_tags else ""

    lines: list[str] = [f"依已授權文件結構化表格證據{cond_header}整理如下 [{primary_ref}]："]
    missing_rows: list[str] = []
    for row in ordered_rows:
        parts = []
        row_missing = True
        for col_name, info in row["metrics"].items():
            if info["resolved"]:
                row_missing = False
                u_txt = f" {info['unit']}" if info["unit"] else ""
                parts.append(f"{col_name} = {info['value']}{u_txt}")
            else:
                parts.append(f"{col_name} = {info['raw']}（未量測）")
        loc_tag = f"（{row['sheet']}!{'/'.join(row['cells'])}）" if (row["sheet"] and row["cells"]) else ""
        refs_tag = "".join(f"[{rf}]" for rf in row["refs"])
        lines.append(f"- {row['row_label']}：{', '.join(parts)}{loc_tag} {refs_tag}")
        if row_missing:
            missing_rows.append(f"{row['row_label']}{loc_tag}")

    if flt["asks_missing"]:
        if missing_rows:
            lines.append(f"\n未量測／無數據項目：{'、'.join(missing_rows)}（原表保留缺值標記 `-`，不推測或補造數值） [{primary_ref}]。")
        else:
            lines.append(f"\n上述條件下所有列出項目皆有量測數值，無未量測項目 [{primary_ref}]。")

    # Deterministic sibling follow-ups from other conditions present in the same document
    followups: list[str] = []
    same_doc_records = [
        r for r in usable
        if str((r.get("source") or r.get("source_version") or {}).get("document_id") or "") in doc_ids
    ]
    other_bws = sorted({
        str(b) for r in same_doc_records
        for b in ((r.get("conditions") or {}).get("bandwidth") or [])
        if b and b.casefold() not in set(flt["bws"])
    })
    other_sheets = sorted({
        str((r.get("source_cell") or {}).get("sheet") or "").strip()
        for r in same_doc_records
        if str((r.get("source_cell") or {}).get("sheet") or "").strip()
        and str((r.get("source_cell") or {}).get("sheet") or "").strip().casefold() not in {s.casefold() for s in flt["sheets"]}
    })
    src_short = re.sub(r"\.[^.]+$", "", str(p0.get("source") or "")).split("-")[0]
    if other_bws and flt["sheets"]:
        followups.append(f"{src_short} 在 {flt['sheets'][0]} {' '.join(a.replace('db','dB') for a in flt['attens'])} {other_bws[0]} 條件下各 Channel 的 Throughput 數據為何？".replace("  ", " "))
    if other_sheets:
        followups.append(f"{src_short} 在 {other_sheets[0]} 與 {flt['sheets'][0] if flt['sheets'] else '其他工作表'} 的測試條件與數據是否可直接比較？")

    return {
        "method": "stage3b_structured_fastpath",
        "answer_main": "\n".join(lines),
        "cited_indices": used_refs,
        "followups": followups[:2],
        "matched_rows": len(ordered_rows),
        "resolved_values": resolved_count,
    }


def _try_split_table_verdict_fastpath(question: str, passages: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Deterministic row filter over stitched cross-chunk pipe tables (e.g., listing Fail/Pass bands with Baseline & Measured values)."""
    q = question or ""
    if _OPEN_ANALYSIS_RE.search(q) or _AUDIT_QUERY_RE.search(q):
        return None
    want_fail = bool(_VERDICT_FAIL_RE.search(q))
    want_pass = bool(_VERDICT_PASS_RE.search(q))
    if want_fail == want_pass:  # Must clearly ask for either Fail or Pass rows
        return None
    target_verdict = "fail" if want_fail else "pass"

    tables = stitch_adjacent_pipe_tables(passages)
    if not tables:
        return None

    # Score candidate tables that have a Result/Judgement column AND quantitative measurement columns
    q_tokens = [t.casefold() for t in re.findall(r"[A-Za-z][A-Za-z0-9]+", q) if len(t) >= 2]
    best_tbl = None
    best_score = -1
    for tbl in tables:
        res_col = next((i for i, h in enumerate(tbl["headers"]) if re.search(r"\b(?:result|judgement|status)\b|結果|判定", h, re.I)), None)
        if res_col is None or not tbl["col_units"]:
            continue
        matching_rows = [
            r for r in tbl["data_rows"]
            if str(r["cells"][res_col] or "").strip().casefold() == target_verdict
        ]
        if not matching_rows:
            continue
        hdr_blob = " ".join(tbl["headers"]).casefold() + " " + tbl["label"].casefold()
        p_txt = str(passages[tbl["header_passage_index"]].get("content") or "").casefold()
        score = sum(3 for t in q_tokens if t in hdr_blob) + sum(1 for t in q_tokens if t in p_txt)
        # Prefer tables with explicit measurement rows (multiple rows + units)
        if len(tbl["data_rows"]) >= 5:
            score += 4
        if score > best_score:
            best_score = score
            best_tbl = (tbl, res_col, matching_rows)

    if best_tbl is None:
        return None

    tbl, res_col, matching_rows = best_tbl
    headers = tbl["headers"]
    col_units = tbl["col_units"]

    # Pick key display columns: col 0 (item/band) + any Baseline/Measurement/Throughput columns + Result column
    key_cols = [0]
    for ci in range(1, len(headers)):
        if ci == res_col:
            continue
        h_low = headers[ci].casefold()
        if re.search(r"baseline|ip\s+throughput|measurement|throughput|rx|tx|dl|ul", h_low):
            key_cols.append(ci)
    if len(key_cols) == 1:
        key_cols.extend(ci for ci in range(1, len(headers)) if ci != res_col and ci in col_units)
    key_cols.append(res_col)

    hdr_content = str(passages[tbl["header_passage_index"]].get("content") or "")
    loc_nums = re.findall(r"\d+", tbl["location_label"])
    loc_tag = f"（{tbl['location_label']}）" if (tbl["location_label"] and all(n in hdr_content for n in loc_nums)) else ""
    used_indices: list[int] = []
    lines: list[str] = [
        f"依已授權文件表格{loc_tag}篩選判定為 **{target_verdict.upper()}** 之項目如下 [{tbl['header_ref']}]：",
    ]
    for row in matching_rows:
        item_name = str(row["cells"][key_cols[0]] or "").strip()
        field_parts = []
        for c in key_cols[1:]:
            col_lbl = re.sub(r"\s*:\s*.*$", "", headers[c]).strip()
            val = str(row["cells"][c] or "").strip()
            u = col_units.get(c)
            if u and _parse_decimal(val) is not None and not re.search(rf"{re.escape(u)}$", val, re.I):
                val = f"{val} {u}"
            field_parts.append(f"{col_lbl} = {val}")
        refs_ordered = list(dict.fromkeys(row["refs"]))
        for rf in refs_ordered:
            idx = int(rf[1:]) - 1
            if idx not in used_indices:
                used_indices.append(idx)
        lines.append(f"- **{item_name}**：{'，'.join(field_parts)} " + "".join(f"[{rf}]" for rf in refs_ordered))

    followups = [
        f"這份報告中同表格判定為 {'Pass' if want_fail else 'Fail'} 的其他頻段數據為何？",
        "上述未達 Baseline 項目的測試環境與硬體／韌體版本條件是什麼？",
    ]
    return {
        "method": "stage3b_split_table_filter_fastpath",
        "answer_main": "\n".join(lines),
        "cited_indices": used_indices,
        "followups": followups,
        "matched_rows": len(matching_rows),
    }


def _try_report_audit_fastpath(question: str, passages: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Deterministic report version/date/result + summary-vs-detail arithmetic contradiction audit."""
    q = question or ""
    if not _AUDIT_QUERY_RE.search(q):
        return None
    discrepancies = detect_table_summary_discrepancies(passages)
    if not discrepancies:
        return None

    used_indices: list[int] = []
    lines: list[str] = []

    # 1. Extract report version / date / overall judgement if requested
    if _VERSION_DATE_QUERY_RE.search(q):
        meta_found = None
        for idx, p in enumerate(passages):
            if p.get("evidence_kind") != "document_fact":
                continue
            txt = str(p.get("content") or "")
            # Look for structured Result table: Report Version | Date | Author | Subject | Judgement
            m = re.search(
                r"Report\s+Version\s+Date\s+Author\s+Subject\s+Judgement\s*\n+\s*([0-9]+(?:\.[0-9]+)*)\s+(\d{4}/\d{1,2}/\d{1,2})\s+([^\n]+?)\s+(Pass|Fail)\b",
                txt,
                re.I,
            )
            if m:
                meta_found = {
                    "idx": idx,
                    "ref": f"S{idx + 1}",
                    "loc": p.get("location_label") or "",
                    "version": m.group(1).strip(),
                    "date": m.group(2).strip(),
                    "judgement": m.group(4).strip(),
                }
                break
        if meta_found is None:
            # Fallback to pipe-table version/date/judgement row if present
            for tbl in stitch_adjacent_pipe_tables(passages):
                h_low = [h.casefold() for h in tbl["headers"]]
                v_c = next((i for i, h in enumerate(h_low) if "version" in h), None)
                d_c = next((i for i, h in enumerate(h_low) if "date" in h), None)
                j_c = next((i for i, h in enumerate(h_low) if "judgement" in h or "result" in h), None)
                if v_c is not None and d_c is not None and j_c is not None and tbl["data_rows"]:
                    r0 = tbl["data_rows"][0]
                    meta_found = {
                        "idx": tbl["header_passage_index"],
                        "ref": tbl["header_ref"],
                        "loc": tbl["location_label"],
                        "version": r0["cells"][v_c],
                        "date": r0["cells"][d_c],
                        "judgement": r0["cells"][j_c],
                    }
                    break
        if meta_found is not None:
            used_indices.append(meta_found["idx"])
            lines.append("### 報告版本、日期與整體測試結果")
            lines.append(
                f"- 最新報告版本：`{meta_found['version']}`，日期：`{meta_found['date']}`，整體測試結果：`{meta_found['judgement']}` [{meta_found['ref']}]。"
            )
            lines.append("")

    # 2. Report deterministic summary-vs-detail inconsistencies without altering original document values
    lines.append("### 彙總與細項統計不一致檢核")
    for d in discrepancies:
        if d["passage_index"] not in used_indices:
            used_indices.append(d["passage_index"])
        detail_desc = "、".join(f"{lbl} 為 {val}" for lbl, val in d["detail_items"])
        expr = " + ".join(val for _, val in d["detail_items"])
        ref_str = "".join(f"[{rf}]" for rf in d["refs"])
        p_txt = str(passages[d["passage_index"]].get("content") or "")
        d_nums = re.findall(r"\d+", str(d.get("location_label") or ""))
        d_loc = f"（{d['location_label']}）" if (d.get("location_label") and all(n in p_txt for n in d_nums)) else ""
        lines.append(
            f"- **{d['column']}**{d_loc}：分項列載 {detail_desc}（分項算術合計為 {expr}），"
            f"但彙總列 `{d['total_row_label']}` 原文記載為 `{d['reported_total']}`，與分項加總不一致 {ref_str}。"
        )
    lines.append(f"- 註：以上僅指出原始表格中分項與彙總列之數值不一致，保留原報告記載內容，不自行修正原始數據或推定其他結論 [{discrepancies[0]['refs'][0]}]。")

    followups = [
        "這份報告中實際判定為 Fail 的測試細項與量測數值有哪些？",
        "這份報告記載的 DUT 硬體與韌體版本資訊是什麼？",
    ]
    return {
        "method": "stage3b_report_audit_fastpath",
        "answer_main": "\n".join(lines),
        "cited_indices": used_indices,
        "followups": followups,
        "discrepancies": len(discrepancies),
    }


def try_structured_fastpath(
    question: str,
    passages: list[dict[str, Any]],
    plan: dict[str, Any] | None = None,
    *,
    allow_stage3d_trial: bool = False,
) -> dict[str, Any] | None:
    """Try bounded deterministic structured fast paths; return None on any ambiguity to safely use LLM."""
    if not passages or not plan:
        return None
    if plan.get("general_only") or plan.get("denied") or plan.get("direct"):
        return None
    if plan.get("strategy") in {"public_technical", "system_time", "live_business"}:
        return None
    if plan.get("requires_product_report"):
        return None

    # 1. Explicit report version/date + summary-vs-detail contradiction audit
    audit = _try_report_audit_fastpath(question, passages)
    if audit is not None:
        return audit

    # 2. Explicit structured table lookup (verified Stage 3B structured_evidence)
    lookup = _try_structured_table_lookup(question, passages, allow_stage3d_trial=allow_stage3d_trial)
    if lookup is not None:
        return lookup

    # 3. Explicit Pass/Fail filtered row lookup over cross-chunk stitched pipe tables
    verdict = _try_split_table_verdict_fastpath(question, passages)
    if verdict is not None:
        return verdict

    return None
