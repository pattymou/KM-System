"""Conservative extraction from explicit resource/property records, never fuzzy values."""
import re
from decimal import Decimal

# Only simple, single-resource distance requests qualify. Analysis, comparison,
# multiple entities and underspecified metrics stay with the existing model.
QUESTION=re.compile(r'^\s*(?P<entity>[A-Za-z][A-Za-z0-9_.-]{1,39})(?P<scope>(?:模擬環境|環境|的|直視路徑|路徑|\s)*)(?:距離|長度)(?:是|為)?(?:多少|幾(?:公尺|米))\s*[？?。.]?\s*$',re.I)
RESOURCE=re.compile(r'^\s*(?:Resource|設備|資源)\s*[:：]\s*([^\n]+?)\s*$',re.I|re.M)
PROPERTY=re.compile(r'^\s*(?:Connection|Distance|Path length|連線|距離|路徑長度)\s*[:：]\s*(.+?)\s*$',re.I|re.M)
VALUE=re.compile(r'(?P<label>clear path|line-of-sight distance|直視路徑距離|直視距離|path length|距離|distance)\s*[:：=]?\s*(?P<number>\d+(?:\.\d+)?)\s*(?P<unit>mm|cm|m|公尺|米)(?![A-Za-z0-9])',re.I)
UNSAFE=re.compile(r'\b(?:if|not|no|example|approximately|approx|about|min|max|minimum|maximum|recommended|at least|at most)\b|(?:[<>]\s*\d|[~≈±])|假設|例如|約|至少|最多|建議|不|無|未',re.I)


def extract_fact(question, passages):
    query=QUESTION.fullmatch(question)
    if not query:return None
    entity=query['entity'].casefold();direct='直視' in query['scope'];candidates=[]
    for index,p in enumerate(passages):
        if p.get('evidence_kind')!='document_fact' or not p.get('source_reference'):continue
        content=p.get('content','');resources=RESOURCE.findall(content)
        if len(resources)!=1 or resources[0].strip().casefold()!=entity:continue
        for line in PROPERTY.finditer(content):
            text=line[0];matches=list(VALUE.finditer(text))
            relevant=[m for m in matches if not direct or m['label'].casefold() in {'clear path','line-of-sight distance','直視路徑距離','直視距離'}]
            if not relevant:
                marker=r'clear path|line-of-sight distance|直視路徑距離|直視距離' if direct else r'clear path|distance|path length|距離'
                if re.search(marker,text,re.I):return None
                continue
            quantities=re.findall(r'\d+(?:\.\d+)?\s*(?:mm|cm|m|公尺|米)(?![A-Za-z0-9])',text,re.I)
            if UNSAFE.search(text) or len(matches)!=1 or len(quantities)!=1:return None
            match=relevant[0];tail=text[match.end():].strip()
            if tail and tail[0] not in ';；,.。':return None
            candidates.append(dict(index=index,quote=match[0],value=match['number'],unit=match['unit']))
    if not candidates:return None
    identities={(Decimal(c['value']),c['unit'].casefold()) for c in candidates}
    if len(identities)!=1:return None
    return {'method':'exact_resource_property','entity':query['entity'],'candidates':candidates,
            'answer':'原文記載「'+candidates[0]['quote']+'」。[S'+str(candidates[0]['index']+1)+']'}
