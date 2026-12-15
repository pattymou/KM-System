"""Common source authorization before SQL aggregation or graph traversal."""
import os
import re
from .knowledge_access import AccessDenied, current_access, _context
from .csit_access import ResourceRef


def enforced():
    return bool(os.getenv("KM_INSTANCE_ID")) or os.getenv("KM_ENV") == "dev_isolated" or _context.get() is not None


def require_reference(ref):
    context = current_access()
    revision = f"{ref.document_id}:v{ref.version}"
    key = f"CSIT:{ref.source_type}:{revision}"
    context.register(key, revision, ref)
    return context.require(key, revision)


def numeric_scope(conn, statement, params):
    if not enforced(): return statement, params
    context = current_access()
    protected = {"test_run", "test_measurement", "test_item_result", "criteria_reference", "test_condition", "report_package", "metric_dictionary"}
    tables = set(re.findall(r"\bkm_test\.([a-z_]+)\b", statement))
    if not tables <= protected or not statement.lstrip().upper().startswith("SELECT"):
        raise AccessDenied("KM_NUMERIC_QUERY_NOT_SCOPED")
    # Read only lineage identifiers to select the authority policies. No values,
    # measurements or summaries are read until the allowed run IDs are known.
    cursor = conn.execute("SELECT test_run_id,csit_id,source_record_id,document_version FROM km_test.test_run LIMIT 2001")
    rows = cursor.fetchall()
    if len(rows) > 2000: raise AccessDenied("KM_NUMERIC_SCOPE_LIMIT")
    allowed = []
    for run, csit_id, source_record, version in rows:
        try:
            compilation=None
            did = str(csit_id)
            if source_record:
                record=str(source_record)
                if record.startswith('compile:'):
                    _,compilation,record=record.split(':',2)
                did, separator, suffix = record.rpartition(":v")
                if not separator: raise ValueError()
                version = int(suffix)
            grant=require_reference(ResourceRef(did, int(version), "TestReport"))
            if grant.compilation!=compilation:continue
            allowed.append(str(run))
        except (ValueError, TypeError): continue
        except AccessDenied as exc:
            if str(exc) in {"KM_SOURCE_AUTHORITY_UNAVAILABLE", "KM_SOURCE_POLICY_FENCE_UNAVAILABLE", "KM_SUBJECT_REVOKED"}: raise
    names = {table: "_km_scoped_"+table for table in tables}
    ctes = []
    for table in sorted(tables):
        if table == "metric_dictionary":
            ctes.append(f"{names[table]} AS (SELECT d.* FROM km_test.metric_dictionary d WHERE EXISTS (SELECT 1 FROM km_test.test_measurement m WHERE m.test_run_id::text=ANY(%(_km_allowed_runs)s::text[]) AND m.metric_name=d.metric_name))")
        else:
            projection='t.*'
            if table=='test_run':
                projection="(jsonb_populate_record(NULL::km_test.test_run,to_jsonb(t)||jsonb_build_object('document_id',regexp_replace(t.document_id,'^compile:[0-9a-f]{64}:',''),'report_id',regexp_replace(t.report_id,'^compile:[0-9a-f]{64}:',''),'source_record_id',regexp_replace(t.source_record_id,'^compile:[0-9a-f]{64}:',''),'publish_status',CASE WHEN t.source_record_id ~ '^compile:[0-9a-f]{64}:' THEN 'published' ELSE t.publish_status END))).*"
            ctes.append(f"{names[table]} AS (SELECT {projection} FROM km_test.{table} t WHERE test_run_id::text=ANY(%(_km_allowed_runs)s::text[]))")
    scoped = re.sub(r"\bkm_test\.([a-z_]+)\b", lambda m: names[m[1]], statement)
    # Source ACL replaces the obsolete importer-assigned pseudo roles; local
    # instance grants are still checked at the request boundary.
    scoped = re.sub(r"(?:\br\.)?access_roles\s*&&\s*%\(roles\)s", "TRUE", scoped)
    if not ctes: raise AccessDenied("KM_NUMERIC_QUERY_NOT_SCOPED")
    return "WITH "+", ".join(ctes)+" "+scoped, {**params, "_km_allowed_runs": allowed}


