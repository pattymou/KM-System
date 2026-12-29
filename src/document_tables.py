"""Bounded, source-backed table annotations for the existing document intelligence.

Structural roles describe columns, not a list of engineering metrics. Unlabelled
or irregular layouts remain readable evidence with an explicit unresolved issue.
"""
from __future__ import annotations

import os
import re
import unicodedata

EXTRACTION_VERSION = 'km-tables-2'
STRUCTURED_RAG_VERSION = 'km-structured-3b-1'
MAX_CELLS = 12000
MAX_RECORDS = 120
MAX_STRUCTURED_RECORDS = 400
_GEOMETRY_KEYS = frozenset({'bbox', 'bounding_box', 'page_height'})
_MISSING_MARKERS = frozenset({'-', '--', '—', '–', 'n/a', 'na', 'tbd', '無', '未測', '未量測'})


def canonicalize_geometry(obj):
    """Normalize ONLY geometric coordinate fields (bbox, bounding_box, page_height) to 2 decimals.

    Never rounds engineering measurement values, limits, units, or text fields.
    Used consistently across write, digest, and Qdrant read-back verification so
    1e-6 IEEE-754 JSON roundtrip noise never causes false mismatches while genuine
    coordinate shifts (>= 0.01 pt) or any evidence tampering are strictly rejected.
    """
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in _GEOMETRY_KEYS:
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    out[k] = round(float(v), 2)
                elif isinstance(v, list):
                    out[k] = [round(float(x), 2) if isinstance(x, (int, float)) and not isinstance(x, bool) else x for x in v]
                else:
                    out[k] = v
            else:
                out[k] = canonicalize_geometry(v)
        return out
    if isinstance(obj, list):
        return [canonicalize_geometry(x) for x in obj]
    return obj


def _is_missing_marker(val: str) -> bool:
    s = unicodedata.normalize('NFKC', str(val or '')).strip()
    return bool(s) and s.casefold() in _MISSING_MARKERS


def stage3b_structured_rag_enabled() -> bool:
    """Feature flag for Stage 3B Structured RAG table/condition/comparability enhancements (default OFF)."""
    return os.getenv('KM_STAGE3B_STRUCTURED_RAG', '0').strip().lower() in {'1', 'true', 'yes', 'on'}


_KNOWN_UNIT_TOKENS = frozenset({
    'dbm', 'dbi', 'db', 'dbc', 'dbr', 'dbv', 'dbu', 'dbuv', 'dbµv', 'dbμv',
    'bps', 'kbps', 'mbps', 'gbps', 'tbps', 'b/s', 'kb/s', 'mb/s', 'gb/s',
    'hz', 'khz', 'mhz', 'ghz', 'thz',
    'ns', 'us', 'µs', 'μs', 'ms', 's', 'sec', 'min', 'hr', 'h',
    'uw', 'µw', 'μw', 'mw', 'w', 'kw',
    'ua', 'µa', 'μa', 'ma', 'a', 'mv', 'v', 'kv',
    'ω', 'ohm', 'kω', 'mω', 'mohm', 'kohm',
    '%', '°c', '℃', '°f', '℉', 'k', 'ppm', 'ppb',
    'mm', 'cm', 'm', 'km', 'in', 'ft', 'deg', '°', 'rad',
    'fps', 'pps', 'b', 'kb', 'mb', 'gb', 'tb', 'kib', 'mib', 'gib', 'count', 'cnt',
})
_NON_UNIT_WORDS = frozenset({
    'pass', 'fail', 'passed', 'failed', 'ok', 'ng', 'n/a', 'na', 'tbd', 'none', 'null',
    'yes', 'no', 'true', 'false', 'test', 'mode', 'case', 'item', 'note', 'spec', 'limit',
    'value', 'result', 'status', 'unit', 'units', 'min', 'max', 'avg', 'dl', 'ul',
})
_FORMULA_ERRORS = ('#REF!', '#DIV/0!', '#VALUE!', '#N/A', '#NAME?', '#NUM!')
_CONDITION_LABELS = {
    'product_dut': {'dut', 'model', 'product', 'dut model', '型號', '機種', '產品', '受測物'},
    'firmware_version': {'firmware', 'fw', 'software', 'sw', 'firmware version', 'software version', 'version', '韌體', '韌體版本', '軟體版本', '版本'},
    'band': {'band', 'frequency', 'freq', '頻段', '頻率'},
    'channel': {'channel', 'ch', '通道', '頻道'},
    'bandwidth': {'bandwidth', 'bw', '頻寬'},
    'temperature': {'temperature', 'temp', '環境溫度', '溫度'},
    'protocol': {'protocol', 'standard', 'modulation', 'mcs', '協定', '標準', '調變'},
    'test_configuration': {'condition', 'conditions', 'test condition', 'configuration', 'config', 'environment', 'mode', 'test mode', 'direction', 'mimo', 'attenuation', 'atten', 'chamber', '測試條件', '條件', '測試環境', '設定', '測試模式', '方向', '衰減', '衰減值'},
}


def is_known_unit_token(token: str) -> bool:
    """Strict engineering unit check used only for non-parenthetical unit extraction."""
    raw = unicodedata.normalize('NFKC', str(token or '')).strip()
    if not raw or len(raw) > 24:
        return False
    low = raw.casefold()
    if low in _NON_UNIT_WORDS:
        return False
    if low in _KNOWN_UNIT_TOKENS:
        return True
    if '/' in raw:
        parts = [p.strip() for p in raw.split('/') if p.strip()]
        if len(parts) == 2 and all(p.casefold() in _KNOWN_UNIT_TOKENS or p in {'kg', 'cm²', 'm²', 'Hz', 'MHz', 'GHz', 's'} for p in parts):
            return True
    return False


def extract_header_unit(label: str) -> str | None:
    """Extract an explicit unit from a header; non-parenthetical forms require KM_STAGE3B_STRUCTURED_RAG=1."""
    text = str(label or '').strip()
    if not text:
        return None
    paren = re.search(r'[（(]\s*(?:(?P<pref>unit|units|單位)\s*[:：=]?\s*)?(' + UNIT + r')\s*[)）]', text, re.I)
    if paren:
        cand = paren.group(2).strip()
        if cand.casefold() not in _NON_UNIT_WORDS:
            if not stage3b_structured_rag_enabled() or paren.group('pref') or is_known_unit_token(cand):
                return cand
    if not stage3b_structured_rag_enabled():
        return None
    bracket = re.search(r'\[\s*(' + UNIT + r')\s*\]', text)
    if bracket and is_known_unit_token(bracket.group(1)):
        return bracket.group(1).strip()
    for pat in (
        r'(?:,|，)\s*(' + UNIT + r')\s*$',
        r'\s+[/／]\s*(' + UNIT + r')\s*$',
        r'[:：]\s*(' + UNIT + r')\s*$',
        r'\bin\s+(' + UNIT + r')\s*$',
        r'(?:單位|unit|units)\s*[:：=為]?\s*(' + UNIT + r')\s*$',
    ):
        m = re.search(pat, text, re.I)
        if m and is_known_unit_token(m.group(1)):
            return m.group(1).strip()
    return None


def _is_unit_subheader_row(row: list[str], headers: list[str]) -> bool:
    """Detect a pure unit sub-header row immediately beneath column names (Stage 3B only)."""
    if not row or len(row) != len(headers):
        return False
    found_unit = 0
    for cell in row:
        val = str(cell or '').strip()
        if not val or val in {'-', '—', '–', 'N/A', '無'}:
            continue
        if NUMBER.fullmatch(val):
            return False
        cleaned = re.sub(r'^[（(\[]\s*|\s*[)）\]]$', '', val).strip()
        if is_known_unit_token(cleaned):
            found_unit += 1
        elif role(val) in {'attribute', 'unit', 'condition', 'model', 'version', 'equipment'}:
            continue
        else:
            return False
    return found_unit >= 1
UNIT = r'[A-Za-zµμ°%Ω√][A-Za-z0-9µμ°%Ω/²³^._*·⁻¹√-]{0,31}'
NUMBER = re.compile(r'(?P<operator><=|>=|≤|≥|<|>|±|≈|~)?\s*(?P<value>[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*(?P<unit>'+UNIT+r')?')
# Schema vocabulary only. Arbitrary metric names and source bilingual aliases
# are retained verbatim; they never acquire a guessed unit or translation.
ROLES = {
    'attribute': {'metric', 'test item', 'parameter', 'property', 'attribute', '測項', '測試項目', '參數', '屬性'},
    'value': {'value', 'measured', 'measurement', 'actual', 'result', '數值', '實測值', '量測值', '測試值', '結果'},
    'unit': {'unit', 'units', '單位'},
    'lower': {'lower', 'lower limit', 'min', 'minimum', 'lsl', '下限'},
    'upper': {'upper', 'upper limit', 'max', 'maximum', 'usl', '上限'},
    'specification': {'spec', 'specification', 'requirement', 'limit', 'criteria', '規格', '測試規格', '要求'},
    'verdict': {'verdict', 'judgement', 'judgment', 'pass/fail', 'status', '判定', '判定結果'},
    'model': {'dut', 'model', 'product', 'dut model', '型號', '機種', '產品'},
    'version': {'firmware', 'software', 'firmware version', 'software version', 'version', '韌體版本', '軟體版本', '版本'},
    'equipment': {'equipment', 'instrument', '設備', '儀器'},
    'condition': {'condition', 'conditions', 'test condition', 'configuration', 'environment', '測試條件', '條件', '測試環境', '設定'},
}


