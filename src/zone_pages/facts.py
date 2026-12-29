"""Generic entity/property evidence over existing DI/compiled chunks; no metric rules."""
import re
import unicodedata

COMPLEX=re.compile(r'比較|差異|原因|分析|流程|注意事項|所有|各種|假設|可能|compare|why|analysis',re.I)
UNSAFE=re.compile(r'\b(?:if|not|no|unknown|example|approximately|about|minimum|maximum|recommended)\b|[<>~≈±]|假設|例如|約|至少|最多|建議|未知|無法',re.I)

def norm(value):
    return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',str(value)).strip(' *`\t')).casefold()

def contains(text, value):
    value=norm(value)
    if not value:return False
    return bool(re.search(r'(?<![a-z0-9])'+re.escape(value)+r'(?![a-z0-9])',norm(text))) if value.isascii() else value in norm(text)

def property_records(passage):
    """Projection, not authority: callers must authorize the original source first."""
    from ..document_intelligence import understand
    content=passage.get('content','')
    rows=passage.get('_compiled_properties')
    mode='validated_compiled_properties' if rows is not None else 'bounded_original_fields'
    if rows is None:rows=understand(content)['properties']
    return [{**r,'source':passage.get('source_reference'),'quote':r['evidence']['quote'],
             'location':{'label':passage.get('location_label'),**r['evidence']},
             'validity':'current_authorized_source_required','method':mode} for r in rows if r.get('entity')]


def extract_fact(question, passages):
    if COMPLEX.search(question):return None
    matches=[];entities=set();attributes=set()
    for index,p in enumerate(passages):
        if p.get('evidence_kind')!='document_fact' or not p.get('source_reference') or p.get('analysis_eligible') is False:continue
        for row in property_records(p):
            if not contains(question,row['entity']) or not any(contains(question,label) for label in row.get('aliases',[row['attribute']])):continue
            if UNSAFE.search(row['raw_value']) or re.search(r'\d.*[;；].*\d',row['raw_value']):return None
            if len(re.findall(r'[-+]?\d+(?:\.\d+)?',row['raw_value']))>1 and row['unit']:return None
            if row['conditions'] and not all(contains(question,c) for c in row['conditions']):return None
            entities.add(norm(row['entity']));attributes.add(norm(row['attribute']))
            matches.append({'index':index,**row})
    if not matches or len(entities)!=1 or len(attributes)!=1:return None
    literal=lambda v:re.sub(r'\s+',' ',str(v).strip())
    signatures={(r['evidence'].get('section'),literal(r['raw_value']),tuple(map(literal,r['conditions'])),tuple(map(literal,r['models'])),tuple(map(literal,r['versions']))) for r in matches}
    if len(signatures)!=1:return None
    first=matches[0]
    display=first['raw_value']
    if first.get('extraction_version') and first.get('unit'):
        from ..document_tables import NUMBER
        number=NUMBER.fullmatch(display)
        if number and not number['unit']:display+=' '+first['unit']
    return dict(method=first['method'],entity=first['entity'],attribute=first['attribute'],candidates=matches,
                answer=first['attribute']+'：'+display+'。[S'+str(first['index']+1)+']')


def structured_evidence_records(passages, *, include_unresolved: bool = False, allow_stage3d_trial: bool = False) -> list[dict]:
    """Read-only Stage 3B structured evidence projection over already-ACL-authorized passages.

    Strictly gated by KM_STAGE3B_STRUCTURED_RAG (default OFF) unless explicitly authorized by
    server-side Stage 3D trial. Never bypasses source ACL, version binding, or chunk digest checks.
    """
    from ..document_tables import stage3b_structured_rag_enabled
    from ..document_intelligence import compiled_structured_evidence
    if not (stage3b_structured_rag_enabled() or allow_stage3d_trial):
        return []
    out = []
    for index, p in enumerate(passages or ()):
        if p.get('evidence_kind') != 'document_fact' or not p.get('source_reference') or p.get('analysis_eligible') is False:
            continue
        di = p.get('document_intelligence') or p.get('_document_intelligence') or (p.get('chunk') or {}).get('document_intelligence')
        content = p.get('content') if 'content' in p else (p.get('chunk') or {}).get('content', '')
        source = p.get('source_reference')
        if not isinstance(di, dict) or not isinstance(source, dict):
            continue
        validated = compiled_structured_evidence(di, content, source, include_unresolved=include_unresolved, allow_stage3d_trial=allow_stage3d_trial)
        if validated is None:
            continue
        for item in validated:
            out.append({
                **item,
                'passage_index': index,
                'source': source,
                'location_label': p.get('location_label') or (p.get('chunk') or {}).get('location_label'),
                'validity': 'current_authorized_source_required',
                'method': 'validated_stage3b_structured_evidence',
            })
    return out


def compare_passage_evidence(passages, *, allow_stage3d_trial: bool = False) -> list[dict]:
    """Deterministic cross-document comparability over ACL-authorized structured evidence passages."""
    from ..document_tables import stage3b_structured_rag_enabled, assess_comparability
    if not (stage3b_structured_rag_enabled() or allow_stage3d_trial):
        return []
    records = structured_evidence_records(passages, include_unresolved=True, allow_stage3d_trial=allow_stage3d_trial)
    if not records:
        return []
    groups: dict[str, list[dict]] = {}
    for rec in records:
        mkey = norm(rec.get('metric', ''))
        if not mkey:
            continue
        sv = rec.get('source_version') or rec.get('source') or {}
        doc_key = f"{sv.get('source_type')}:{sv.get('document_id')}:v{sv.get('version')}"
        groups.setdefault(mkey, []).append({**rec, 'document_key': doc_key})
    out = []
    for mkey, items in groups.items():
        if len(items) < 2:
            continue
        verdict = assess_comparability(items)
        out.append({**verdict, 'claims': items})
    return out[:60]


def multimodal_evidence_records(passages, *, include_unresolved: bool = False, allow_stage3d_trial: bool = False) -> list[dict]:
    """Read-only Stage 3C multimodal evidence projection over already-ACL-authorized passages.

    Strictly gated by KM_STAGE3C_MULTIMODAL_RAG (default OFF) unless explicitly authorized by
    server-side Stage 3D trial. Never invokes Vision AI at query time, never bypasses ACL/source_version/digest
    validation, and strictly preserves non-official status with original viewer anchors.
    """
    from ..multimodal_evidence import stage3c_multimodal_enabled
    from ..document_intelligence import compiled_multimodal_evidence
    if not (stage3c_multimodal_enabled() or allow_stage3d_trial):
        return []
    out = []
    seen = set()
    for index, p in enumerate(passages or ()):
        if p.get('evidence_kind') != 'document_fact' or not p.get('source_reference') or p.get('analysis_eligible') is False:
            continue
        di = p.get('document_intelligence') or p.get('_document_intelligence') or (p.get('chunk') or {}).get('document_intelligence')
        content = p.get('content') if 'content' in p else (p.get('chunk') or {}).get('content', '')
        source = p.get('source_reference')
        if not isinstance(di, dict) or not isinstance(source, dict):
            continue
        validated = compiled_multimodal_evidence(di, content, source, include_unresolved=include_unresolved, allow_stage3d_trial=allow_stage3d_trial)
        if validated is None:
            continue
        for item in validated:
            dedupe_key = (item.get('image_id'), item.get('page'), source.get('document_id'), source.get('version'))
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            out.append({
                **item,
                'passage_index': index,
                'source': source,
                'location_label': p.get('location_label') or (p.get('chunk') or {}).get('location_label'),
                'original_viewer_anchor': {
                    'revision_id': p.get('revision_id'),
                    'page': item.get('page'),
                    'asset_locator': item.get('asset_locator'),
                    'bounding_box': item.get('bounding_box'),
                },
                'validity': 'current_authorized_source_required',
                'method': 'validated_stage3c_multimodal_evidence',
            })
    return out