def graph_results(graph, keyword, limit=20, *, include_sources=False, source_references=None):
    import json
    context = current_access()
    metadata = graph.query("MATCH (n:CsitKnowledgeEntity|CsitCompilationEntity) RETURN DISTINCT n.sourceVersion AS source,n.lineage AS lineage LIMIT 2001")
    if len(metadata) > 2000: raise AccessDenied("KM_GRAPH_SCOPE_LIMIT")
    allowed = {}
    for item in metadata:
        try:
            lineage = json.loads(item["lineage"])
            if lineage.get("sourceSystem") != "CSIT": continue
            if not isinstance(item.get('source'), str) or not item['source']: continue
            ref = ResourceRef(str(lineage["documentId"]), int(lineage["version"]),
                              lineage.get("sourceType") or "TestReport", lineage.get("sourceEntityId"))
            if source_references is not None and ref not in source_references:
                continue
            grant=require_reference(ref)
            if grant.compilation!=lineage.get('compilationRevision'):continue
            if item["source"] in allowed and allowed[item["source"]] != ref:
                raise AccessDenied("KM_SOURCE_REFERENCE_CONFLICT")
            allowed[item["source"]] = ref
        except (ValueError,TypeError,KeyError):continue
        except AccessDenied as exc:
            if str(exc) in {"KM_SOURCE_AUTHORITY_UNAVAILABLE","KM_SUBJECT_REVOKED","KM_SOURCE_POLICY_FENCE_UNAVAILABLE","KM_SOURCE_REFERENCE_CONFLICT"}:raise
    if not allowed:return []
    # Legacy Entity/Community records have no source-complete attribute lineage;
    # never use them as a fallback, including global GraphRAG summaries.
    rows=graph.query("""MATCH (a:CsitKnowledgeEntity|CsitCompilationEntity)-[:CSIT_RELATION_SOURCE]->(r:CsitKnowledgeRelation|CsitCompilationRelation)-[:CSIT_RELATION_TARGET]->(b:CsitKnowledgeEntity|CsitCompilationEntity)
        WHERE a.sourceVersion IN $sources AND b.sourceVersion IN $sources AND r.sourceVersion IN $sources
          AND a.sourceVersion=r.sourceVersion AND b.sourceVersion=r.sourceVersion
          AND (toLower(a.name) CONTAINS toLower($keyword) OR toLower(b.name) CONTAINS toLower($keyword))
        RETURN a.sourceVersion AS source_version,a.name AS entity,a.kind AS type,
            collect({neighbor:b.name,relation:r.kind}) AS connections LIMIT $limit""",
        params={"sources":list(allowed),"keyword":str(keyword)[:200],"limit":max(1,min(int(limit),100))})
    if include_sources:
        from dataclasses import asdict
        for row in rows:
            ref = allowed.get(row.get('source_version'))
            if ref is None:
                raise AccessDenied('KM_SOURCE_REFERENCE_REQUIRED')
            require_reference(ref)
            row['_source_reference'] = asdict(ref)
    context.revalidate()
    return rows


def graph_passages(graph, question, documents, limit=4):
    """Source-complete graph evidence, limited to documents retrieved in this zone."""
    import json
    context = current_access()
    docs = {}
    for doc in documents:
        context.require(doc['_source_key'], doc['revision_id'])
        ref = context.references.get((doc['_source_key'], doc['revision_id']))
        if ref is None:
            raise AccessDenied('KM_SOURCE_REFERENCE_REQUIRED')
        docs.setdefault(ref, doc)
    if not docs:
        return []
    words = re.findall(r'[A-Za-z][A-Za-z0-9_-]{2,}', question)
    keyword = next((w for w in words if w.lower() not in {'graphrag','graph','the','and','for','with','report'}), '')
    rows = legacy_graph_results(graph, keyword, list(docs.values()), limit)
    rows += graph_results(graph, keyword, limit, include_sources=True, source_references=docs)
    rows = rows[:limit]
    passages = []
    for row in rows:
        ref = ResourceRef(**row['_source_reference'])
        doc = docs[ref]
        passages.append({'source':doc['title'], 'revision_id':doc['revision_id'],
            'location_label':'衍生圖譜摘要（須原文查證）' if row.get('type')=='Community' else '知識圖譜關係（原文來源）', 'publisher':doc['publisher'],
            'evidence_kind':'ai_summary' if row.get('type')=='Community' else 'graph_association',
            'analysis_eligible':doc['analysis_eligible'], '_source_key':doc['_source_key'],
            'content':json.dumps({'entity':row['entity'], 'type':row.get('type'),
                                  'connections':row['connections'], **({'summary':row['summary']} if 'summary' in row else {})}, ensure_ascii=False)})
    if re.search(r'多跳|跨文件|原因|解決|multi.hop',question,re.I):
        passages=(source_hops(graph,question,documents,limit)+passages)[:limit]
    context.revalidate()
    return passages