def aliases(label):
    """Only translations explicitly co-labelled by the source are synonyms."""
    label = str(label).strip()
    # Parentheses commonly contain a unit, not a translated attribute.
    parts = [p.strip() for p in re.split(r'\s*[/／\n]\s*', label) if p and p.strip()]
    if any(re.search(r'[\u3400-\u9fff]', p) for p in parts) and any(re.search(r'[A-Za-z]', p) for p in parts):
        return list(dict.fromkeys([label, *parts]))
    return [label]


def role(label):
    for part in [*aliases(label),re.sub(r'\s*[（(][^()（）]+[)）]\s*$','',str(label))]:
        normalized = unicodedata.normalize('NFKC', part).strip().casefold()
        for key, values in ROLES.items():
            if normalized in values:
                return key
    return None


def scalar(raw, explicit_unit=None):
    match = NUMBER.fullmatch(str(raw).strip())
    if not match:
        return str(raw), None, None
    unit = match['unit'] or explicit_unit
    if match['unit'] and explicit_unit and match['unit'] != explicit_unit:
        return str(raw), None, None
    return match['value'], unit, match['operator']


def components(raw, explicit_unit=None):
    """Literal labelled quantities, independent of equipment or metric names.

    SI-looking abbreviations remain raw scale notation; no guessed conversion
    or observation time is introduced. An @ clause is retained as cell context.
    """
    body,*context=str(raw).split('@')
    if len(context)>1:return []
    pieces=re.split(r'[,;，；\n]|\s+[/／]\s+(?=[A-Za-z\u3400-\u9fff])',body)
    if len(pieces)<2:return []
    out=[]
    for part in pieces:
        match=re.fullmatch(r'\s*([A-Za-z\u3400-\u9fff][A-Za-z\u3400-\u9fff /_-]{0,30}?)\s*[:：]?\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?\s*(?:'+UNIT+r')?)\s*',part)
        if not match:return []
        value,unit,operator=scalar(match[2],explicit_unit)
        status='literal_scalar'
        if unit is None:
            token=NUMBER.fullmatch(match[2])
            if not explicit_unit or not token:return []
            # Preserve e.g. 5.16M under a bps header. It is usable quoted
            # evidence, but not a normalized value for arithmetic/ranking.
            if token['unit'] not in {'k','M','G','T'} or re.search(r'\d\s+[kMGT]$',match[2]):return []
            value,unit,status=match[2],explicit_unit,'scaled_notation_not_normalized'
        out.append({'qualifier':match[1].strip(),'raw_value':match[2].strip(),'value':value,'unit':unit,
                    'operator':operator,'numeric_status':status,'cell_context':context[0].strip() if context else None})
    return out if len({x['qualifier'] for x in out})==len(out) else []


def header_index(matrix):
    """Explicit schema or a unit-bearing numeric column; prose stays unresolved."""
    for i,row in enumerate(matrix[:20]):
        if len(row)>=3 and sum(bool(v) for v in row)>=3 and any(role(v)=='value' for v in row):return i
    for i,row in enumerate(matrix[:20]):
        if len(row)<3 or sum(bool(v) for v in row)<3:continue
        sub_units = {}
        data_start = i + 1
        if stage3b_structured_rag_enabled() and i + 1 < len(matrix) and _is_unit_subheader_row(matrix[i + 1], row):
            for ci, cell in enumerate(matrix[i + 1]):
                cleaned = re.sub(r'^[（(\[]\s*|\s*[)）\]]$', '', str(cell or '').strip()).strip()
                if is_known_unit_token(cleaned):
                    sub_units[ci] = cleaned
            data_start = i + 2
        for ci,label in enumerate(row):
            unit = extract_header_unit(label) or sub_units.get(ci)
            if not unit:continue
            values=[str(r[ci]).strip() for r in matrix[data_start:] if len(r)==len(row) and str(r[ci]).strip()]
            min_rows = 1 if ci in sub_units else 2
            if sum(bool(NUMBER.fullmatch(v) or components(v,unit)) for v in values)>=min_rows:return i
    return next((i for i,row in enumerate(matrix[:20]) if len(row)>=3 and any(role(v)=='attribute' for v in row)),None)


def pdf_tables(page, previous=None):
    """Use existing pdfplumber geometry; add text grids only with numeric schema.

    A headerless next page needs an explicit continuation marker, matching
    column boundaries and page-edge geometry. No free-form forward fill.
    """
    result=[(t,'ruled') for t in page.find_tables()]
    for table in page.find_tables({'vertical_strategy':'text','horizontal_strategy':'text',
                                  'min_words_vertical':3,'min_words_horizontal':1}):
        rows=table.extract()
        if len(rows)<3 or max(map(len,rows),default=0)<2:continue
        matrix=[[str(v or '').replace('\n',' ') for v in r] for r in rows if any(r)]
        hi=header_index(matrix)
        pairs=(all(len(r)==2 and 0<len(r[0])<=80 and not NUMBER.fullmatch(r[0]) for r in matrix)
               and sum(bool(NUMBER.fullmatch(r[1]) and NUMBER.fullmatch(r[1])['unit']) for r in matrix)>=3)
        # Headerless aligned grids are candidates only beside a prior table.
        # The caller still requires caption, continuation and matching geometry.
        continuation=previous is not None and hi is None
        if hi is None and not pairs and not continuation:continue
        header=matrix[hi] if hi is not None else []
        numeric=pairs or continuation
        for ci,label in enumerate(header):
            unit=extract_header_unit(label)
            if role(label)!='value' and not unit:continue
            if sum(bool(NUMBER.fullmatch(r[ci]) or components(r[ci],unit)) for r in matrix[hi+1:] if len(r)==len(header))>=2:numeric=True
        if not numeric:continue
        # Reject a text grid overlapping an already reliable ruled table.
        if any(not (table.bbox[2]<=t.bbox[0] or table.bbox[0]>=t.bbox[2] or table.bbox[3]<=t.bbox[1] or table.bbox[1]>=t.bbox[3]) for t,_ in result):continue
        result.append((table,'aligned_text'))
    return result


def continue_header(current, previous, page_text, page_height):
    if not previous or current['location']['page']!=previous['location']['page']+1:return
    current_rows=[current['headers'],*current['rows']]
    previous_rows=[previous['headers'],*previous['rows']]
    if header_index(current_rows) is not None:return
    hi=header_index(previous_rows)
    if hi is None:return
    explicit_marker = bool(re.search(r'\bcontinued\b|續表|接續',page_text[:1800],re.I))
    same_caption = bool(current['location'].get('caption_key') and current['location']['caption_key']==previous['location'].get('caption_key'))
    geometric_mode = False
    if not (explicit_marker and same_caption):
        if not stage3b_structured_rag_enabled():return
        # Stage 3B geometric continuation: ONLY when no conflicting caption or new section heading intervenes.
        cur_cap = current['location'].get('caption_key')
        if cur_cap and cur_cap != previous['location'].get('caption_key'):return
        top_lines = [ln.strip() for ln in page_text[:400].splitlines() if ln.strip() and not ln.strip().startswith(('## PDF 頁面', '- 頁面快照引用', '- 頁面文字'))]
        if top_lines and re.match(r'^(?:#{1,6}\s+|\d+(?:\.\d+)*\s+\S|Table\s+\d+|表\s*\d+)', top_lines[0], re.I):return
        geometric_mode = True
    a,b=current['location']['bbox'],previous['location']['bbox']
    if a[1]>page_height*.35 or b[3]<previous['location'].get('page_height',page_height)*.65:return
    tol = 3 if geometric_mode else 2
    if len(current['headers'])!=len(previous_rows[hi]) or abs(a[0]-b[0])>tol or abs(a[2]-b[2])>tol:return
    def boundaries(t):
        return sorted({x for row in t.get('cell_sources',[]) for c in row if c.get('bbox') for x in (c['bbox'][0],c['bbox'][2])})
    x,y=boundaries(current),boundaries(previous)
    if not x or len(x)!=len(y) or any(abs(i-j)>tol for i,j in zip(x,y)):return
    headers=previous_rows[hi]
    value_cols=[i for i,h in enumerate(headers) if role(h)=='value' or extract_header_unit(h)]
    def numeric(i,value):
        found=extract_header_unit(headers[i])
        return not value or NUMBER.fullmatch(value) or components(value,found)
    if not value_cols or not all(len(r)==len(headers) and all(numeric(i,r[i]) for i in value_cols) for r in current_rows):return
    current['headers']=list(headers);current['rows']=current_rows
    origin = dict(previous.get('header_origin') or {'page':previous['location']['page'],'table':previous['name'],'row':hi+1})
    if geometric_mode:
        origin['continuation_mode'] = 'geometric'
    current['header_origin']=origin
    current['location']['header_origin']=current['header_origin']
    current['cell_sources'].insert(0,previous.get('cell_sources',[[]])[hi])


