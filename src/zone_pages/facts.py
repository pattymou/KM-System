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
    from urllib.parse import quote
    if not (stage3c_multimodal_enabled() or allow_stage3d_trial):
        return []

    def _source_key(sr: dict | None) -> tuple | None:
        if not isinstance(sr, dict):
            return None
        return (sr.get('source_type'), sr.get('document_id'), sr.get('version'))

    def _passage_pages(p: dict) -> set[int]:
        pages: set[int] = set()
        loc = p.get('location') or (p.get('chunk') or {}).get('location') or {}
        if isinstance(loc, dict):
            if isinstance(loc.get('page'), int):
                pages.add(loc['page'])
            for pg in (loc.get('pages') or ()):
                if isinstance(pg, int):
                    pages.add(pg)
        lbl = str(p.get('location_label') or (p.get('chunk') or {}).get('location_label') or '')
        if '頁' in lbl:
            pages.update(int(n) for n in re.findall(r'\d+', lbl))
        return pages

    def _best_page_passage(carrier_idx: int, source: dict, item: dict) -> int:
        target_page = item.get('page')
        if not isinstance(target_page, int):
            return carrier_idx
        carrier_pages = _passage_pages(passages[carrier_idx])
        if len(carrier_pages) <= 1:
            return carrier_idx
        skey = _source_key(source)
        best_idx = carrier_idx
        best_score = -1
        img_id = str(item.get('image_id') or '')
        vdesc = str(item.get('visual_description') or '').strip()
        vprobe = vdesc[:40] if len(vdesc) >= 20 else ''
        for cand_idx, cand in enumerate(passages or ()):
            if cand.get('evidence_kind') != 'document_fact' or cand.get('analysis_eligible') is False:
                continue
            if _source_key(cand.get('source_reference')) != skey:
                continue
            cand_pages = _passage_pages(cand)
            if cand_pages != {target_page}:
                continue
            cand_text = str(cand.get('content') if 'content' in cand else (cand.get('chunk') or {}).get('content', ''))
            score = 1
            if img_id and img_id in cand_text:
                score += 4
            if vprobe and vprobe in cand_text:
                score += 3
            if f'page-{target_page:03d}' in cand_text or f'頁面 {target_page}' in cand_text:
                score += 2
            if score > best_score:
                best_score = score
                best_idx = cand_idx
        return best_idx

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
            target_idx = _best_page_passage(index, source, item)
            target_p = passages[target_idx]
            page_num = item.get('page')
            viewer_url = None
            if source.get('source_type') and source.get('document_id') and source.get('version') is not None:
                base_viewer = '/api/knowledge/sources/' + '/'.join(
                    quote(str(x), safe='') for x in (source['source_type'], source['document_id'], source['version'])
                )
                viewer_url = f'{base_viewer}?page={int(page_num)}' if isinstance(page_num, int) and page_num > 0 else base_viewer
            out.append({
                **item,
                'passage_index': target_idx,
                'carrier_passage_index': index,
                'source': source,
                'location_label': (f'第 {page_num} 頁' if isinstance(page_num, int) and page_num > 0 else (target_p.get('location_label') or (target_p.get('chunk') or {}).get('location_label'))),
                'original_viewer_anchor': {
                    'revision_id': target_p.get('revision_id') or p.get('revision_id'),
                    'page': page_num,
                    'asset_locator': item.get('asset_locator'),
                    'bounding_box': item.get('bounding_box'),
                    'viewer_url': viewer_url,
                },
                'validity': 'current_authorized_source_required',
                'method': 'validated_stage3c_multimodal_evidence',
            })
    return out