def legacy_graph_results(graph, keyword, documents, limit=20):
    """Adapt the existing report ontology and provenance-complete communities.

    Shared Entity descriptions and filename-only sources are never evidence.
    Endpoint names are retained only when present in that authorized document.
    """
    import json
    from dataclasses import asdict
    context = current_access()
    docs = {}
    for doc in documents:
        ref = context.references.get((doc['_source_key'], doc['revision_id']))
        if ref is None: raise AccessDenied('KM_SOURCE_REFERENCE_REQUIRED')
        context.require(doc['_source_key'], doc['revision_id'])
        if context.compilations.get((doc['_source_key'],doc['revision_id'])):continue
        docs[(ref.document_id, ref.version, ref.source_type)] = (ref, doc)
    if not docs: return []
    metadata = graph.query("""MATCH (d:Document) WHERE d.source_system='CSIT'
        RETURN d.document_id AS document_id,d.document_version AS document_version,
               d.source_record_id AS source_record_id,d.csit_id AS csit_id LIMIT 2001""")
    if len(metadata)>2000: raise AccessDenied('KM_GRAPH_SCOPE_LIMIT')
    approved=[]
    for row in metadata:
        record=row.get('source_record_id')
        if not isinstance(record,str) or ':v' not in record: continue
        did,_,version=record.rpartition(':v')
        try: key=(did,int(version),'TestReport')
        except ValueError: continue
        pair=docs.get(key)
        if pair is None: continue
        ref,doc=pair;require_reference(ref)
        approved.append({'id':row['document_id'],'version':row['document_version'],'reference':asdict(ref)})
    result=[]
    if approved:
        rows=graph.query("""UNWIND $documents AS doc
            MATCH (a)-[r]->(b)
            WHERE r.source_type='document' AND r.source_document_id=doc.id
              AND r.source_document_version=doc.version
              AND (coalesce(a.name,'') CONTAINS $keyword OR coalesce(b.name,'') CONTAINS $keyword OR $keyword='')
            RETURN doc.reference AS reference,coalesce(a.name,a.test_run_id,a.report_id) AS entity,
                   coalesce(b.name,b.test_run_id,b.report_id) AS neighbor,type(r) AS relation
            LIMIT $limit""",params={'documents':approved,'keyword':str(keyword)[:200],'limit':max(1,min(limit,100))})
        for row in rows:
            try:
                ref=ResourceRef(**row['reference']);doc=docs[(ref.document_id,ref.version,ref.source_type)][1]
            except (KeyError,TypeError): raise AccessDenied('KM_SOURCE_REFERENCE_REQUIRED') from None
            text=str(doc.get('_evidence_text') or '').casefold()
            names=[row.get('entity'),row.get('neighbor')]
            if not all(isinstance(n,str) and n and n.casefold() in text for n in names): continue
            require_reference(ref)
            result.append({'entity':names[0],'type':'Entity','connections':[{'neighbor':names[1],'relation':row['relation']}],
                           '_source_reference':asdict(ref)})
    # Existing communities without complete, versioned dependencies remain
    # excluded individually; they never replace the authorized report results.
    communities=graph.query("""MATCH (c:Community) WHERE c.source_references IS NOT NULL
        RETURN elementId(c) AS id,c.source_references AS references LIMIT 201""")
    if len(communities)>200: raise AccessDenied('KM_GRAPH_SCOPE_LIMIT')
    for meta in communities:
        try:
            refs=json.loads(meta['references'])
            if not isinstance(refs,list) or not 1<=len(refs)<=32: continue
            refs=[ResourceRef(**r) for r in refs]
        except (KeyError,TypeError,ValueError,AccessDenied): continue
        if any((r.document_id,r.version,r.source_type) not in docs for r in refs): continue
        try:
            for ref in refs: require_reference(ref)
        except AccessDenied: continue
        rows=graph.query("""MATCH (c:Community) WHERE elementId(c)=$id AND c.source_references=$references
            RETURN c.summary AS summary LIMIT 1""",params={'id':meta['id'],'references':meta['references']})
        for row in rows:
            if not isinstance(row.get('summary'),str):continue
            for ref in refs:
                result.append({'entity':'Community','type':'Community','connections':[],
                               'summary':row['summary'][:4000], '_source_reference':asdict(ref)})
    context.revalidate()
    return result[:limit]