def render_tables(tables, prefix=''):
    """Render original cell strings, recording offsets and physical cell anchors."""
    parts = [prefix] if prefix else []
    locations = []
    offset = len(prefix)
    for index, table in enumerate(tables):
        if parts:
            parts.append('\n\n'); offset += 2
        title = table['name'] + '\n'
        parts.append(title); offset += len(title)
        table['table_id'] = table.get('table_id', 'T' + str(index + 1))
        spans = [];normalized=[]
        for ri, row in enumerate([table['headers'], *table['rows']]):
            if ri:
                parts.append('\n'); offset += 1
            # Escape separators inside a source cell so columns cannot shift.
            values=[str(v).replace('|', '¦').replace('\n', ' ') for v in row]
            for ci,(original,value) in enumerate(zip(row,values)):
                if str(original)!=value:
                    sources=table.setdefault('cell_sources',[[] for _ in [table['headers'],*table['rows']]])
                    while len(sources)<=ri:sources.append([])
                    while len(sources[ri])<len(row):sources[ri].append({})
                    sources[ri][ci].setdefault('source_text',str(original))
            normalized.append(values)
            line = ' | '.join(values)
            span = {'start': offset, 'end': offset + len(line), 'kind': 'table_row',
                    'table_id': table['table_id'], 'table': table['name'], 'row': ri + 1,
                    **table.get('location', {})}
            spans.append(span); locations.append(span)
            parts.append(line); offset += len(line)
        table['row_spans'] = spans
        table['headers'],table['rows']=normalized[0],normalized[1:]
    return ''.join(parts), locations


def text_tables(text):
    """Recognize explicit pipe matrices; never split prose on whitespace."""
    out = []; rows = []; spans = []; offset = 0
    def finish():
        if len(rows) >= 2:
            out.append({'name': 'table-' + str(len(out)+1), 'table_id': 'T' + str(len(out)+1),
                        'headers': rows[0], 'rows': rows[1:], 'row_spans': list(spans)})
        rows.clear(); spans.clear()
    for line in text.splitlines(keepends=True):
        raw = line.rstrip('\r\n')
        cells = [v.strip() for v in raw.strip().strip('|').split('|')]
        if '|' in raw and len(cells) >= 3:
            if all(re.fullmatch(r'[:\- ]+', v) for v in cells):
                offset += len(line); continue
            if rows and len(cells) != len(rows[0]): finish()
            rows.append(cells); spans.append({'start': offset, 'end': offset+len(raw), 'row': len(rows)})
        else: finish()
        offset += len(line)
    finish()
    return out


def table_cells(text, tables):
    """Lossless grid evidence also covers layouts whose schema is unresolved.

    These are cells, not asserted measurements. No first-row/header or merged
    multi-line list is promoted to a confirmed engineering relationship.
    """
    out=[]
    for table in tables or text_tables(text):
        spans=table.get('row_spans',[]);sources=table.get('cell_sources',[])
        for ri,row in enumerate([table.get('headers',[]),*table.get('rows',[])]):
            if ri>=len(spans):continue
            span=spans[ri];a,b=span['start'],span['end']
            if not 0<=a<b<=len(text):continue
            for ci,value in enumerate(row):
                if not str(value).strip():continue
                loc={**table.get('location',{}),'table':table['name'],'row':ri+1,'column':ci+1}
                if ri<len(sources) and ci<len(sources[ri]):loc['cell']=sources[ri][ci]
                out.append({'raw_value':str(value),
                            **({'original_cell_text':sources[ri][ci]['source_text']} if ri<len(sources) and ci<len(sources[ri]) and 'source_text' in sources[ri][ci] else {}),
                            'status':'source_cell_not_measurement',
                            'evidence':{'start':a,'end':b,'quote':text[a:b],'location':loc}})
                if len(out)>=MAX_CELLS:return out
    return out


def table_properties(text, tables=None):
    """Keep row context and bounds separate. No dates, verdicts or causality inferred."""
    records = []; issues = []; count = 0
    for table in tables if tables is not None else text_tables(text):
        matrix = [table.get('headers', []), *table.get('rows', [])]
        spans = table.get('row_spans', [])
        count += sum(len(r) for r in matrix)
        if count > MAX_CELLS:
            issues.append({'table': table['name'], 'reason': 'cell_limit'}); break
        # A labelled schema row is required. Titles and metadata before it are
        # preserved, but never guessed to be a header or forward-filled.
        hi = header_index(matrix)
        if hi is None:
            issues.append({'table': table['name'], 'reason': 'unresolved_header'}); continue
        header_row=hi
        headers = [str(v).strip() for v in matrix[header_row]]
        roles = [role(v) for v in headers]
        paths=[[v] for v in headers];first_header=header_row
        sources=table.get('cell_sources',[])
        for hi in range(header_row-1,-1,-1):
            for ci in range(len(headers)):
                source=sources[hi][ci] if hi<len(sources) and ci<len(sources[hi]) else {}
                if (source.get('merge') or source.get('anchor')) and ci<len(matrix[hi]) and matrix[hi][ci] and matrix[hi][ci] not in paths[ci]:
                    paths[ci].insert(0,str(matrix[hi][ci]));first_header=hi
        metric_col = next((i for i, r in enumerate(roles) if r == 'attribute'), None)
        value_cols = [i for i, r in enumerate(roles) if r == 'value']
        def header_unit(i):
            found=re.search(r'[（(]('+UNIT+r')[)）]',' '.join(paths[i]))
            return found[1] if found else None
        if not value_cols:
            for i,r in enumerate(roles):
                values=[str(row[i]).strip() for row in matrix[header_row+1:] if len(row)==len(headers) and str(row[i]).strip() and row!=headers]
                if r is None and values and all(NUMBER.fullmatch(v) or components(v,header_unit(i)) for v in values) and (header_unit(i) or all(NUMBER.fullmatch(v) and NUMBER.fullmatch(v)['unit'] for v in values)):
                    value_cols.append(i);roles[i]='value'
        if metric_col is not None and not value_cols:
            # Matrix: each other column is a distinct condition/product. It is
            # not safe to call a numeric column an actual measurement.
            issues.append({'table': table['name'], 'reason': 'unresolved_value_column'}); continue
        header_span = spans[first_header] if first_header < len(spans) else None
        for ri in range(header_row + 1, len(matrix)):
            row = [str(v).strip() for v in matrix[ri]]
            if row == headers:
                header_span=spans[ri] if ri<len(spans) else header_span
                continue
            if not any(row):continue
            if len(row) != len(headers) or not header_span or ri >= len(spans):
                issues.append({'table': table['name'], 'row': ri+1, 'reason': 'unresolved_row_shape'}); continue
            if any(role(row[i]) == 'value' for i in value_cols):
                issues.append({'table': table['name'], 'row': ri+1, 'reason': 'nested_header'}); continue
            for vi in value_cols:
                label = row[metric_col] if metric_col is not None else headers[vi]
                raw = row[vi]
                if not label or not raw or raw.startswith(('#REF!', '#DIV/0!', '#VALUE!', '#N/A')): continue
                unit_values = [row[i] for i, r in enumerate(roles) if r == 'unit' and row[i]]
                explicit_unit = unit_values[0] if len(set(unit_values)) == 1 else header_unit(vi)
                value, unit, operator = scalar(raw, explicit_unit)
                # Every non-value dimension remains part of this row's scope.
                dimensions = [{'attribute': headers[i], 'raw_value': v, 'role': roles[i] or 'dimension'}
                              for i, v in enumerate(row) if v and i != metric_col and i != vi and roles[i] not in {'value', 'unit', 'lower', 'upper', 'specification', 'verdict'}]
                if len(value_cols)>1:
                    dimensions.append({'attribute':'source_column','raw_value':headers[vi],'role':'dimension'})
                start, end = header_span['start'], spans[ri]['end']
                if not 0 <= start < end <= len(text): continue
                proof = {'quote': text[start:end], 'start': start, 'end': end,
                         'location': {**table.get('location', {}), 'kind': 'table', 'table': table['name'],
                                      'table_id': table.get('table_id'), 'row': ri+1, 'column': vi+1}}
                # Merged headers/cells are expanded only from declared physical
                # merges, with their original anchor retained for audit.
                cells = table.get('cell_sources', [])
                if ri < len(cells) and vi < len(cells[ri]): proof['location']['cell'] = cells[ri][vi]
                def field(r): return [row[i] for i, x in enumerate(roles) if x == r and row[i]]
                models, versions, equipment = field('model'), field('version'), field('equipment')
                bounds = {r: field(r) for r in ('lower', 'upper', 'specification') if field(r)}
                verdict = field('verdict')
                record={'entity': (equipment or models or [None])[0] if len(set(equipment or models)) == 1 else None,
                                'attribute': label, 'aliases': [a for a in aliases(label) if a!=unit], 'raw_value': raw, 'value': value, 'unit': unit,
                                'operator': operator, 'models': models, 'versions': versions,
                                'conditions': [d['attribute']+': '+d['raw_value'] for d in dimensions],
                                'dimensions': dimensions, 'bounds': bounds, 'reported_verdict': verdict,
                                'header_path':paths[vi],
                                'status': 'source_quote', 'evidence': proof, 'extraction_version': EXTRACTION_VERSION,
                                'assessment': 'reported_only' if verdict else 'unknown'}
                original=cells[ri][vi].get('source_text',raw) if ri<len(cells) and vi<len(cells[ri]) else raw
                parts=components(original,explicit_unit)
                if parts:
                    for part in parts:
                        records.append({**record,**part,'conditions':record['conditions']+(['cell @ '+part['cell_context']] if part['cell_context'] else []),
                                        'dimensions':record['dimensions']+[{'attribute':'source_qualifier','raw_value':part['qualifier'],'role':'dimension'}]})
                        records[-1]['conditions'].append('source_qualifier: '+part['qualifier'])
                else:records.append(record)
                if len(records) >= MAX_RECORDS:
                    issues.append({'table': table['name'], 'reason': 'record_limit'}); return records, issues
    return records, issues


