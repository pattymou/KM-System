"""Deterministic Stage 4B (reservation availability) & Stage 4C (verification case progress) live handlers.

All responses are strictly derived from CSIT authoritative M2M v2 APIs with 0 LLM calls,
zero external egress, and strict Fail-Closed handling on unavailability or inconsistencies.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re
from zoneinfo import ZoneInfo

from ..knowledge_access import AccessDenied, current_access
from .tools import taipei_time

TAIPEI = ZoneInfo('Asia/Taipei')

_AVAILABILITY_LABELS = {
    'Available': '可預約（查詢時段全段空檔）',
    'PartiallyAvailable': '部分時段可預約（存在部分空檔）',
    'FullyBooked': '已約滿（查詢時段無可用空檔）',
    'NotBookable': '不可預約（設備主檔狀態非可借用）',
    'FixedInEnvironment': '不可單機預約（設備固定於測試環境，請改查所屬環境）',
    'NotReady': '環境未就緒（不可預約）',
    'UnableToConfirm': '無法確認是否可預約（Fail-Closed，不得視為可預約）',
}

_REASON_LABELS = {
    'fixed_in_environment_direct_reservation_forbidden': '設備固定於測試環境，禁止直接單機預約',
    'overdue_unreturned_device_unknown_return_time': '設備逾期未歸還且實際歸還時間未知，無法推估空檔',
    'overdue_unreturned_member_device_unknown_return_time': '環境成員設備逾期未歸還且實際歸還時間未知，無法推估空檔',
    'conflicting_borrowed_records': '存在相互衝突之借出紀錄，無法確認',
    'invalid_reservation_timestamp': '權威預約時間戳格式異常，無法確認',
    'authoritative_availability_mismatch': '權威可用性檢核結果不一致，無法確認',
    'overlapping_reservations_exist': '查詢時段內存在重疊預約',
    'overlapping_member_reservations_exist': '查詢時段內存在成員設備重疊預約',
    'window_fully_occupied': '查詢時段已完全被預約佔用',
}

_RES_STATUS_LABELS = {
    'Pending': '待審核 (Pending)',
    'Approved': '已核准 (Approved)',
    'Borrowed': '已借出 (Borrowed)',
}

_RES_MODE_LABELS = {
    'Direct': '單機預約',
    'Environment': '環境預約',
}

_APP_STATUS_LABELS = {
    'Draft': '草稿 (Draft)',
    'Submitted': '已送出／待受理 (Submitted)',
    'Returned': '已退回 (Returned)',
    'Accepted': '已受理 (Accepted)',
    'Rejected': '已拒絕 (Rejected)',
}

_CASE_STATUS_LABELS = {
    'Open': '執行中 (Open)',
    'Hold': '暫停中 (Hold)',
    'Close': '已結案 (Close)',
}

_TASK_STATUS_LABELS = {
    'Open': '進行中 (Open)',
    'Hold': '暫停 (Hold)',
    'Close': '已完成 (Close)',
}


def _cell(value) -> str:
    return str(value if value is not None else '').replace('|', '\\|').replace('\n', ' ').replace('\r', ' ')


def _taipei_range(start_utc: str, end_utc: str) -> str:
    return f'{taipei_time(start_utc)} ～ {taipei_time(end_utc)}'


def _duration_text(minutes: float | int) -> str:
    mins = int(round(float(minutes)))
    if mins >= 60 and mins % 60 == 0:
        return f'{mins // 60} 小時'
    if mins >= 60:
        return f'{mins // 60} 小時 {mins % 60} 分鐘'
    return f'{mins} 分鐘'


def _format_reason(reason: str) -> str:
    if reason.startswith('master_status_not_bookable:'):
        status = reason.split(':', 1)[1]
        return f'設備主檔狀態為「{status}」（非可借用）'
    if reason.startswith('readiness:'):
        return f'環境就緒問題（{reason.split(":", 1)[1]}）'
    return _REASON_LABELS.get(reason, reason)


def _format_borrower(borrower: dict | None) -> str:
    if not borrower:
        return '無'
    parts = [borrower['borrowerName']]
    if borrower.get('borrowerDepartment'):
        parts[0] += f'（{borrower["borrowerDepartment"]}）'
    if borrower.get('reservationNo'):
        parts.append(f'預約單號：{borrower["reservationNo"]}')
    if borrower.get('borrowedAtUtc'):
        parts.append(f'借出：{taipei_time(borrower["borrowedAtUtc"])}')
    if borrower.get('plannedEndUtc'):
        parts.append(f'預計歸還：{taipei_time(borrower["plannedEndUtc"])}')
    if borrower.get('isOverdue'):
        parts.append('【逾期未歸還】')
    return '；'.join(parts)


def _format_slots_and_blocks(dto: dict) -> list[str]:
    lines: list[str] = []
    # 1. Available slots (ONLY when confirmationStatus == Confirmed and isReservable is not None)
    slots = dto.get('availableSlots') or []
    total_slots = dto.get('totalAvailableSlotCount', len(slots))
    slots_trunc = bool(dto.get('availableSlotsTruncated'))
    if dto.get('confirmationStatus') == 'UnableToConfirm' or dto.get('isReservable') is None:
        lines.append('- **可用預約空檔**：無法確認（依 Fail-Closed 原則，不宣稱存在可預約空檔）。')
    elif not slots:
        lines.append('- **可用預約空檔**：無（0 筆）。')
    else:
        lines.append(f'- **可用預約空檔**（共 {total_slots} 筆）：')
        for s in slots:
            lines.append(f'  - {_taipei_range(s["startUtc"], s["endUtc"])}（{_duration_text(s["durationMinutes"])}）')
        if slots_trunc:
            lines.append(f'  - **注意（清單已截斷）**：僅顯示前 {len(slots)} 筆／共 {total_slots} 筆可用空檔，**未完整列出**，請縮小查詢時間區間。')

    # 2. Blocking reservations
    blocks = dto.get('blockingReservations') or []
    total_blocks = dto.get('totalBlockingReservationCount', len(blocks))
    blocks_trunc = bool(dto.get('blockingReservationsTruncated'))
    if not blocks:
        lines.append('- **阻擋／重疊預約**：無（0 筆）。')
    else:
        lines.append(f'- **阻擋／重疊預約**（共 {total_blocks} 筆）：')
        for b in blocks:
            overdue_tag = '【逾期未歸還】' if b.get('isOverdue') else ''
            st_lbl = _RES_STATUS_LABELS.get(b['reservationStatus'], b['reservationStatus'])
            mode_lbl = _RES_MODE_LABELS.get(b['reservationMode'], b['reservationMode'])
            devs = '、'.join(
                f'{d["equipmentName"]}({d["equipmentId"]})' for d in (b.get('conflictingEquipment') or [])
            )
            dev_part = f'；影響設備：{devs}' if devs else ''
            lines.append(
                f'  - `{b["reservationNo"]}`｜{st_lbl}｜{mode_lbl}｜{_taipei_range(b["startUtc"], b["endUtc"])}{overdue_tag}{dev_part}'
            )
        if blocks_trunc:
            lines.append(f'  - **注意（清單已截斷）**：僅顯示前 {len(blocks)} 筆／共 {total_blocks} 筆阻擋預約，**未完整列出**。')
    return lines


def format_equipment_availability(dto: dict) -> str:
    name = dto['equipmentName'] + (f'（{dto["model"]}）' if dto.get('model') else '')
    avail_lbl = _AVAILABILITY_LABELS.get(dto['availabilityStatus'], dto['availabilityStatus'])
    usage_lbl = '使用中 (InUse)' if dto['usageStatus'] == 'InUse' else '未使用 (Idle)'
    if dto.get('hasOverdueUnreturned'):
        usage_lbl += '【逾期未歸還】'
    master_lbl = dto['authoritativeStatus'] + ('（主檔可借用）' if dto['isMasterStatusBookable'] else '（主檔不可借用）')
    if dto.get('isFixedInEnvironment'):
        env_name = dto.get('fixedEnvironmentName') or str(dto.get('fixedEnvironmentId') or '所屬環境')
        master_lbl += f'；固定於測試環境：{env_name}'

    lines = [
        f'### 設備預約時段查詢：{name}（`{dto["equipmentId"]}`）',
        f'- **查詢區間**：{_taipei_range(dto["fromUtc"], dto["toUtc"])}（Asia/Taipei）',
        f'- **預約狀態判定**：**{avail_lbl}**（`{dto["availabilityStatus"]}`／確認狀態：`{dto["confirmationStatus"]}`）',
        f'- **設備主檔狀態**：{master_lbl}',
        f'- **設備保管人**：{dto["custodian"]}',
        f'- **目前使用狀態**：{usage_lbl}',
        f'- **實際借用人**：{_format_borrower(dto.get("currentBorrower"))}',
    ]
    if dto.get('blockingReasons'):
        reasons_str = '；'.join(_format_reason(r) for r in dto['blockingReasons'])
        lines.append(f'- **限制／阻擋原因**：{reasons_str}')
    lines.extend(_format_slots_and_blocks(dto))
    lines.append('')
    lines.append(
        f'查核時間：{taipei_time(dto["checkedAtUtc"])}（Asia/Taipei） · 資料來源：CSIT 權威預約時段 API（僅供查詢，不執行預約或變更設備狀態）。'
    )
    return '\n'.join(lines)


def format_environment_search(page: dict) -> str:
    items = page.get('items') or []
    if not items:
        return (
            '權威查詢成功，目前 CSIT 沒有任何符合條件的測試環境群組資料（0 筆）。\n\n'
            f'查核時間：{taipei_time(page["checkedAtUtc"])}（Asia/Taipei） · 資料來源：CSIT 權威環境清單 API。'
        )
    lines = [
        '| 環境代碼 | 環境名稱 | 地點 | 環境狀態 | 就緒狀態 | 設備到位／總數 |',
        '| --- | --- | --- | --- | --- | --- |',
    ]
    for it in items:
        lines.append(
            f'| {_cell(it["environmentCode"])} | {_cell(it["environmentName"])} | {_cell(it["site"])} '
            f'| {_cell(it["environmentStatus"])} | {_cell(it["readinessStatus"])} '
            f'| {it["presentEquipmentCount"]} / {it["equipmentCount"]} |'
        )
    if page.get('hasMore'):
        lines.append('\n**注意**：結果超過單頁上限，尚有更多環境未顯示，請加上環境名稱或代碼縮小查詢範圍。')
    lines.append(
        f'\n查核時間：{taipei_time(page["checkedAtUtc"])}（Asia/Taipei） · 資料來源：CSIT 權威環境清單 API。'
    )
    return '\n'.join(lines)


def format_environment_availability(dto: dict) -> str:
    avail_lbl = _AVAILABILITY_LABELS.get(dto['availabilityStatus'], dto['availabilityStatus'])
    lines = [
        f'### 測試環境預約時段查詢：{dto["environmentName"]}（`{dto["environmentCode"]}`／{dto["site"]}）',
        f'- **查詢區間**：{_taipei_range(dto["fromUtc"], dto["toUtc"])}（Asia/Taipei）',
        f'- **預約狀態判定**：**{avail_lbl}**（`{dto["availabilityStatus"]}`／確認狀態：`{dto["confirmationStatus"]}`）',
        f'- **環境／就緒狀態**：{dto["environmentStatus"]} ／ {dto["readinessStatus"]}（成員設備到位 {dto["presentEquipmentCount"]}/{dto["equipmentCount"]}、使用中 {dto["inUseEquipmentCount"]}）',
    ]
    if dto.get('hasOverdueUnreturned'):
        lines.append('- **逾期警示**：環境內有成員設備逾期未歸還。')
    if dto.get('blockingReasons'):
        lines.append('- **限制／阻擋原因**：' + '；'.join(_format_reason(r) for r in dto['blockingReasons']))
    if dto.get('readinessIssues'):
        lines.append('- **環境未就緒明細**：')
        for iss in dto['readinessIssues']:
            eq_part = f'{iss["equipmentName"]}({iss["equipmentId"]})' if iss.get('equipmentId') else ''
            st_part = f'[{iss["authoritativeStatus"]}]' if iss.get('authoritativeStatus') else ''
            lines.append(f'  - {iss["issueType"]} {eq_part}{st_part}：{iss["message"]}')
    lines.extend(_format_slots_and_blocks(dto))
    members = dto.get('memberEquipment') or []
    if members:
        lines.append(f'- **成員設備摘要**（共 {dto["totalMemberEquipmentCount"]} 台）：')
        for m in members[:20]:
            use_txt = '使用中' if m['isInUse'] else '未使用'
            if m.get('hasOverdueUnreturned'):
                use_txt += '【逾期未歸還】'
            in_env = '在環境內' if m['isInEnvironment'] else '未到位'
            lines.append(
                f'  - `{m["equipmentId"]}` {m["equipmentName"]}｜主檔：{m["authoritativeStatus"]}｜{in_env}｜{use_txt}｜保管人：{m.get("custodian") or "未設定"}｜實際借用人：{_format_borrower(m.get("currentBorrower"))}'
            )
        if dto.get('memberEquipmentTruncated') or len(members) > 20:
            lines.append(f'  - **注意（成員設備清單已截斷）**：總計 {dto["totalMemberEquipmentCount"]} 台，未完整列出。')
    lines.append('')
    lines.append(
        f'查核時間：{taipei_time(dto["checkedAtUtc"])}（Asia/Taipei） · 資料來源：CSIT 權威環境預約時段 API（僅供查詢，不執行預約或變更狀態）。'
    )
    return '\n'.join(lines)


def _extract_reservation_entities(question: str) -> list[str]:
    """Extract clean equipment/environment target identifiers from a reservation question."""
    text = question.split('接續問題：')[-1] if '接續問題：' in question else question
    # Prefer explicit CSIT equipment IDs if present
    explicit_ids = re.findall(r'\b(?:DEV-KM-[A-Za-z0-9_-]+|SYNTH-EQ-[A-Za-z0-9_-]+|A-DEMO-[A-Za-z0-9_-]+|EQ-[A-Za-z0-9_-]+)\b', text)
    if explicit_ids:
        return list(dict.fromkeys(explicit_ids))
    # Strip leading verbs and trailing date/reservation words
    cleaned = re.sub(r'^(?:請|幫我|查詢|查一下|確認|查|問|我想預約|我想借|請問)+', '', text).strip()
    cleaned = re.sub(r'(?:\d{4}[-/年]\d{1,2}[-/月]\d{1,2}日?|\d{1,2}[/月]\d{1,2}日?)\s*(?:到|至|~|～|-|—|–)?\s*(?:\d{4}[-/年]\d{1,2}[-/月]\d{1,2}日?|\d{1,2}[/月]\d{1,2}日?)?', ' ', cleaned)
    cleaned = re.sub(r'(?:上午|早上|中午|下午|晚上)?\s*\d{1,2}(?::\d{2}|點(?:半|\d{1,2}分?)?)\s*(?:到|至|~|～|-|—|–)\s*(?:上午|早上|中午|下午|晚上)?\s*\d{1,2}(?::\d{2}|點(?:半|\d{1,2}分?)?)', ' ', cleaned)
    cleaned = re.split(
        r'明天|今天|後天|昨天|下週|下周|本週|本周|這週|這周|下個月|下月|tomorrow|today|'
        r'是否|有沒有|可不可以|能不能|可否|可以|能|有沒有空|空檔|預約|預定|借用|幾點|時段|狀態|列表|清單|有哪些',
        cleaned, maxsplit=1, flags=re.I,
    )[0].strip(' 的：:？?，,、')
    cleaned = re.sub(r'^(?:設備|儀器|測試環境|環境|機房)\s*', '', cleaned).strip(' 的：:？?')
    if cleaned in {'', '它', '他', '這台', '那台', '設備', '儀器', '環境', '測試環境', '所有', '全部'}:
        return []
    out: list[str] = []
    for part in re.split(r'[、,，;；]|\s+and\s+|[與及和]', cleaned):
        p = part.strip(' 的：:？? ')
        if p and p not in out:
            out.append(p)
    return out


def _is_environment_query(question: str, entities: list[str]) -> bool:
    if any(re.fullmatch(r'(?:DEV-KM|SYNTH-EQ|A-DEMO|EQ)-[A-Za-z0-9_.-]+', e) for e in entities):
        return False
    if re.search(r'設備|儀器|equipment|instrument', question, re.I) and not re.search(r'環境|機房|chamber|environment|群組', question, re.I):
        return False
    return bool(re.search(r'測試環境|環境群組|環境|機房|chamber|environment', question, re.I))


def _resolve_window(time_ctx: dict) -> tuple[str | None, str | None, str | None]:
    """Return (from_utc, to_utc, clarification_message)."""
    if time_ctx.get('period') and not time_ctx.get('period_resolved'):
        date_hint = f'（已解析日期：{time_ctx["date_start"]}）' if time_ctx.get('date_start') else ''
        return None, None, f'已辨識時段詞「{time_ctx["period"]}」{date_hint}，但目前尚未定義該時段起迄鐘點，請提供明確時間區間（例如 09:00-12:00 或 13:00-17:00，Asia/Taipei）。'
    lo = time_ctx.get('query_start_utc')
    hi = time_ctx.get('query_end_utc')
    if not lo or not hi:
        return None, None, '請提供要查詢預約空檔的日期或時間區間（Asia/Taipei，例如「明天」、「下週」、「2026/12/31 09:00-17:00」，最長 31 天）。'
    try:
        dt_lo = datetime.fromisoformat(lo.replace('Z', '+00:00')).astimezone(timezone.utc)
        dt_hi = datetime.fromisoformat(hi.replace('Z', '+00:00')).astimezone(timezone.utc)
    except ValueError:
        return None, None, '查詢時間區間格式無法解析，請提供明確的日期與起迄時間（Asia/Taipei）。'
    if dt_hi <= dt_lo:
        return None, None, '結束時間必須晚於開始時間，請重新指定查詢時段（Asia/Taipei）。'
    if (dt_hi - dt_lo) > timedelta(days=31):
        return None, None, 'CSIT 權威預約查詢時間窗最長為 31 天，請縮小查詢區間後重試。'
    return dt_lo.isoformat().replace('+00:00', 'Z'), dt_hi.isoformat().replace('+00:00', 'Z'), None


def reservation_lookup(plan: dict, executor, client=None) -> dict:
    """Deterministic Stage 4B equipment & environment reservation availability lookup."""
    access = current_access()
    if access.permissions is None or access.permissions.external:
        return {'status': 'denied', 'answer': '目前身分無權查詢設備或測試環境預約時段（僅限 CSIT 內部人員）。', 'items': []}
    if client is None:
        from ..csit_access import authority_client
        client = authority_client()

    question = plan['queries'][0] if plan.get('queries') else ''
    entities = _extract_reservation_entities(question)
    env_mode = _is_environment_query(question, entities)
    list_env_only = env_mode and bool(re.search(r'有哪些|列表|清單|全部|所有', question)) and not plan['time_context'].get('date_start')

    try:
        with executor.equipment_batch():
            if env_mode:
                env_q = entities[0] if entities else ''
                page = executor.call(
                    'environment_search',
                    {'query': env_q},
                    lambda: client.environment_search(access.principal, env_q or None, 1, 20),
                )
                items = page['items']
                if list_env_only or not items:
                    status = 'ok' if items else 'empty'
                    return {'status': status, 'answer': format_environment_search(page), 'items': items}
                from_utc, to_utc, clarify = _resolve_window(plan['time_context'])
                if clarify:
                    return {'status': 'clarification', 'answer': clarify, 'items': items}
                exact = [
                    it for it in items
                    if env_q and env_q.casefold() in {it['environmentName'].casefold(), it['environmentCode'].casefold(), it['environmentId'].casefold()}
                ]
                selected = exact[0] if len(exact) == 1 else items[0] if len(items) == 1 and not page['hasMore'] else None
                if selected is None:
                    return {
                        'status': 'clarification',
                        'answer': '有多個測試環境符合條件，請指定精確環境代碼或名稱：\n\n' + format_environment_search(page),
                        'items': items,
                    }
                dto = executor.call(
                    'environment_reservation_availability',
                    {'environment_id': selected['environmentId'], 'from_utc': from_utc, 'to_utc': to_utc},
                    lambda: client.environment_reservation_availability(access.principal, selected['environmentId'], from_utc, to_utc),
                )
                return {'status': 'ok', 'answer': format_environment_availability(dto), 'items': [dto]}

            # Equipment reservation availability
            from_utc, to_utc, clarify = _resolve_window(plan['time_context'])
            if clarify:
                return {'status': 'clarification', 'answer': clarify, 'items': []}
            if not entities:
                return {'status': 'clarification', 'answer': '請提供要查詢預約空檔的設備名稱、型號或設備編號（例如 FSW、VNA 或 DEV-KM-FSW-20261209）。', 'items': []}
            if len(entities) > 4:
                return {'status': 'clarification', 'answer': '每次最多查詢四台設備的預約空檔，請縮小查詢範圍。', 'items': []}

            ok_items: list[dict] = []
            parts: list[str] = []
            results: list[dict] = []
            for ent in entities:
                if not 2 <= len(ent) <= 100:
                    msg = f'{ent}：請提供至少兩個字元的設備名稱、型號或設備編號。'
                    parts.append(msg); results.append({'query': ent, 'status': 'clarification', 'answer': msg})
                    continue
                try:
                    found = executor.call('equipment_search', {'query': ent}, lambda e=ent: client.equipment_search(access.principal, e, 1, 5))
                    matches = found['items']
                    target_id = None
                    if not matches:
                        if re.fullmatch(r'[A-Za-z0-9_.-]{2,100}', ent) and re.search(r'\d', ent):
                            target_id = ent
                        else:
                            msg = f'{ent}：權威查詢成功，目前沒有符合名稱或型號的設備。'
                            parts.append(msg); results.append({'query': ent, 'status': 'empty', 'answer': msg})
                            continue
                    else:
                        exact = [i for i in matches if ent.casefold() in {str(i[k]).casefold() for k in ('equipmentId', 'equipmentName', 'model')}]
                        sel = exact[0] if len(exact) == 1 else matches[0] if len(matches) == 1 and not found['hasMore'] else None
                        if sel is None:
                            msg = f'{ent}：有多台設備符合條件，請提供精確設備編號：\n' + '\n'.join(
                                f'- `{i["equipmentId"]}`：{i["equipmentName"]}／{i.get("model") or ""}' for i in matches
                            )
                            parts.append(msg); results.append({'query': ent, 'status': 'clarification', 'answer': msg})
                            continue
                        target_id = sel['equipmentId']
                    dto = executor.call(
                        'equipment_reservation_availability',
                        {'equipment_id': target_id, 'from_utc': from_utc, 'to_utc': to_utc},
                        lambda tid=target_id: client.equipment_reservation_availability(access.principal, tid, from_utc, to_utc),
                    )
                    rendered = format_equipment_availability(dto)
                    ok_items.append(dto); parts.append(rendered)
                    results.append({'query': ent, 'status': 'ok', 'answer': rendered, 'items': [dto]})
                except AccessDenied as exc:
                    code = str(exc)
                    if code == 'KM_EQUIPMENT_NOT_FOUND':
                        msg = f'{ent}：權威查詢成功，查無此設備編號。'
                        parts.append(msg); results.append({'query': ent, 'status': 'empty', 'answer': msg})
                    elif code in {'KM_EQUIPMENT_ACCESS_DENIED', 'KM_ZONE_ACCESS_DENIED', 'KM_ZONE_POLICY_REQUIRED'}:
                        return {'status': 'denied', 'answer': '目前身分無權查詢設備或測試環境預約時段。', 'items': []}
                    elif code == 'KM_LIVE_QUERY_INVALID':
                        msg = f'{ent}：查詢條件或時間區間不符 CSIT 權威限制（最長 31 天）。'
                        parts.append(msg); results.append({'query': ent, 'status': 'clarification', 'answer': msg})
                    elif code in {'KM_SOURCE_AUTHORITY_UNAVAILABLE', 'KM_EQUIPMENT_AUTHORITY_UNAVAILABLE'}:
                        msg = f'{ent}：設備預約權威來源暫時無法確認；不能宣稱設備可預約或無預約衝突。'
                        parts.append(msg); results.append({'query': ent, 'status': 'source_unavailable', 'answer': msg})
                    else:
                        raise
            overall = (
                'ok' if results and all(r['status'] == 'ok' for r in results)
                else 'partial' if ok_items
                else results[0]['status'] if len(results) == 1
                else 'unavailable'
            )
            return {'status': overall, 'answer': '\n\n---\n\n'.join(parts), 'items': ok_items, 'results': results}
    except AccessDenied as exc:
        code = str(exc)
        if code in {'KM_EQUIPMENT_ACCESS_DENIED', 'KM_ZONE_ACCESS_DENIED', 'KM_ZONE_POLICY_REQUIRED'}:
            return {'status': 'denied', 'answer': '目前身分無權查詢設備或測試環境預約時段。', 'items': []}
        if code in {'KM_ENVIRONMENT_NOT_FOUND', 'KM_EQUIPMENT_NOT_FOUND'}:
            return {'status': 'empty', 'answer': '權威查詢成功，查無指定的測試環境或設備。', 'items': []}
        if code == 'KM_LIVE_QUERY_INVALID':
            return {'status': 'clarification', 'answer': '查詢條件或時間區間不符 CSIT 權威限制（最長 31 天）。', 'items': []}
        if code in {'KM_SOURCE_AUTHORITY_UNAVAILABLE', 'KM_EQUIPMENT_AUTHORITY_UNAVAILABLE'}:
            return {'status': 'source_unavailable', 'answer': '設備／環境預約權威來源暫時無法確認；不能宣稱可預約或無衝突。', 'items': []}
        raise


# ---- Stage 4C: Verification Application & Case Progress ----

def _format_progress_metric(item: dict) -> str:
    if not item['hasExecutionCase']:
        return '尚未建立執行案件（無任務與進度比例，非 0%）'
    total = item['totalTasks']
    done = item['completedTasks']
    pct = item['progressPercent']
    if total == 0 or pct is None:
        return f'已建立執行案件，目前尚無任務（已完成 {done} / 共 {total} 項；權威進度比例：尚無／null，非 0%）'
    return f'已完成 {done} / 共 {total} 項（權威進度：**{pct}%**）'


def format_case_progress(dto: dict) -> str:
    app_st = _APP_STATUS_LABELS.get(dto['applicationStatus'], dto['applicationStatus'])
    has_case = '是' if dto['hasExecutionCase'] else '否（尚未建立執行案件）'
    case_st = _CASE_STATUS_LABELS.get(dto['caseStatus'], dto['caseStatus']) if dto['hasExecutionCase'] and dto.get('caseStatus') else '—（尚未建立執行案件）'
    exp_date = dto.get('expectedEndDate') or '未設定'

    timestamps = []
    if dto.get('submittedAtUtc'): timestamps.append(f'送出：{taipei_time(dto["submittedAtUtc"])}')
    if dto.get('acceptedAtUtc'): timestamps.append(f'受理：{taipei_time(dto["acceptedAtUtc"])}')
    if dto.get('returnedAtUtc'): timestamps.append(f'退回：{taipei_time(dto["returnedAtUtc"])}')
    if dto.get('rejectedAtUtc'): timestamps.append(f'拒絕：{taipei_time(dto["rejectedAtUtc"])}')
    timestamps.append(f'最後更新：{taipei_time(dto["updatedAtUtc"])}')

    lines = [
        f'### 驗證申請／案件即時進度：`{dto["applicationNo"]}`',
        f'- **產品型號／專案名稱**：{dto.get("productModel") or "未填寫"} ／ {dto["projectName"]}（部門：{dto["department"]}）',
        f'- **驗證申請狀態**：**{app_st}**',
        f'- **時間紀錄**：' + '；'.join(timestamps) + '（Asia/Taipei）',
        f'- **是否已建立執行案件**：{has_case}',
        f'- **案件執行狀態**：{case_st}',
        f'- **任務與權威進度**：{_format_progress_metric(dto)}',
        f'- **預計完成日期**：{exp_date}',
    ]
    tasks = dto.get('tasks') or []
    if not dto['hasExecutionCase']:
        lines.append('- **任務明細**：尚未建立執行案件，無執行任務。')
    elif not tasks:
        lines.append('- **任務明細**：目前已建立執行案件，但尚無任務項目（0 筆）。')
    else:
        lines.append(f'- **合法可見任務明細**（共 {dto["totalTaskCount"]} 項）：')
        lines.append('')
        lines.append('| 任務編號 | 任務名稱 | 類別 | 狀態 | 實際完成日 |')
        lines.append('| --- | --- | --- | --- | --- |')
        for t in tasks:
            t_st = _TASK_STATUS_LABELS.get(t['status'], t['status'])
            lines.append(
                f'| {_cell(t["taskNo"])} | {_cell(t["name"])} | {_cell(t["category"])} | {_cell(t_st)} | {_cell(t.get("actualCompletionDate") or "—")} |'
            )
        if dto.get('tasksTruncated'):
            lines.append(f'\n**注意（任務明細已截斷）**：僅顯示前 {len(tasks)} 筆／共 {dto["totalTaskCount"]} 筆任務，**未完整列出**。')
    lines.append('')
    lines.append(
        f'查核時間：{taipei_time(dto["checkedAtUtc"])}（Asia/Taipei） · 資料來源：CSIT 權威驗證案件進度 API（本結果為產品驗證案件進度，非產品認證進度；不從測試報告推估）。'
    )
    return '\n'.join(lines)


def format_case_search(page: dict) -> str:
    items = page.get('items') or []
    if not items:
        return (
            '權威查詢成功，目前沒有符合條件且您有權檢視的驗證申請案件（不從測試報告或歷史文件推估進度）。\n\n'
            f'查核時間：{taipei_time(page["checkedAtUtc"])}（Asia/Taipei） · 資料來源：CSIT 權威驗證案件進度 API。'
        )
    lines = [
        f'### 驗證申請案件即時查詢結果（本頁 {len(items)} 筆）',
        '',
        '| 申請單號 | 產品型號 | 專案名稱 | 部門 | 申請狀態 | 已建案 | 案件狀態 | 任務／權威進度 | 預計完成日 |',
        '| --- | --- | --- | --- | --- | --- | --- | --- | --- |',
    ]
    for it in items:
        app_st = _APP_STATUS_LABELS.get(it['applicationStatus'], it['applicationStatus'])
        has_c = '是' if it['hasExecutionCase'] else '否'
        c_st = _CASE_STATUS_LABELS.get(it['caseStatus'], it['caseStatus']) if it['hasExecutionCase'] and it.get('caseStatus') else '—'
        if not it['hasExecutionCase']:
            prog = '尚未建案（無進度）'
        elif it['totalTasks'] == 0 or it['progressPercent'] is None:
            prog = f'{it["completedTasks"]}/{it["totalTasks"]}（無進度／null）'
        else:
            prog = f'{it["completedTasks"]}/{it["totalTasks"]}（{it["progressPercent"]}%）'
        lines.append(
            f'| `{_cell(it["applicationNo"])}` | {_cell(it.get("productModel") or "—")} | {_cell(it["projectName"])} '
            f'| {_cell(it["department"])} | {_cell(app_st)} | {has_c} | {_cell(c_st)} | {prog} | {_cell(it.get("expectedEndDate") or "未設定")} |'
        )
    if page.get('hasMore'):
        lines.append('\n**注意（清單已截斷）**：符合條件的案件超過單頁上限，未完整列出；請提供精確申請單號或產品型號查詢完整明細。')
    else:
        lines.append('\n如需查看特定案件的完整任務明細，請直接輸入申請單號（例如 `VA-20261229-000034`）。')
    lines.append(
        f'\n查核時間：{taipei_time(page["checkedAtUtc"])}（Asia/Taipei） · 資料來源：CSIT 權威驗證案件進度 API（非產品認證進度）。'
    )
    return '\n'.join(lines)


def _extract_case_filters(question: str) -> dict:
    text = question.split('接續問題：')[-1] if '接續問題：' in question else question
    app_nos = list(dict.fromkeys(re.findall(r'\bVA-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+\b', text, re.I)))
    status = None
    if re.search(r'草稿|\bdraft\b', text, re.I): status = 'Draft'
    elif re.search(r'未受理|待受理|已送出|\bsubmitted\b', text, re.I): status = 'Submitted'
    elif re.search(r'已退回|退件|退回|\breturned\b', text, re.I): status = 'Returned'
    elif re.search(r'已拒絕|駁回|拒絕|\brejected\b', text, re.I): status = 'Rejected'
    elif re.search(r'已受理|\baccepted\b', text, re.I): status = 'Accepted'

    case_status = None
    if re.search(r'暫停|\bhold\b', text, re.I): case_status = 'Hold'
    elif re.search(r'已結案|結案|關閉|\bclose\b', text, re.I): case_status = 'Close'
    elif re.search(r'執行中|進行中|\bopen\b', text, re.I): case_status = 'Open'

    query = ''
    if not app_nos:
        # Remove status / intent boilerplate to extract model/project keyword if any
        cleaned = re.sub(
            r'^(?:請|幫我|查詢|查一下|列出|看一下|查看|確認|查|問|目前|現在|所有|全部)+',
            '', text,
        ).strip()
        cleaned = re.sub(
            r'(?:目前|現在|的|所有|全部|未受理|待受理|已送出|已退回|退件|已受理|已拒絕|草稿|執行中|進行中|暫停|已結案|'
            r'驗證申請單|驗證申請|驗證案件|申請單|驗證進度|驗證狀態|案件進度|案件狀態|申請進度|申請狀態|執行案件|'
            r'進度|狀態|明細|任務|有哪些|列表|清單|如何|為何|是什麼|狀況|情況)',
            ' ', cleaned,
        )
        cleaned = re.sub(r'[？?！!。，,：:；;\s]+', ' ', cleaned).strip()
        if len(cleaned) >= 2 and cleaned.casefold() not in {'validation', 'verification', 'application', 'case', 'progress', 'status'}:
            query = cleaned[:100]
    return {'app_nos': app_nos, 'status': status, 'case_status': case_status, 'query': query}


def case_progress_lookup(plan: dict, executor, client=None) -> dict:
    """Deterministic Stage 4C verification application & case progress lookup."""
    access = current_access()
    if access.permissions is None:
        return {'status': 'denied', 'answer': '目前身分缺少權限政策，無法查詢驗證案件進度。', 'items': []}
    if client is None:
        from ..csit_access import authority_client
        client = authority_client()

    question = plan['queries'][0] if plan.get('queries') else ''
    filters = _extract_case_filters(question)
    app_nos = filters['app_nos']

    try:
        with executor.case_batch():
            if app_nos:
                if len(app_nos) > 4:
                    return {'status': 'clarification', 'answer': '每次最多查詢四筆驗證申請單進度，請縮小查詢範圍。', 'items': []}
                ok_items: list[dict] = []
                parts: list[str] = []
                results: list[dict] = []
                for app_no in app_nos:
                    try:
                        dto = executor.call(
                            'verification_application_progress',
                            {'application_no': app_no},
                            lambda a=app_no: client.verification_application_progress(access.principal, a),
                        )
                        rendered = format_case_progress(dto)
                        ok_items.append(dto); parts.append(rendered)
                        results.append({'query': app_no, 'status': 'ok', 'answer': rendered, 'items': [dto]})
                    except AccessDenied as exc:
                        code = str(exc)
                        if code == 'KM_APPLICATION_NOT_FOUND':
                            msg = f'`{app_no}`：查無此驗證申請單，或目前身分無權檢視該申請單（不從測試報告或歷史文件推估進度）。'
                            parts.append(msg); results.append({'query': app_no, 'status': 'empty', 'answer': msg})
                        elif code in {'KM_CASE_ACCESS_DENIED', 'KM_ZONE_ACCESS_DENIED', 'KM_ZONE_POLICY_REQUIRED'}:
                            return {'status': 'denied', 'answer': '目前身分無權查詢驗證案件進度。', 'items': []}
                        elif code in {'KM_SOURCE_AUTHORITY_UNAVAILABLE', 'KM_CASE_AUTHORITY_UNAVAILABLE'}:
                            msg = f'`{app_no}`：驗證案件權威來源暫時無法確認；不得以測試報告或歷史資料推估目前進度。'
                            parts.append(msg); results.append({'query': app_no, 'status': 'source_unavailable', 'answer': msg})
                        else:
                            raise
                overall = (
                    'ok' if results and all(r['status'] == 'ok' for r in results)
                    else 'partial' if ok_items
                    else results[0]['status'] if len(results) == 1
                    else 'unavailable'
                )
                return {'status': overall, 'answer': '\n\n---\n\n'.join(parts), 'items': ok_items, 'results': results}

            # Search by product model / project name / status / caseStatus / general query
            search_params = {
                'application_no': '',
                'product_model': '',
                'project_name': '',
                'status': filters['status'] or '',
                'case_status': filters['case_status'] or '',
                'query': filters['query'] or '',
            }
            page = executor.call(
                'verification_application_search',
                search_params,
                lambda: client.verification_applications_search(
                    access.principal,
                    status=filters['status'],
                    case_status=filters['case_status'],
                    query=filters['query'] or None,
                    page=1,
                    page_size=20,
                ),
            )
            items = page['items']
            if not items:
                return {'status': 'empty', 'answer': format_case_search(page), 'items': []}
            if len(items) == 1 and not page['hasMore']:
                app_no = items[0]['applicationNo']
                dto = executor.call(
                    'verification_application_progress',
                    {'application_no': app_no},
                    lambda: client.verification_application_progress(access.principal, app_no),
                )
                return {'status': 'ok', 'answer': format_case_progress(dto), 'items': [dto]}
            return {'status': 'ok', 'answer': format_case_search(page), 'items': items}
    except AccessDenied as exc:
        code = str(exc)
        if code in {'KM_CASE_ACCESS_DENIED', 'KM_ZONE_ACCESS_DENIED', 'KM_ZONE_POLICY_REQUIRED'}:
            return {'status': 'denied', 'answer': '目前身分無權查詢驗證案件進度。', 'items': []}
        if code == 'KM_LIVE_QUERY_INVALID':
            return {'status': 'clarification', 'answer': '查詢條件不符 CSIT 驗證案件查詢格式，請調整篩選條件或提供精確申請單號。', 'items': []}
        if code in {'KM_SOURCE_AUTHORITY_UNAVAILABLE', 'KM_CASE_AUTHORITY_UNAVAILABLE'}:
            return {'status': 'source_unavailable', 'answer': '驗證案件權威來源暫時無法確認；不得以測試報告或歷史資料推估目前進度。', 'items': []}
        raise
