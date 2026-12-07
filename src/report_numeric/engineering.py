"""Engineering views over existing authorized reports; no new equipment/case store.

Callers must use query._rows / compare.load_runs: ACL is applied before reading
values. Pure functions below never resolve equipment by fuzzy model names.
"""
from __future__ import annotations

import json
import math
from statistics import median, quantiles


def _signature(rows, fields):
    return tuple(sorted(json.dumps([r.get(k) for k in fields], ensure_ascii=False, default=str) for r in rows))


CONDITIONS = ('name', 'value', 'text_value', 'unit', 'band', 'bandwidth_mhz')
CRITERIA = ('band', 'bandwidth_mhz', 'spatial_stream', 'wireless_mode', 'attenuation_range', 'reference_rate_mbps', 'criteria_value', 'criteria_unit')


def condition_basis(run):
    # An apparatus ID identifies the subject; it is not a measurement condition.
    return _signature([c for c in run.get('conditions', []) if c.get('name') != 'apparatus_id'], CONDITIONS)


def apparatus_ids(run):
    return tuple(sorted({str(c.get('text_value')) for c in run.get('conditions',[]) if c.get('name')=='apparatus_id' and c.get('text_value')}))


def history_basis(run):
    return (apparatus_ids(run), run.get('product_id'), run.get('report_type'), run.get('firmware_version'), run.get('hardware_version'),
            condition_basis(run), _signature(run.get('criteria', []), CRITERIA),
            tuple(sorted(set(_signature(run.get('measurements', []),('test_case_id','test_case_name','metric_name','unit','value_basis'))))))


def comparability(runs):
    reasons = []
    if any(not r.get('product_id') for r in runs): reasons.append('缺少可靠產品 ID')
    if any(not (r.get('firmware_version') or r.get('hardware_version')) for r in runs): reasons.append('設備版本未知')
    if any(not condition_basis(r) for r in runs): reasons.append('測試條件未完整記錄')
    if len({condition_basis(r) for r in runs}) > 1: reasons.append('測試條件不同')
    if any(not r.get('criteria') for r in runs): reasons.append('適用規格／限制未知')
    if len({_signature(r.get('criteria', []), CRITERIA) for r in runs}) > 1: reasons.append('適用規格／限制不同')
    definitions = {_signature(r.get('measurements', []), ('test_case_id', 'test_case_name', 'metric_name', 'unit', 'value_basis')) for r in runs}
    if len(definitions) > 1: reasons.append('測項定義、單位、涵蓋範圍或樣本數不同')
    if any(not m.get('unit') or not m.get('test_case_name') for r in runs for m in r.get('measurements', [])):
        reasons.append('測項定義或單位未知')
    from .compare import KEY_DIMS
    for r in runs:
        keys = [tuple(m.get(k) for k in KEY_DIMS) for m in r.get('measurements', [])]
        if len(keys) != len(set(keys)):
            reasons.append('重複量測鍵，不能確定樣本對齊'); break
    return {'comparable': not reasons, 'status': 'verified' if not reasons else 'descriptive_only', 'reasons': reasons,
            'note': '僅比較原文已記錄的條件；跨版本差異不代表因果。' if not reasons else '只列數值差異，不排名、不判定改善或退化；請先確認缺漏與不同條件。'}


def source(run):
    record = str(run.get('source_record_id') or '')
    did, sep, version = record.rpartition(':v')
    try:
        v = int(version) if sep else int(run.get('document_version') or 0)
    except (ValueError, TypeError): v = 0
    return {'document_id': did if sep else str(run.get('csit_id') or run.get('document_id') or ''),
            'version': v, 'source_type': 'TestReport'}