def assess_bounds(record):
    """Arithmetic over explicit compatible bounds, never an inferred FAIL cause."""
    from decimal import Decimal, InvalidOperation
    try:
        if record.get('operator') or not record.get('unit'):return {'status':'unresolved'}
        value=Decimal(record['value'])
        checks=[]
        for kind in ('lower','upper'):
            limits=record.get('bounds',{}).get(kind,[])
            if not limits:continue
            if len(limits)!=1:return {'status':'unresolved'}
            number,unit,operator=scalar(limits[0],record['unit'])
            if unit!=record['unit'] or operator not in (None,'<','<=','≤','>','>=','≥'):return {'status':'unresolved'}
            limit=Decimal(number)
            if kind=='lower' and operator in ('<','<=','≤') or kind=='upper' and operator in ('>','>=','≥'):return {'status':'unresolved'}
            checks.append((value>limit if operator=='>' else value>=limit) if kind=='lower' else (value<limit if operator=='<' else value<=limit))
        if not checks or not value.is_finite():return {'status':'unresolved'}
        outcome='PASS' if all(checks) else 'FAIL'
        reported=record.get('reported_verdict',[])
        return {'status':'computed_from_explicit_bounds','calculated_verdict':outcome,
                'reported_verdict_consistent':reported[0].upper()==outcome if len(reported)==1 and reported[0].upper() in {'PASS','FAIL'} else None,
                'evidence':record['evidence'],'root_cause':'unknown'}
    except (InvalidOperation,ValueError,KeyError,TypeError):return {'status':'unresolved'}


def compare_tables(documents):
    """Source-backed descriptive comparison; unmatched conditions are explicit."""
    import json
    groups={}
    for doc in documents:
        for record in doc['analysis'].get('engineering_tables',{}).get('records',[]):
            key=(record['attribute'].casefold(),record['unit'])
            groups.setdefault(key,[]).append({'document_key':doc['document']['key'],'record':record,'assessment':assess_bounds(record)})
    out=[]
    for (attribute,unit),claims in groups.items():
        if len({c['document_key'] for c in claims})<2:continue
        scopes={json.dumps({k:c['record'].get(k) for k in ('conditions','models','versions','bounds')},sort_keys=True,ensure_ascii=False) for c in claims}
        complete=bool(unit) and all(c['record']['conditions'] and c['record'].get('numeric_status')!='scaled_notation_not_normalized' for c in claims)
        out.append({'attribute':attribute,'unit':unit,'claims':claims,
                    'comparison_status':'matching_explicit_scope' if len(scopes)==1 and complete else 'descriptive_only_scope_differs_or_incomplete',
                    'causal_conclusions':[]})
    return out[:60]


# ---------------------------------------------------------------------------
# Stage 3B Structured RAG: Footnotes, Condition Binding, Unified Evidence,
# and 3-Tier Cross-Document Comparability (all gated by KM_STAGE3B_STRUCTURED_RAG)
# ---------------------------------------------------------------------------

_FOOTNOTE_LINE = re.compile(r'^\s*(?:[\*†‡]+\s*)?(?:(?:註|注|Note|Footnote)\s*\d*\s*[:：.)]?\s*|[\*†‡]+\s*|\[\d+\]\s*[:：.)]?\s*)(.+)$', re.I)
_HEADING_LINE = re.compile(r'^\s*(?:#{1,6}\s+\S|\d+(?:\.\d+){0,3}[.)、\s]+\S)')
_CAPTION_COND_HINT = re.compile(
    r'測試條件|測試環境|條件|設定|型號|機種|產品|韌體|版本|頻段|頻寬|溫度|協定|table\s*\d+|表\s*\d+|'
    r'\b(?:dut|model|product|firmware|fw|sw|band|channel|bandwidth|bw|temp|temperature|protocol|config|configuration|condition|conditions|802\.11\w*|wi-fi\s*\d\w*|5g\s*nr|lte|en-dc)\b',
    re.I,
)


def extract_table_context(text: str, table_start: int, table_end: int, next_table_start: int | None = None, prev_table_end: int = 0) -> dict:
    """Bounded scan of caption lines immediately above and footnote lines immediately below one table."""
    if not text or not (0 <= table_start < table_end <= len(text)):
        return {'condition_quotes': [], 'footnote_units': {}, 'unit_conflict': False}

    lines_with_offsets: list[tuple[int, int, str]] = []
    pos = 0
    for raw_line in text.splitlines(keepends=True):
        stripped = raw_line.rstrip('\r\n')
        lines_with_offsets.append((pos, pos + len(stripped), stripped))
        pos += len(raw_line)

    condition_quotes: list[dict] = []
    # Pre-table caption / condition lines (bounded to 6 lines after prev_table_end, within same section)
    pre_candidates = [ln for ln in lines_with_offsets if ln[1] <= table_start and ln[0] >= prev_table_end]
    blank_run = 0
    collected_pre = []
    for start, end, line in reversed(pre_candidates[-8:]):
        s = line.strip()
        if not s:
            blank_run += 1
            if blank_run > 2:
                break
            continue
        if '|' in s and len([c for c in s.strip('|').split('|') if c.strip()]) >= 3:
            break
        blank_run = 0
        if _CAPTION_COND_HINT.search(s):
            collected_pre.append({'quote': s, 'start': start, 'end': end, 'origin': 'caption'})
        if _HEADING_LINE.match(s):
            break
    condition_quotes.extend(reversed(collected_pre))

    # Post-table footnotes (bounded to 8 lines before next table or next heading)
    limit_end = next_table_start if next_table_start is not None else len(text)
    post_candidates = [ln for ln in lines_with_offsets if ln[0] >= table_end and ln[1] <= limit_end]
    footnote_units: dict[str, str] = {}
    unit_conflict = False
    blank_run = 0
    for start, end, line in post_candidates[:10]:
        s = line.strip()
        if not s:
            blank_run += 1
            if blank_run > 1:
                break
            continue
        if _HEADING_LINE.match(s) or ('|' in s and len([c for c in s.strip('|').split('|') if c.strip()]) >= 3):
            break
        m = _FOOTNOTE_LINE.match(s)
        if not m:
            break
        blank_run = 0
        body = m.group(1).strip()
        condition_quotes.append({'quote': s, 'start': start, 'end': end, 'origin': 'footnote'})
        # Parse explicit unit declarations in footnotes without guessing
        for upat in (
            r'(?:(?:all\s+)?(?P<scope>[A-Za-z\u3400-\u9fff0-9/_ -]{0,30}?)\s*(?:values?|measurements?|units?|數值|量測值|單位)\s*(?:are\s+)?(?:in|is|=|:|：|為)\s*(?P<unit>' + UNIT + r'))',
            r'(?:unit|units|單位)\s*[:：=為]\s*(?P<unit>' + UNIT + r')',
        ):
            for um in re.finditer(upat, body, re.I):
                cand = um.group('unit').strip().rstrip('.。,;；，')
                if not is_known_unit_token(cand):
                    continue
                scope_raw = (um.groupdict().get('scope') or '').strip().casefold()
                scope_key = scope_raw if scope_raw and scope_raw not in {'all', 'table', 'this table', '所有', '全部', '本表'} else '__table__'
                existing = footnote_units.get(scope_key)
                if existing and existing != cand:
                    unit_conflict = True
                else:
                    footnote_units[scope_key] = cand

    return {'condition_quotes': condition_quotes, 'footnote_units': footnote_units, 'unit_conflict': unit_conflict}


def _dedup_list(items: list[str]) -> list[str]:
    out = []
    seen = set()
    for item in items:
        s = re.sub(r'\s+', ' ', str(item or '').strip())
        if not s:
            continue
        key = unicodedata.normalize('NFKC', s).casefold()
        if key not in seen:
            seen.add(key)
            out.append(s)
    return out


