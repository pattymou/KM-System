"""Lexical anchors and semantic scores over already-authorized candidate chunks."""
import re

STOP_EN={'the','and','or','vs','of','in','to','is','are','what','which','how','for','with','on','a','an','test','report','please','explain','compare','mode','modes','operation','operations','basic','principle','principles'}
DOMAINS={'wifi','wi-fi','wlan','5g','4g','6g','nr','lte','pon','docsis','802.11'}
STOP_ZH={'什麼','哪些','如何','是否','有沒有','請問','說明','比較','查詢','原理','基本','差異','差別','區別','運作','模式','相關','資料','文件','結果','目前','一般','不要','需要','沒有','對應','明確','區分','虛構','引用','提供','列出','整理','個案','事實'}


def document_name(doc):
    """Both names come from the already-authorized document metadata."""
    return ' '.join(str(doc.get(key) or '') for key in ('title','original_file_name'))


def tokens(text):
    # Keep numeric-leading technical names intact; a suffix such as "g" is
    # neither the requested entity nor a valid anchor for "5G". Bare numbers
    # remain values rather than new mandatory entity anchors.
    latin=[x for x in re.findall(r'[a-z0-9][a-z0-9._/-]*',str(text).casefold())
           if re.search(r'[a-z]',x) and x not in STOP_EN]
    han=re.findall(r'[一-鿿]{2,}',str(text))
    chinese=set()
    for seq in han:
        for stop in STOP_ZH:seq=seq.replace(stop,' ')
        for word in seq.split():
            chinese.update(word[i:i+2] for i in range(max(0,len(word)-1)))
    return list(dict.fromkeys(latin)),chinese


def model_identifiers(query):
    return [v for v in re.findall(r'(?<![a-z0-9])[a-z0-9]+(?:[-_][a-z0-9]+)+',str(query).casefold())
            if any(c.isdigit() for c in v) and re.search(r'[a-z]',v)]


def identifiers_match(query, content, title=''):
    # Model/document identifiers constrain generic words and query rewrites.
    # Comparisons can retrieve one document per requested identifier.
    identifiers=model_identifiers(query)
    text=(str(title)+' '+str(content)).casefold()
    return not identifiers or any(re.search(r'(?<![a-z0-9])'+re.escape(v)+r'(?![a-z0-9])',text)
                                  for v in identifiers)


def relevance(query, content, title='', semantic_score=None):
    # Generated PDF locations identify evidence but are not its subject matter.
    # A request for a "table" or "source" must not match an unrelated passage
    # solely through page-*-table-* or asset://pdf/source-* metadata.
    latin,han=tokens(query)
    text=re.sub(r'asset://pdf/\S+|\bpage-\d+-table-\d+\b|頁面快照引用[:：]?|頁面文字[:：]?',' ',str(title)+' '+str(content),flags=re.I).casefold()
    words=re.findall(r'[a-z]+',text)
    acronyms={''.join(words[i:i+n][j][0] for j in range(n)) for n in (2,3,4,5) for i in range(max(0,len(words)-n+1))}
    matched=lambda t:bool(re.search(r'(?<![a-z0-9])'+re.escape(t)+r'(?![a-z0-9])',text)) or t in acronyms
    anchors=[t for t in latin if t not in DOMAINS and not re.fullmatch(r'(?:wi-?fi|wlan|lte|nr|pon|docsis)[0-9.]*',t)]
    anchors_hit=sum(matched(t) for t in anchors)
    lexical=sum(matched(t) for t in latin)+sum(t in text for t in han)
    semantic=float(semantic_score or 0)
    # A rare explicit entity/acronym cannot be satisfied by a generic domain word.
    accepted=identifiers_match(query,content,title) and (bool(anchors_hit) if anchors else bool(lexical or semantic>=0.68))
    return {'accepted':accepted,'anchor_matches':anchors_hit,'lexical_matches':lexical,'semantic_score':semantic,'reason':'relevant' if accepted else 'below_relevance'}