def source_hops(graph,question,documents,limit=4):
    """Up to three logical source-local hops; join sources by citations, not authority."""
    import json
    from dataclasses import asdict
    import uuid
    context=current_access();allowed={}
    for doc in documents:
        context.require(doc['_source_key'],doc['revision_id'])
        ref=context.references[(doc['_source_key'],doc['revision_id'])]
        # Existing sourceVersion UUID contract; no ingestion/parser import in Web.
        selected=context.compilations.get((doc['_source_key'],doc['revision_id']))
        parts=('CSIT',ref.document_id,ref.version)+((selected,) if selected else ())
        key=str(uuid.uuid5(uuid.NAMESPACE_URL,json.dumps(parts,ensure_ascii=False,separators=(',',':'))))
        if key in allowed and allowed[key][0]!=ref:raise AccessDenied('KM_SOURCE_REFERENCE_CONFLICT')
        allowed[key]=(ref,doc)
    if not allowed:return []
    # A sourceVersion UUID omits source type. Validate complete provenance and
    # require every path node (including relation nodes) to carry that same lineage.
    metadata=graph.query("""MATCH (n:CsitKnowledgeEntity|CsitCompilationEntity) WHERE n.sourceVersion IN $sources
        RETURN DISTINCT n.sourceVersion AS source_version,n.lineage AS lineage LIMIT 2001""",params={'sources':list(allowed)})
    if len(metadata)>2000:raise AccessDenied('KM_GRAPH_SCOPE_LIMIT')
    lineages={};invalid=set()
    for item in metadata:
        key=item.get('source_version')
        if key not in allowed:raise AccessDenied('KM_SOURCE_REFERENCE_REQUIRED')
        try:
            value=json.loads(item['lineage'])
            if value.get('sourceSystem')!='CSIT':raise ValueError()
            ref=ResourceRef(str(value['documentId']),int(value['version']),value.get('sourceType') or 'TestReport',value.get('sourceEntityId'))
            if ref!=allowed[key][0] or (key in lineages and lineages[key]!=item['lineage']):raise ValueError()
            lineages[key]=item['lineage']
        except (ValueError,TypeError,KeyError,AccessDenied):invalid.add(key)
    lineages={k:v for k,v in lineages.items() if k not in invalid}
    if not lineages:return []
    words=re.findall(r'[A-Za-z][A-Za-z0-9_.-]{2,}',question)
    keyword=next((w for w in words if w.lower() not in {'graphrag','graph','multi','hop','and','the'}),'')
    if not keyword:return [] # no unanchored all-graph expansion
    rows=graph.query("""MATCH p=(a:CsitKnowledgeEntity|CsitCompilationEntity)-[:CSIT_RELATION_SOURCE|CSIT_RELATION_TARGET*4..6]-(b:CsitKnowledgeEntity|CsitCompilationEntity)
        WHERE a.sourceVersion IN $sources AND a<>b AND toLower(a.name) CONTAINS toLower($keyword)
          AND all(n IN nodes(p) WHERE n.sourceVersion=a.sourceVersion AND n.lineage=$lineages[a.sourceVersion])
          AND all(n IN nodes(p) WHERE single(m IN nodes(p) WHERE m=n))
        RETURN a.sourceVersion AS source_version,
          [n IN nodes(p) WHERE (n:CsitKnowledgeEntity OR n:CsitCompilationEntity) | {name:n.name,kind:n.kind}] AS entities,
          [n IN nodes(p) WHERE (n:CsitKnowledgeRelation OR n:CsitCompilationRelation) | {kind:n.kind,evidence:n.evidence}] AS relations
        LIMIT $limit""",params={'sources':list(lineages),'lineages':lineages,'keyword':keyword[:200],'limit':min(max(1,limit),4)})
    passages=[]
    for row in rows:
        if row.get('source_version') not in allowed:raise AccessDenied('KM_SOURCE_REFERENCE_REQUIRED')
        ref,doc=allowed[row['source_version']];entities=row.get('entities') or [];relations=row.get('relations') or []
        if not 2<=len(relations)<=3 or len(entities)!=len(relations)+1:continue
        proofs=[]
        for rel in relations:
            try:proof=json.loads(rel.get('evidence') or 'null')
            except (ValueError,TypeError):break
            if not isinstance(proof,dict) or not isinstance(proof.get('quote'),str) or not 1<=len(proof['quote'])<=1600:break
            proofs.append(proof)
        if len(proofs)!=len(relations):continue
        context.require(doc['_source_key'],doc['revision_id'])
        passages.append({'source':doc['title'],'revision_id':doc['revision_id'],'location_label':'來源圖譜 '+str(len(relations))+' 跳（關聯，非因果判定）','publisher':doc['publisher'],
                         'analysis_eligible':doc['analysis_eligible'],'_source_key':doc['_source_key'],'source_reference':asdict(ref),
                         'content':json.dumps({'entities':entities,'relations':[r['kind'] for r in relations],'source_quotes':proofs},ensure_ascii=False)})
    context.revalidate();return passages