def _extract_conditions_from_text(snippet: str, buckets: dict[str, list[str]]) -> None:
    """Extract only explicit, source-stated engineering condition tokens from a snippet."""
    s = str(snippet or '')
    if not s.strip():
        return
    # Explicit key=value / key: value pairs inside caption/footnote
    cleaned_s = re.sub(r'\b(?:Test\s*Conditions?|Conditions?|測試條件|測試環境)\s*[:：]\s*(?=(?:DUT|Product|Model|Firmware|FW|SW|Version|Band|Channel|CH|Bandwidth|BW|Temp|Temperature|Protocol|型號|機種|產品|韌體|版本|頻段|頻寬|溫度|協定)\s*[:：=])', '', s, flags=re.I)
    for km in re.finditer(
        r'(?:(?P<key>DUT|Product|Model|Firmware|FW|SW|Version|Band|Channel|CH|Bandwidth|BW|Temp|Temperature|Protocol|Config|Configuration|Test\s*Mode|Mode|Test\s*Condition|型號|機種|產品|韌體版本|韌體|軟體版本|版本|頻段|通道|頻道|頻寬|環境溫度|溫度|協定|測試條件|測試環境|設定)\s*[:：=]\s*(?P<val>[^,;，；|\n)）]{1,48}))',
        cleaned_s,
        re.I,
    ):
        k_norm = unicodedata.normalize('NFKC', km.group('key')).strip().casefold()
        v = km.group('val').strip()
        if not v:
            continue
        for bucket, vocab in _CONDITION_LABELS.items():
            if k_norm in vocab:
                buckets[bucket].append(v)
                break
    # Explicit inline RF / thermal / protocol / MIMO tokens
    for bm in re.finditer(r'\b(2\.4\s*GHz|5\s*GHz|6\s*GHz|n\d{1,3}|B\d{1,2})\b', s, re.I):
        tok = bm.group(1)
        if tok[0].lower() in {'n', 'b'} and not re.search(r'(?:band|nr|lte|5g|頻段|ch|bw|mhz)', s, re.I):
            continue
        buckets['band'].append(re.sub(r'\s+', '', tok))
    for chm in re.finditer(r'\b(?:CH|Ch|Channel)\s*[-:#]?\s*(\d{1,3})\b', s):
        buckets['channel'].append('CH' + chm.group(1))
    for bwm in re.finditer(r'\b(?:BW\s*)?(20|40|80|100|160|320)\s*MHz\b', s, re.I):
        buckets['bandwidth'].append(bwm.group(1) + 'MHz')
    for att in re.finditer(r'(?<![A-Za-z0-9])(\d+(?:\.\d+)?)\s*dB\b', s):
        buckets['test_configuration'].append('attenuation:' + att.group(1) + 'dB')
    for tm in re.finditer(r'([-+]?\d+(?:\.\d+)?)\s*(?:°\s*C|℃)\b', s):
        buckets['temperature'].append(tm.group(1) + '°C')
    for zt in re.finditer(r'(室溫|常溫|高溫|低溫)', s):
        buckets['temperature'].append(zt.group(1))
    for pm in re.finditer(r'\b(IEEE\s*802\.11[a-z]{1,2}|802\.11[a-z]{1,2}|Wi-Fi\s*[4567]E?|5G\s*NR|LTE-A?|EN-DC|TCP(?:\s*\([^)]+\))?|UDP|MCS\d{1,2})\b', s, re.I):
        buckets['protocol'].append(re.sub(r'\s+', ' ', pm.group(1).strip()))
    for cm in re.finditer(r'\b(\d+x\d+\s*MIMO|Conducted|Radiated|DL|UL|TX|RX|OTA|Chamber)\b', s, re.I):
        buckets['test_configuration'].append(cm.group(1).strip())


def bind_engineering_conditions(
    dimensions: list[dict],
    header_path: list[str],
    models: list[str],
    versions: list[str],
    context_quotes: list[dict] | None = None,
) -> dict:
    """Bind engineering conditions strictly from row dimensions, header path, and table-local context."""
    buckets: dict[str, list[str]] = {
        'product_dut': list(models or []),
        'firmware_version': list(versions or []),
        'band': [],
        'channel': [],
        'bandwidth': [],
        'temperature': [],
        'protocol': [],
        'test_configuration': [],
        'other': [],
    }
    for dim in dimensions or []:
        attr = unicodedata.normalize('NFKC', str(dim.get('attribute') or '')).strip().casefold()
        raw_val = str(dim.get('raw_value') or '').strip()
        if not raw_val:
            continue
        matched_bucket = None
        for bucket, vocab in _CONDITION_LABELS.items():
            if attr in vocab:
                matched_bucket = bucket
                break
        if matched_bucket:
            buckets[matched_bucket].append(raw_val)
            if matched_bucket == 'test_configuration':
                _extract_conditions_from_text(raw_val, buckets)
        else:
            before_counts = {k: len(v) for k, v in buckets.items()}
            _extract_conditions_from_text(f'{dim.get("attribute")}: {raw_val}', buckets)
            if all(len(buckets[k]) == before_counts[k] for k in buckets if k != 'other'):
                buckets['other'].append(f'{dim.get("attribute")}: {raw_val}')

    for hdr in header_path or []:
        _extract_conditions_from_text(str(hdr), buckets)

    evidence_quotes = []
    for cq in context_quotes or []:
        _extract_conditions_from_text(cq.get('quote', ''), buckets)
        evidence_quotes.append({k: cq[k] for k in ('quote', 'start', 'end', 'origin') if k in cq})

    return {**{k: _dedup_list(v) for k, v in buckets.items()}, 'evidence_quotes': evidence_quotes}


def _merge_spans_across_col(merge_ref: str, col_1based: int) -> bool:
    """Return True if an Excel merge range (e.g. 'C4:F4') strictly crosses col_1based horizontally."""
    m = re.fullmatch(r'([A-Za-z]+)\d+:([A-Za-z]+)\d+', str(merge_ref or '').strip())
    if not m:
        return False
    def _col_idx(letters: str) -> int:
        n = 0
        for ch in letters.upper():
            n = n * 26 + (ord(ch) - ord('A') + 1)
        return n
    return _col_idx(m.group(1)) <= col_1based <= _col_idx(m.group(2)) and _col_idx(m.group(1)) < _col_idx(m.group(2))


def _extract_local_unit_decl(row: list[str]) -> list[str]:
    """Extract explicit standalone unit declarations (e.g. 'Unit：Mbps', '單位: dBm') from one sub-table pre-header row."""
    found: list[str] = []
    for cell in row:
        txt = str(cell or '').strip()
        if not txt:
            continue
        m = re.search(r'(?:^|[\s（(])(?:unit|units|單位)\s*[:：=為]\s*(' + UNIT + r')\b', txt, re.I)
        if m and is_known_unit_token(m.group(1)):
            found.append(m.group(1).strip())
    return found


def split_horizontal_subtables(table: dict) -> list[dict]:
    """Split a worksheet containing horizontally side-by-side sub-tables separated by true blank columns.

    Respects declared Excel merged cells so a blank inside a horizontal merge is NEVER treated
    as a separator. Preserves physical cell_sources, row_spans, and original row indices.
    """
    matrix = [table.get('headers', []), *table.get('rows', [])]
    if not matrix:
        return [table]
    width = max((len(r) for r in matrix), default=0)
    if width < 5:
        return [table]
    padded = [list(r) + [''] * (width - len(r)) for r in matrix]
    sources = table.get('cell_sources', [])
    row_spans = table.get('row_spans', [])

    # Identify true blank separator columns (empty in every row AND not crossed by any horizontal merge)
    sep_cols = set()
    for ci in range(width):
        if all(not str(padded[ri][ci] or '').strip() for ri in range(len(padded))):
            crossed = False
            for ri in range(len(padded)):
                if ri < len(sources) and ci < len(sources[ri]):
                    meta = sources[ri][ci] or {}
                    if meta.get('merge') and _merge_spans_across_col(meta['merge'], ci + 1):
                        crossed = True
                        break
            if not crossed:
                sep_cols.add(ci)

    # Group contiguous non-separator column ranges
    blocks: list[tuple[int, int]] = []
    start_c = None
    for ci in range(width):
        if ci not in sep_cols:
            if start_c is None:
                start_c = ci
        else:
            if start_c is not None:
                blocks.append((start_c, ci))
                start_c = None
    if start_c is not None:
        blocks.append((start_c, width))

    # Only split when >= 2 genuine multi-column blocks exist
    meaningful = [b for b in blocks if (b[1] - b[0]) >= 2]
    if len(meaningful) < 2:
        return [table]

    subtables: list[dict] = []
    base_name = str(table.get('name') or 'table')
    base_tid = str(table.get('table_id') or 'T1')
    for bi, (c0, c1) in enumerate(meaningful, 1):
        # Trim trailing empty rows within THIS sub-table block only (keep leading rows for exact row/span alignment)
        last_non_empty = -1
        for ri in range(len(padded)):
            if any(str(padded[ri][ci] or '').strip() for ci in range(c0, c1)):
                last_non_empty = ri
        if last_non_empty < 1:
            continue
        sub_matrix = [padded[ri][c0:c1] for ri in range(last_non_empty + 1)]
        sub_sources = [
            [(sources[ri][ci] if ri < len(sources) and ci < len(sources[ri]) else {}) for ci in range(c0, c1)]
            for ri in range(last_non_empty + 1)
        ]
        sub_spans = list(row_spans[:last_non_empty + 1]) if row_spans else []
        subtables.append({
            **table,
            'name': f'{base_name}#sub{bi}',
            'table_id': f'{base_tid}.{bi}',
            'headers': sub_matrix[0],
            'rows': sub_matrix[1:],
            'cell_sources': sub_sources,
            'row_spans': sub_spans,
            'location': {**(table.get('location') or {}), 'subtable_index': bi, 'col_range': [c0 + 1, c1]},
        })
    return subtables if len(subtables) >= 2 else [table]


