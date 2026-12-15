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
