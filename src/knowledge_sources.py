"""Common source authorization before SQL aggregation or graph traversal."""
import os
import re
from .knowledge_access import AccessDenied, current_access, _context
from .csit_access import ResourceRef


def enforced():
    return os.getenv("KM_ENV") == "dev_isolated" or _context.get() is not None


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
            did = str(csit_id)
            if source_record:
                did, separator, suffix = str(source_record).rpartition(":v")
                if not separator: raise ValueError()
                version = int(suffix)
            require_reference(ResourceRef(did, int(version), "TestReport"))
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
            ctes.append(f"{names[table]} AS (SELECT * FROM km_test.{table} WHERE test_run_id::text=ANY(%(_km_allowed_runs)s::text[]))")
    scoped = re.sub(r"\bkm_test\.([a-z_]+)\b", lambda m: names[m[1]], statement)
    # Source ACL replaces the obsolete importer-assigned pseudo roles; local
    # instance grants are still checked at the request boundary.
    scoped = re.sub(r"(?:\br\.)?access_roles\s*&&\s*%\(roles\)s", "TRUE", scoped)
    if not ctes: raise AccessDenied("KM_NUMERIC_QUERY_NOT_SCOPED")
    return "WITH "+", ".join(ctes)+" "+scoped, {**params, "_km_allowed_runs": allowed}


def graph_results(graph, keyword, limit=20):
    import json
    context = current_access()
    metadata = graph.query("MATCH (n:CsitKnowledgeEntity) RETURN DISTINCT n.sourceVersion AS source,n.lineage AS lineage LIMIT 2001")
    if len(metadata) > 2000: raise AccessDenied("KM_GRAPH_SCOPE_LIMIT")
    allowed = []
    for item in metadata:
        try:
            lineage = json.loads(item["lineage"])
            if lineage.get("sourceSystem") != "CSIT": continue
            require_reference(ResourceRef(str(lineage["documentId"]),int(lineage["version"]),"TestReport"))
            allowed.append(item["source"])
        except (ValueError,TypeError,KeyError):continue
        except AccessDenied as exc:
            if str(exc) in {"KM_SOURCE_AUTHORITY_UNAVAILABLE","KM_SUBJECT_REVOKED","KM_SOURCE_POLICY_FENCE_UNAVAILABLE"}:raise
    if not allowed:return []
    # Legacy Entity/Community records have no source-complete attribute lineage;
    # never use them as a fallback, including global GraphRAG summaries.
    rows=graph.query("""MATCH (a:CsitKnowledgeEntity)-[:CSIT_RELATION_SOURCE]->(r:CsitKnowledgeRelation)-[:CSIT_RELATION_TARGET]->(b:CsitKnowledgeEntity)
        WHERE a.sourceVersion IN $sources AND b.sourceVersion IN $sources AND r.sourceVersion IN $sources
          AND (a.name CONTAINS $keyword OR b.name CONTAINS $keyword)
        RETURN a.name AS entity,a.kind AS type,collect({neighbor:b.name,relation:r.kind}) AS connections LIMIT $limit""",
        params={"sources":list(set(allowed)),"keyword":str(keyword)[:200],"limit":max(1,min(int(limit),100))})
    context.revalidate()
    return rows