def _stage3b_header_and_metadata(matrix: list[list[str]], sources: list[list[dict]]) -> tuple[int | None, str | None, bool, list[dict]]:
    """Locate header row plus strictly table-local pre-header unit & condition declarations.

    Supports multi-row engineering headers (e.g. 'BW | Channel | TCP (SAW)' over 'TX | RX'
    or '123dB | 122dB | ...' over 'TCP (SAW)' over 'TX | RX') when an explicit local unit
    declaration (e.g. 'Unit：Mbps') exists above the header inside the same sub-table.
    """
    hi = header_index(matrix)
    local_units: list[str] = []
    local_conds: list[dict] = []

    def _scan_meta_above(limit_row: int):
        units: list[str] = []
        conds: list[dict] = []
        for ri in range(limit_row):
            row = [str(v or '').strip() for v in matrix[ri]]
            if not any(row):
                continue
            units.extend(_extract_local_unit_decl(row))
            uniq_non_empty = list(dict.fromkeys(v for v in row if v))
            # Explicit key/value pre-header row (e.g. '衰減 | 60dB') or merged title line (e.g. 'US Throughput')
            if len(uniq_non_empty) == 2 and not NUMBER.fullmatch(uniq_non_empty[0]) and not _extract_local_unit_decl(row):
                conds.append({'quote': f'{uniq_non_empty[0]}: {uniq_non_empty[1]}', 'origin': 'subtable_meta'})
            elif len(uniq_non_empty) == 1 and not _extract_local_unit_decl(row) and not NUMBER.fullmatch(uniq_non_empty[0]):
                conds.append({'quote': uniq_non_empty[0], 'origin': 'subtable_title'})
        return units, conds

    def _is_leaf_subheader(parent_idx: int) -> bool:
        nxt_idx = parent_idx + 1
        if nxt_idx >= len(matrix):
            return False
        nxt = [str(v or '').strip() for v in matrix[nxt_idx]]
        if sum(bool(v) for v in nxt) < 2:
            return False
        if _is_unit_subheader_row(nxt, matrix[parent_idx]):
            return False
        # Must contain only non-numeric labels (no measured numbers and not all missing markers)
        if any(NUMBER.fullmatch(v) or _is_missing_marker(v) for v in nxt if v):
            return False
        return True

    if hi is not None:
        while _is_leaf_subheader(hi):
            hi += 1
        local_units, local_conds = _scan_meta_above(hi)
        uniq_u = list(dict.fromkeys(local_units))
        return hi, (uniq_u[0] if len(uniq_u) == 1 else None), (len(uniq_u) > 1), local_conds

    # Fallback for multi-row matrix headers whose unit sits in a subtable-local pre-header row (e.g. 'Unit：Mbps')
    # Find the deepest non-numeric header row that sits directly above numeric/missing data rows.
    scan_limit = min(len(matrix) - 1, 12)
    for cand in range(scan_limit - 1, -1, -1):
        row = [str(v or '').strip() for v in matrix[cand]]
        if sum(bool(v) for v in row) < 2:
            continue
        if any(NUMBER.fullmatch(v) for v in row if v):
            continue
        # Must not be a pure unit declaration line itself
        if _extract_local_unit_decl(row) and sum(bool(v) for v in row) == len(_extract_local_unit_decl(row)):
            continue
        units_above, conds_above = _scan_meta_above(cand)
        # Also allow a sibling pre-header row to carry a unit declaration only if it is above cand
        if not units_above:
            continue
        # Check that rows beneath cand contain numeric columns (allowing explicit '-' missing markers)
        data_rows = matrix[cand + 1:]
        if not data_rows:
            continue
        num_cols = 0
        for ci in range(len(row)):
            if not row[ci]:
                continue
            vals = [str(r[ci] or '').strip() for r in data_rows if len(r) == len(row) and str(r[ci] or '').strip()]
            non_missing = [v for v in vals if not _is_missing_marker(v)]
            if len(non_missing) >= 2 and all(NUMBER.fullmatch(v) for v in non_missing):
                # Skip pure integer index/channel column if column label is clearly channel/index
                if unicodedata.normalize('NFKC', row[ci]).strip().casefold() in {'channel', 'ch', '通道', '頻道', 'no', 'index', 'id'}:
                    continue
                num_cols += 1
        if num_cols >= 1:
            uniq_u = list(dict.fromkeys(units_above))
            return cand, (uniq_u[0] if len(uniq_u) == 1 else None), (len(uniq_u) > 1), conds_above

    return None, None, False, []


def _resolve_nested_header_paths(matrix: list[list[str]], header_row: int, sources: list[list[dict]]) -> tuple[list[list[str]], int]:
    """Climb merged parent header rows or deterministic multi-level repeating sub-header rows."""
    headers = [str(v).strip() for v in matrix[header_row]]
    paths = [[v] if v else [] for v in headers]
    first_header = header_row
    for hi in range(header_row - 1, -1, -1):
        row = [str(v).strip() for v in matrix[hi]]
        if len(row) != len(headers):
            break
        # Stop climbing at a pure unit declaration or 1-2 cell pre-header metadata/title row
        if _extract_local_unit_decl(row):
            break
        non_empty_row = [(ci, v) for ci, v in enumerate(row) if v]
        if len(non_empty_row) <= 2 and not any((sources[hi][ci].get('merge') or sources[hi][ci].get('anchor')) for ci, _ in non_empty_row if hi < len(sources) and ci < len(sources[hi])):
            # Check if those 1-2 cells sit above a key/value metadata line like '衰減 | 60dB'
            if len(non_empty_row) == 1 or (len(non_empty_row) == 2 and NUMBER.fullmatch(non_empty_row[1][1])):
                break
        # Explicit declared merge / anchor metadata (Excel / PDF ruled tables)
        merged_hit = False
        for ci in range(len(headers)):
            src = sources[hi][ci] if hi < len(sources) and ci < len(sources[hi]) else {}
            if (src.get('merge') or src.get('anchor')) and row[ci] and row[ci] not in paths[ci]:
                paths[ci].insert(0, row[ci])
                first_header = hi
                merged_hit = True
            elif stage3b_structured_rag_enabled() and not headers[ci] and row[ci] and row[ci] not in paths[ci]:
                # Vertical column label sitting one row above blank leaf cell (e.g. BW / Channel above TX / RX)
                paths[ci].insert(0, row[ci])
                first_header = hi
                merged_hit = True
        if merged_hit:
            continue
        # Deterministic nested header group row without explicit merge metadata:
        # requires non-numeric parent labels + repeated sub-headers in header_row (e.g. DL/UL under 5GHz & 6GHz).
        if stage3b_structured_rag_enabled():
            if not non_empty_row or any(NUMBER.fullmatch(v) for _, v in non_empty_row):
                break
            non_empty_headers = [h for h in headers if h]
            has_repeated_sub = len(non_empty_headers) != len(set(non_empty_headers))
            if not has_repeated_sub:
                break
            current_group = None
            for ci in range(len(headers)):
                if row[ci]:
                    current_group = row[ci]
                if current_group and current_group not in paths[ci]:
                    # Do not propagate a group header onto the metric/attribute column
                    if role(headers[ci]) != 'attribute':
                        paths[ci].insert(0, current_group)
                        first_header = hi
    return [p or [''] for p in paths], first_header


