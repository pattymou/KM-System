"""Browse-only projection of existing metadata; never an authorization source."""
from collections import Counter

DIMENSIONS = (
    ('domain', '技術領域'), ('topic', '技術主題'), ('model', '設備與型號'),
    ('test_item', '測試項目'), ('document_type', '文件類型'),
    ('knowledge_source', '知識來源'), ('technology', '相關技術'),
)
SOURCE_LABELS = {'csit_report':'CSIT 測試報告','csit_document':'CSIT 技術文件','external':'外部技術資訊'}


def values(*items):
    out=[]
    for item in items:
        if isinstance(item,(list,tuple)):
            incoming=values(*item)
        elif isinstance(item,str):incoming=[item.strip()[:200]] if item.strip() else []
        else:incoming=[]
        for value in incoming:
            if value.casefold() not in {v.casefold() for v in out}:out.append(value)
    return out[:80]


def project(payload, *, domain, source_group, document_type='其他'):
    classification=payload.get('classification') or {}
    technical=payload.get('technical') or {}
    specific=payload.get('sourceSpecific') or {}
    if not isinstance(classification,dict):classification={}
    if not isinstance(technical,dict):technical={}
    if not isinstance(specific,dict):specific={}
    def name(level):
        item=classification.get(level)
        return item.get('name') if isinstance(item,dict) else item
    tests=specific.get('testItems') or []
    tests=[r.get('item_label') or r.get('test_case_name') for r in tests if isinstance(r,dict)] if isinstance(tests,list) else []
    from ..csit_integration_v1.zones import zone_by_classification,ZONE_BY_ID
    mapped=zone_by_classification(name('l1'),name('l2'),name('l3'))
    return {
        'domain':values(ZONE_BY_ID.get(mapped,domain)),
        'topic':values(name('l2'),name('l3'),payload.get('topics'),payload.get('keywords'),payload.get('tags')),
        'model':values(payload.get('model_numbers') if 'model_numbers' in payload else payload.get('modelNumbers',technical.get('modelNumbers')),payload.get('dut_model'),
                       payload.get('equipment_model'),payload.get('equipment_name')),
        'test_item':values(payload.get('test_case_name') or payload.get('test_case_id'),payload.get('test_items'),technical.get('testItems'),tests),
        'document_type':values(document_type),
        'knowledge_source':values(SOURCE_LABELS[source_group]),
        'technology':values(payload.get('technologies'),payload.get('standards'),technical.get('technologies'),technical.get('standards')),
    }


def matches(document, filters):
    data=document.get('classification_values') or {}
    return all(not value or any(str(v).casefold()==str(value).casefold() for v in data.get(key,[])) for key,value in (filters or {}).items())


def facets(documents):
    out=[]
    for key,label in DIMENSIONS:
        counts=Counter();names={}
        for doc in documents:
            seen=set()
            for value in (doc.get('classification_values') or {}).get(key,[]):
                norm=value.casefold()
                if norm in seen:continue
                seen.add(norm);counts[norm]+=1;names.setdefault(norm,value)
        ordered=sorted(counts,key=lambda k:(-counts[k],k))
        out.append({'key':key,'label':label,'values':[[names[k],counts[k]] for k in ordered],
                    'missing':sum(not (d.get('classification_values') or {}).get(key) for d in documents)})
    return out
