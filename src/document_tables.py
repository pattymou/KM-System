"""Bounded, source-backed table annotations for the existing document intelligence.

Structural roles describe columns, not a list of engineering metrics. Unlabelled
or irregular layouts remain readable evidence with an explicit unresolved issue.
"""
from __future__ import annotations

import re
import unicodedata

EXTRACTION_VERSION = 'km-tables-2'
MAX_CELLS = 12000
MAX_RECORDS = 120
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
        for ci,label in enumerate(row):
            unit=re.search(r'[（(]('+UNIT+r')[)）]',str(label))
            if not unit:continue
            values=[str(r[ci]).strip() for r in matrix[i+1:] if len(r)==len(row) and str(r[ci]).strip()]
            if sum(bool(NUMBER.fullmatch(v) or components(v,unit[1])) for v in values)>=2:return i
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
            unit=re.search(r'[（(]('+UNIT+r')[)）]',label)
            if role(label)!='value' and not unit:continue
            if sum(bool(NUMBER.fullmatch(r[ci]) or components(r[ci],unit[1] if unit else None)) for r in matrix[hi+1:] if len(r)==len(header))>=2:numeric=True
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
    if hi is None or not re.search(r'\bcontinued\b|續表|接續',page_text[:1800],re.I):return
    if not current['location'].get('caption_key') or current['location']['caption_key']!=previous['location'].get('caption_key'):return
    a,b=current['location']['bbox'],previous['location']['bbox']
    if a[1]>page_height*.35 or b[3]<previous['location'].get('page_height',page_height)*.65:return
    if len(current['headers'])!=len(previous_rows[hi]) or abs(a[0]-b[0])>2 or abs(a[2]-b[2])>2:return
    def boundaries(t):
        return sorted({x for row in t.get('cell_sources',[]) for c in row if c.get('bbox') for x in (c['bbox'][0],c['bbox'][2])})
    x,y=boundaries(current),boundaries(previous)
    if not x or len(x)!=len(y) or any(abs(i-j)>2 for i,j in zip(x,y)):return
    headers=previous_rows[hi]
    value_cols=[i for i,h in enumerate(headers) if role(h)=='value' or re.search(r'[（(]'+UNIT+r'[)）]',h)]
    def numeric(i,value):
        found=re.search(r'[（(]('+UNIT+r')[)）]',headers[i])
        return not value or NUMBER.fullmatch(value) or components(value,found[1] if found else None)
    if not value_cols or not all(len(r)==len(headers) and all(numeric(i,r[i]) for i in value_cols) for r in current_rows):return
    current['headers']=list(headers);current['rows']=current_rows
    current['header_origin']=previous.get('header_origin') or {'page':previous['location']['page'],'table':previous['name'],'row':hi+1}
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