def structured_table_evidence(text: str, tables=None, *, source_version: dict | None = None) -> list[dict]:
    """Build Stage 3B unified structured engineering evidence (resolved + explicit unresolved).

    Strictly preserves raw values, source_cell anchors, and source_version.
    Never guesses missing units, missing conditions, or ambiguous cell mappings.
    """
    if not stage3b_structured_rag_enabled():
        return []
    raw_tables = tables if tables is not None else text_tables(text)
    table_list: list[dict] = []
    for t in raw_tables:
        table_list.extend(split_horizontal_subtables(t))
    out: list[dict] = []
    cell_total = 0

    for idx, table in enumerate(table_list):
        matrix = [table.get('headers', []), *table.get('rows', [])]
        spans = table.get('row_spans', [])
        sources = table.get('cell_sources', [])
        cell_total += sum(len(r) for r in matrix)
        table_start = spans[0]['start'] if spans else 0
        table_end = spans[-1]['end'] if spans else 0
        prev_end = table_list[idx - 1]['row_spans'][-1]['end'] if idx > 0 and table_list[idx - 1].get('row_spans') and table_list[idx - 1]['row_spans'][-1]['end'] <= table_start else 0
        next_start = table_list[idx + 1]['row_spans'][0]['start'] if idx + 1 < len(table_list) and table_list[idx + 1].get('row_spans') and table_list[idx + 1]['row_spans'][0]['start'] >= table_end else None
        ctx = extract_table_context(text, table_start, table_end, next_table_start=next_start, prev_table_end=prev_end)

        def make_unresolved(reason, metric_label, raw_val, row_num, col_num, hpath, start_off, end_off, cell_meta=None, extra_conds=None):
            loc = {**table.get('location', {}), 'kind': 'table', 'table': table['name'], 'table_id': table.get('table_id'),
                   'row': row_num, 'column': col_num, 'header_path': hpath, 'header_origin': table.get('header_origin'),
                   'start': start_off, 'end': end_off,
                   'quote': text[start_off:end_off] if 0 <= start_off < end_off <= len(text) else ''}
            if cell_meta:
                loc['cell'] = cell_meta
            return {
                'metric': metric_label or table['name'],
                'value': None,
                'raw_value': str(raw_val or ''),
                'unit': None,
                'unit_source': None,
                'operator': None,
                'conditions': extra_conds if extra_conds is not None else bind_engineering_conditions([], hpath, [], [], ctx['condition_quotes']),
                'source_cell': loc,
                'source_version': source_version,
                'status': 'unresolved',
                'unresolved_reason': reason,
                'bounds': {},
                'reported_verdict': [],
                'extraction_version': STRUCTURED_RAG_VERSION,
            }

        if cell_total > MAX_CELLS:
            out.append(make_unresolved('cell_limit', table['name'], '', 1, 1, [], table_start, table_end))
            break

        hi, subtable_unit, subtable_unit_conflict, subtable_conds = _stage3b_header_and_metadata(matrix, sources)
        if hi is None:
            out.append(make_unresolved('unresolved_header', table['name'], '', 1, 1, [], table_start, table_end))
            continue

        all_cond_quotes = [*ctx['condition_quotes'], *subtable_conds]
        header_row = hi
        paths, first_header = _resolve_nested_header_paths(matrix, header_row, sources)
        # Effective leaf header label falls back to parent header when leaf cell is vertically merged/blank (e.g. BW/Channel above TX/RX)
        headers = [str(matrix[header_row][ci] or '').strip() or (paths[ci][-1] if paths[ci] else '') for ci in range(len(matrix[header_row]))]
        roles = [role(v) for v in headers]

        # Optional unit sub-header row immediately after header_row
        sub_units: dict[int, str] = {}
        data_start = header_row + 1
        if data_start < len(matrix) and _is_unit_subheader_row(matrix[data_start], headers):
            for ci, cell in enumerate(matrix[data_start]):
                cleaned = re.sub(r'^[（(\[]\s*|\s*[)）\]]$', '', str(cell or '').strip()).strip()
                if is_known_unit_token(cleaned):
                    sub_units[ci] = cleaned
                    if cleaned not in paths[ci]:
                        paths[ci].append(cleaned)
            data_start += 1

        metric_col = next((i for i, r in enumerate(roles) if r == 'attribute'), None)
        value_cols = [i for i, r in enumerate(roles) if r == 'value']

        def col_unit(col_i: int) -> tuple[str | None, str | None]:
            if col_i in sub_units:
                return sub_units[col_i], 'subheader_row'
            hu = extract_header_unit(' '.join(paths[col_i]))
            if hu:
                return hu, 'header'
            if subtable_unit and not subtable_unit_conflict:
                return subtable_unit, 'subtable_header'
            return None, None

        def footnote_unit_for(label_text: str) -> tuple[str | None, bool]:
            low = str(label_text or '').casefold()
            matched = [u for sk, u in ctx['footnote_units'].items() if sk != '__table__' and sk in low]
            if len(set(matched)) > 1:
                return None, True
            if len(set(matched)) == 1:
                return matched[0], False
            if '__table__' in ctx['footnote_units']:
                return ctx['footnote_units']['__table__'], False
            return None, False

        if not value_cols:
            for ci, r in enumerate(roles):
                if r is not None:
                    continue
                # Never promote dimension/identifier columns (BW, Channel, Band, etc.) to measurement value columns
                h_low = unicodedata.normalize('NFKC', headers[ci]).strip().casefold()
                if h_low in {'channel', 'ch', '通道', '頻道', 'bw', 'bandwidth', '頻寬', 'band', '頻段', 'no', 'index', 'id'}:
                    continue
                cu, _ = col_unit(ci)
                fn_u, _ = footnote_unit_for(' '.join(paths[ci]))
                vals = [str(row[ci]).strip() for row in matrix[data_start:] if len(row) == len(headers) and str(row[ci]).strip() and row != headers]
                non_missing = [v for v in vals if not _is_missing_marker(v)]
                if not non_missing and not (vals and cu):
                    continue
                check_vals = non_missing or vals
                if all(NUMBER.fullmatch(v) or components(v, cu or fn_u) or any(v.startswith(e) for e in _FORMULA_ERRORS) or _is_missing_marker(v) for v in check_vals):
                    if cu or fn_u or all((NUMBER.fullmatch(v) and NUMBER.fullmatch(v)['unit']) or any(v.startswith(e) for e in _FORMULA_ERRORS) for v in non_missing):
                        if non_missing or all(_is_missing_marker(v) for v in vals):
                            value_cols.append(ci)
                            roles[ci] = 'value'

        if not value_cols:
            out.append(make_unresolved('unresolved_value_column', table['name'], '', header_row + 1, 1, headers, table_start, table_end))
            continue

        header_span = spans[first_header] if first_header < len(spans) else None
        for ri in range(data_start, len(matrix)):
            row = [str(v).strip() for v in matrix[ri]]
            if row == headers:
                header_span = spans[ri] if ri < len(spans) else header_span
                continue
            if not any(row):
                continue
            if len(row) != len(headers) or not header_span or ri >= len(spans):
                r_start = spans[ri]['start'] if ri < len(spans) else table_start
                r_end = spans[ri]['end'] if ri < len(spans) else table_end
                out.append(make_unresolved('unresolved_row_shape', table['name'], ' | '.join(row), ri + 1, 1, headers, r_start, r_end))
                continue
            if any(role(row[i]) == 'value' for i in value_cols):
                out.append(make_unresolved('nested_header', table['name'], ' | '.join(row), ri + 1, 1, headers, spans[ri]['start'], spans[ri]['end']))
                continue

            for vi in value_cols:
                label = row[metric_col] if metric_col is not None else ' / '.join(p for p in paths[vi] if p and p != sub_units.get(vi))
                raw = row[vi]
                if not label or not raw:
                    continue
                start, end = header_span['start'], spans[ri]['end']
                if not 0 <= start < end <= len(text):
                    continue
                cell_meta = sources[ri][vi] if ri < len(sources) and vi < len(sources[ri]) else None

                dimensions = [
                    {'attribute': headers[i], 'raw_value': v, 'role': roles[i] or 'dimension'}
                    for i, v in enumerate(row)
                    if v and i != metric_col and i != vi and roles[i] not in {'value', 'unit', 'lower', 'upper', 'specification', 'verdict'}
                ]
                if len(value_cols) > 1:
                    dimensions.append({'attribute': 'source_column', 'raw_value': ' / '.join(p for p in paths[vi] if p), 'role': 'dimension'})

                def field(r_name):
                    return [row[i] for i, x in enumerate(roles) if x == r_name and row[i]]

                models, versions = field('model'), field('version')
                bounds = {r_name: field(r_name) for r_name in ('lower', 'upper', 'specification') if field(r_name)}
                verdict = field('verdict')
                bound_conditions = bind_engineering_conditions(dimensions, paths[vi], models, versions, all_cond_quotes)

                if any(raw.startswith(err) for err in _FORMULA_ERRORS):
                    out.append(make_unresolved('formula_error', label, raw, ri + 1, vi + 1, paths[vi], start, end, cell_meta, extra_conds=bound_conditions))
                    continue
                if _is_missing_marker(raw):
                    out.append(make_unresolved('missing_or_unmeasured_marker', label, raw, ri + 1, vi + 1, paths[vi], start, end, cell_meta, extra_conds=bound_conditions))
                    continue

                # Determine explicit unit & source with strict conflict detection
                unit_col_vals = [row[i] for i, r in enumerate(roles) if r == 'unit' and row[i]]
                explicit_unit = None
                unit_source = None
                unit_conflict = ctx['unit_conflict'] or subtable_unit_conflict
                if len(set(unit_col_vals)) > 1:
                    unit_conflict = True
                elif len(set(unit_col_vals)) == 1:
                    explicit_unit, unit_source = unit_col_vals[0], 'unit_column'
                else:
                    cu, cs = col_unit(vi)
                    if cu:
                        explicit_unit, unit_source = cu, cs
                    else:
                        fn_u, fn_conf = footnote_unit_for(label + ' ' + ' '.join(paths[vi]))
                        if fn_conf:
                            unit_conflict = True
                        elif fn_u:
                            explicit_unit, unit_source = fn_u, 'footnote'

                source_cell = {
                    **table.get('location', {}), 'kind': 'table', 'table': table['name'],
                    'table_id': table.get('table_id'), 'row': ri + 1, 'column': vi + 1,
                    'header_path': paths[vi], 'header_origin': table.get('header_origin'),
                    'quote': text[start:end], 'start': start, 'end': end,
                }
                if cell_meta:
                    source_cell['cell'] = cell_meta

                original = cell_meta.get('source_text', raw) if isinstance(cell_meta, dict) else raw
                parts = components(original, explicit_unit)
                if parts:
                    for part in parts:
                        p_conds = bind_engineering_conditions(
                            dimensions + [{'attribute': 'source_qualifier', 'raw_value': part['qualifier'], 'role': 'dimension'}]
                            + ([{'attribute': 'cell_context', 'raw_value': part['cell_context'], 'role': 'dimension'}] if part.get('cell_context') else []),
                            paths[vi], models, versions, all_cond_quotes,
                        )
                        is_scaled = part.get('numeric_status') == 'scaled_notation_not_normalized'
                        p_status = 'unresolved' if (unit_conflict or is_scaled or not part.get('unit')) else 'resolved'
                        p_reason = 'unit_conflict' if unit_conflict else ('scaled_notation_not_normalized' if is_scaled else ('missing_unit' if not part.get('unit') else None))
                        out.append({
                            'metric': label,
                            'value': part['value'] if p_status == 'resolved' else None,
                            'raw_value': part['raw_value'],
                            'unit': part['unit'] if not unit_conflict else None,
                            'unit_source': 'cell' if (NUMBER.fullmatch(part['raw_value']) and NUMBER.fullmatch(part['raw_value'])['unit']) else unit_source,
                            'operator': part.get('operator'),
                            'conditions': p_conds,
                            'source_cell': source_cell,
                            'source_version': source_version,
                            'status': p_status,
                            'unresolved_reason': p_reason,
                            'bounds': bounds,
                            'reported_verdict': verdict,
                            'extraction_version': STRUCTURED_RAG_VERSION,
                        })
                else:
                    match = NUMBER.fullmatch(raw)
                    if not match:
                        out.append(make_unresolved('non_numeric_value', label, raw, ri + 1, vi + 1, paths[vi], start, end, cell_meta, extra_conds=bound_conditions))
                    else:
                        cell_unit = match['unit']
                        if cell_unit and explicit_unit and cell_unit != explicit_unit:
                            unit_conflict = True
                        final_unit = None if unit_conflict else (cell_unit or explicit_unit)
                        final_unit_src = None if unit_conflict else ('cell' if cell_unit else unit_source)
                        if unit_conflict:
                            status, reason = 'unresolved', 'unit_conflict'
                        elif not final_unit:
                            status, reason = 'unresolved', 'missing_unit'
                        else:
                            status, reason = 'resolved', None
                        out.append({
                            'metric': label,
                            'value': match['value'] if status == 'resolved' else None,
                            'raw_value': raw,
                            'unit': final_unit,
                            'unit_source': final_unit_src,
                            'operator': match['operator'],
                            'conditions': bound_conditions,
                            'source_cell': source_cell,
                            'source_version': source_version,
                            'status': status,
                            'unresolved_reason': reason,
                            'bounds': bounds,
                            'reported_verdict': verdict,
                            'extraction_version': STRUCTURED_RAG_VERSION,
                        })
                if len(out) >= MAX_STRUCTURED_RECORDS:
                    return out
    return out