def strategy(runs, pack=None):
    """Rules propose validation, never modify CSIT or assert a cause."""
    items = []
    def add(priority, title, why, ids):
        items.append({'priority': priority, 'recommendation': title, 'basis': why, 'run_ids': ids,
                      'applicability': '限所選來源明列的設備、版本、測項與測試條件；執行及規格變更須沿 CSIT 流程。'})
    for r in runs:
        rid = [r['test_run_id']]
        failed = [x for x in r.get('results', []) if str(x.get('result')).casefold() == 'fail']
        if failed: add('優先', '重現原報告失敗測項', '、'.join(str(x.get('item_label') or x.get('test_case_id')) for x in failed[:8]), rid)
        if r.get('quality_status') != 'clean' or r.get('formula_error_count'):
            add('優先', '補核來源資料品質後再比較', '來源品質旗標或公式錯誤；不可把缺值視為通過。', rid)
    basis = (pack or {}).get('comparability') or comparability(runs)
    if not basis['comparable']: add('優先', '補齊可比較的測試基線', '；'.join(basis['reasons']), [r['test_run_id'] for r in runs])
    if (pack or {}).get('confounded'): add('優先', '拆開韌體／硬體等變因重測', '多項變因同時改變，無法歸因到單一原因。', [r['test_run_id'] for r in runs])
    for d in (pack or {}).get('diffs', [])[:6]:
        if d.get('worst_assessment') == 'regression': add('優先', '確認退化測項的重複性', d['label'] + ' [' + d['id'] + ']；依現有指標字典與程式門檻判斷，非已確認根因。', [r['test_run_id'] for r in runs])
    if not items: add('一般', '保留原條件進行重複驗證', '目前所選資料未辨識出可確認的失敗或退化；不代表產品無風險。', [r['test_run_id'] for r in runs])
    return items[:12]


def dossier(runs, directions=None):
    """Exact IDs retained separately; dated trends only within identical setups."""
    from .compare import KEY_DIMS
    groups = {}
    for r in runs:
        for m in r.get('measurements', []):
            if not isinstance(m.get('value'), (int, float)) or not math.isfinite(m['value']): continue
            key = (history_basis(r), tuple(m.get(k) for k in KEY_DIMS), m.get('unit'), m.get('test_case_name'))
            g = groups.setdefault(key, {'apparatus_ids':list(apparatus_ids(r)), 'product_id': r.get('product_id'), 'firmware_version': r.get('firmware_version'),
                'hardware_version': r.get('hardware_version'), 'metric': m.get('metric_name'), 'test_case': m.get('test_case_name'),
                'unit': m.get('unit'), 'conditions': r.get('conditions', []), 'criteria': r.get('criteria', []),
                'comparable': comparability([r])['comparable'], 'points': []})
            date = r.get('test_date')
            g['points'].append({'date': date.isoformat() if hasattr(date, 'isoformat') else date,
                'value': m['value'], 'run_id': r['test_run_id'], 'source_reference': source(r),
                'sheet': m.get('source_sheet'), 'cell': m.get('source_cell_range')})
    trends = []
    for g in groups.values():
        values = [x['value'] for x in g['points']]
        g['distribution'] = {'samples': len(values), 'min': min(values), 'max': max(values), 'median': median(values)}
        if len(values) >= 4 and g['comparable']:
            q1, _, q3 = quantiles(values, n=4, method='inclusive'); low, high = q1-1.5*(q3-q1), q3+1.5*(q3-q1)
            for pt in g['points']: pt['outlier'] = pt['value'] < low or pt['value'] > high
            g['distribution'].update(outlier_method='1.5 IQR（只標候選異常，不自動排除）', lower_fence=low, upper_fence=high)
        dated = sorted([x for x in g['points'] if x['date']], key=lambda x: (x['date'], x['run_id']))
        g['dated_points'] = dated; g['undated_samples'] = len(values)-len(dated)
        g['trend'] = None
        if len(dated) >= 2 and dated[0]['date'] != dated[-1]['date'] and g['comparable']:
            a=median(x['value'] for x in dated if x['date']==dated[0]['date'])
            b=median(x['value'] for x in dated if x['date']==dated[-1]['date']); delta=b-a
            direction = (directions or {}).get(g['metric'])
            g['trend'] = {'delta': delta, 'delta_pct': delta/abs(a)*100 if a else None,
                'assessment': 'unchanged' if not delta else 'changed' if direction is None else 'improvement' if (delta > 0) == direction else 'regression',
                'note': '最早與最新明列測試日期的樣本中位數差；非因果、非統計顯著性。'}
        trends.append(g)
    return {'identity_rule': '來源精確產品 ID／明確 apparatus_id；同名及相似名稱不合併，未提供實體設備 ID 時只代表產品分組。',
        'reports': [{k: v for k, v in r.items() if k not in {'measurements', 'results', 'criteria', 'conditions'}} | {
            'source_reference': source(r), 'conditions': r.get('conditions', []), 'results': r.get('results', []),
            'criteria': r.get('criteria', []), 'measurement_count': len(r.get('measurements', []))} for r in runs],
        'trends': trends[:80], 'truncated_groups': len(trends) > 80, 'validation_strategy': strategy(runs),
        'confirmed_root_causes': [], 'note': '圖譜關聯、相似案例及數值變化不能單獨確認根因；缺日期不以入庫時間補造。'}