_TEST_CONDITION_AXES = ('band', 'channel', 'bandwidth', 'temperature', 'protocol', 'test_configuration', 'other')
_PRIMARY_DOMAIN_AXES = ('band', 'protocol')


def _norm_cond_set(values: list[str] | None) -> tuple[str, ...]:
    return tuple(sorted({unicodedata.normalize('NFKC', re.sub(r'\s+', ' ', str(v).strip())).casefold() for v in (values or []) if str(v).strip()}))


def assess_comparability(items: list[dict]) -> dict:
    """Shared 3-tier comparability assessment over structured engineering evidence.

    Tiers:
      - direct_comparable (可直接比較)
      - conditional_comparable (僅能條件式比較)
      - not_comparable_or_insufficient (條件不足或不可直接比較)

    Never assumes values in the same document share identical test conditions.
    """
    from decimal import Decimal, InvalidOperation

    labels_zh = {
        'direct_comparable': '可直接比較',
        'conditional_comparable': '僅能條件式比較',
        'not_comparable_or_insufficient': '條件不足或不可直接比較',
    }
    if len(items) < 2:
        return {
            'comparability': 'not_comparable_or_insufficient',
            'comparability_zh': labels_zh['not_comparable_or_insufficient'],
            'reasons': ['insufficient_items'],
            'shared_conditions': {},
            'differing_conditions': {},
            'missing_conditions': [],
            'same_document_distinct_conditions': False,
            'numeric_delta': None,
        }

    metrics = {unicodedata.normalize('NFKC', str(it.get('metric') or '')).strip().casefold() for it in items}
    units = {it.get('unit') for it in items}
    doc_ids = [
        (it.get('source_version') or {}).get('document_id')
        or (it.get('source_cell') or {}).get('document_id')
        or it.get('document_key')
        for it in items
    ]
    same_doc = len({d for d in doc_ids if d}) == 1 and all(doc_ids)

    reasons: list[str] = []
    if len(metrics) != 1 or '' in metrics:
        reasons.append('metric_mismatch')
    if any(it.get('status') != 'resolved' for it in items):
        reasons.append('unresolved_item')
    if any(not it.get('unit') for it in items):
        reasons.append('missing_unit')
    elif len(units) != 1:
        reasons.append('unit_mismatch')

    # Inspect test-condition axes (subjects like product_dut / firmware_version are compared across)
    axis_sets = {axis: [_norm_cond_set((it.get('conditions') or {}).get(axis)) for it in items] for axis in _TEST_CONDITION_AXES}
    shared_conditions: dict[str, list[str]] = {}
    differing_conditions: dict[str, list[list[str]]] = {}
    missing_axes: list[str] = []

    item_has_any_cond = [any(bool(axis_sets[a][idx]) for a in _TEST_CONDITION_AXES) for idx in range(len(items))]
    if not all(item_has_any_cond):
        reasons.append('conditions_insufficient')

    for axis in _TEST_CONDITION_AXES:
        sets = axis_sets[axis]
        if all(not s for s in sets):
            continue
        if len(set(sets)) == 1:
            shared_conditions[axis] = list(sets[0])
        else:
            differing_conditions[axis] = [list(s) for s in sets]
            if any(not s for s in sets):
                missing_axes.append(axis)

    same_doc_distinct = bool(same_doc and (differing_conditions or not all(item_has_any_cond)))
    if same_doc_distinct:
        reasons.append('same_document_distinct_conditions')

    if reasons and any(r in {'metric_mismatch', 'unresolved_item', 'missing_unit', 'unit_mismatch', 'conditions_insufficient'} for r in reasons):
        tier = 'not_comparable_or_insufficient'
    elif not differing_conditions:
        tier = 'direct_comparable'
        reasons.append('matching_conditions')
    else:
        # Check if primary domain axes (band / protocol) conflict with zero shared test conditions
        primary_conflict = any(axis in differing_conditions and all(bool(s) for s in axis_sets[axis]) for axis in _PRIMARY_DOMAIN_AXES)
        if primary_conflict and not shared_conditions:
            tier = 'not_comparable_or_insufficient'
            reasons.append('incompatible_domain_conditions')
        elif not shared_conditions:
            tier = 'not_comparable_or_insufficient'
            reasons.append('no_shared_conditions')
        else:
            tier = 'conditional_comparable'
            reasons.append('minor_condition_delta')

    numeric_delta = None
    if tier == 'direct_comparable' and len(items) == 2 and all(not it.get('operator') for it in items):
        try:
            v0, v1 = Decimal(str(items[0]['value'])), Decimal(str(items[1]['value']))
            if v0.is_finite() and v1.is_finite():
                numeric_delta = {'difference': str(v1 - v0), 'unit': next(iter(units))}
        except (InvalidOperation, TypeError, ValueError):
            numeric_delta = None

    return {
        'comparability': tier,
        'comparability_zh': labels_zh[tier],
        'reasons': list(dict.fromkeys(reasons)),
        'metric': items[0].get('metric'),
        'unit': next(iter(units)) if len(units) == 1 else None,
        'shared_conditions': shared_conditions,
        'differing_conditions': differing_conditions,
        'missing_conditions': missing_axes,
        'same_document_distinct_conditions': same_doc_distinct,
        'subjects': [
            {
                'product_dut': (it.get('conditions') or {}).get('product_dut', []),
                'firmware_version': (it.get('conditions') or {}).get('firmware_version', []),
                'source_version': it.get('source_version'),
            }
            for it in items
        ],
        'numeric_delta': numeric_delta,
        'causal_conclusions': [],
    }


def compare_structured_evidence(documents: list[dict]) -> list[dict]:
    """Group structured engineering evidence across documents by normalized metric and evaluate comparability."""
    groups: dict[str, list[dict]] = {}
    for doc in documents:
        doc_key = (doc.get('document') or {}).get('key')
        et = (doc.get('analysis') or {}).get('engineering_tables') or {}
        for item in et.get('structured_evidence') or []:
            metric_key = unicodedata.normalize('NFKC', str(item.get('metric') or '')).strip().casefold()
            if not metric_key:
                continue
            groups.setdefault(metric_key, []).append({**item, 'document_key': doc_key})
    out = []
    for metric_key, items in groups.items():
        if len({it['document_key'] for it in items}) < 2:
            continue
        verdict = assess_comparability(items)
        out.append({**verdict, 'claims': items})
    return out[:60]
