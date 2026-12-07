"""RCA (root-cause analysis) endpoints for the product-verification zone.

    GET  /api/rca/v1/status               what this deployment can do (comparison always; analysis only when KM_RCA_ANALYZE=1)
    GET  /api/rca/v1/runs                 selectable reports (read-only, role filtered), with formula-error details
    POST /api/rca/v1/compare              deterministic comparison pack for 2..6 reports (no model, answers at once)
    POST /api/rca/v1/analyze              202 + task id: the model runs in a Celery worker, never in this web process
    GET  /api/rca/v1/analyze/{task_id}    running | done (pack + verified analysis) | failed; only the asker may read a finished result

Off unless KM_RCA_ENABLED=1. A KM login is required; the reports a caller may see are the ones whose access_roles intersect KM_RCA_ROLES
(default CSIT_ENGINEER, the role the report importer assigns). The model only ever sees the comparison pack, never the database.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Callable, Protocol

from fastapi import APIRouter, Depends, HTTPException, Request, Response, Query
from pydantic import BaseModel, Field

from ..report_numeric import compare, query, rca_service
from ..instance_isolation import configured_instance_id
from .knowledge_boundary import source_authorization

logger = logging.getLogger("km.rca")
ANALYZE_TASK = "tasks.rca_analyze_task"


class CompareRequest(BaseModel):
    run_ids: list[str] = Field(min_length=2, max_length=compare.MAX_RUNS)
    focus: dict | None = None  # band / bandwidth_mhz / direction: narrows what is compared and what the model sees


class EngineeringRequest(BaseModel):
    run_ids: list[str] = Field(min_length=1, max_length=compare.MAX_RUNS)
    question: str = Field(default='', max_length=500)


class AnalyzeRequest(CompareRequest):
    question: str = Field(default="", max_length=500)


class TaskQueue(Protocol):
    def submit(self, run_ids: list[str], question: str, owner: dict, focus: dict | None = None) -> str: ...
    def fetch(self, task_id: str) -> dict | None: ...   # None = not finished (or unknown); else the task's result dict


class CeleryTasks:
    """The analysis runs in the search worker (same queue as the Wi-Fi agent), so a slow model never occupies a web worker."""
    def submit(self, run_ids, question, owner, focus=None):
        from .tasks import celery_app
        return celery_app.send_task(ANALYZE_TASK, args=[run_ids, question, owner, focus], queue="search").id

    def fetch(self, task_id):
        from celery.result import AsyncResult
        from .tasks import celery_app
        result = AsyncResult(task_id, app=celery_app)
        if not result.ready():
            return None
        value = result.result
        return value if isinstance(value, dict) else {"status": "failed", "detail": "分析工作異常結束", "owner": None}


def _identity(request: Request) -> dict:
    identity = getattr(request.state, "km_identity", None)
    if not identity:
        raise HTTPException(status_code=401, detail="KM login required")
    return identity


def _owner(identity: dict) -> dict:
    return {"user_id": identity["sub"], "instance_id": identity.get("instance_id")}


def default_roles() -> list[str]:
    return [r.strip() for r in os.getenv("KM_RCA_ROLES", "CSIT_ENGINEER").split(",") if r.strip()]


def default_connect():
    """A connection to the report store, opened per call so a missing or wrong setting is a 503 for RCA only, never a startup failure of the app."""
    import psycopg
    if os.getenv('KM_ENV')=='dev_isolated':
        return psycopg.connect(os.environ['TIMESCALEDB_URL'],options='-c default_transaction_read_only=on -c statement_timeout=8000',connect_timeout=5)
    try:
        dsn = Path(os.environ["KM_RCA_DSN_FILE"]).read_text().strip() if os.getenv("KM_RCA_DSN_FILE") else os.environ["KM_RCA_DSN"]
        return psycopg.connect(dsn, autocommit=True, options="-c default_transaction_read_only=on -c statement_timeout=8000", connect_timeout=5)
    except (KeyError, OSError, psycopg.Error):
        logger.warning("RCA report store unavailable", exc_info=True)
        raise HTTPException(status_code=503, detail="RCA report store is not available") from None


def default_llm() -> Callable[[list[dict]], str]:
    if os.getenv('KM_ENV')=='dev_isolated':
        from .zone_routes import _complete
        return _complete()
    from .ollama_client import _build_primary_client
    from ..main import load_config
    client, _label = _build_primary_client(load_config())
    if client is None:
        raise RuntimeError("no primary LLM configured")
    # The shared default (60 s) suits short chat answers; an analysis of a large comparison needs longer. Only this task's own client is changed.
    client.timeout = float(os.getenv("KM_RCA_LLM_TIMEOUT_SECONDS", "300"))
    def call(messages):
        from ..knowledge_sources import enforced
        from ..knowledge_access import current_access
        if enforced(): current_access().revalidate()
        answer = client.chat.completions.create(messages=messages, temperature=0).choices[0].message.content or ""
        if enforced(): current_access().revalidate()
        return answer
    call.client = client  # lets the task shorten a later call so the whole analysis stays inside its budget
    return call


def create_router(connect: Callable | None = None, tasks: TaskQueue | None = None, roles: Callable[[], list[str]] | None = None,
                  analyze_enabled: Callable[[], bool] | None = None) -> APIRouter:
    router = APIRouter(prefix="/api/rca/v1", tags=["RCA"], dependencies=[Depends(source_authorization, scope="function")])
    connect_ = connect or default_connect
    roles_ = roles or default_roles
    if tasks is None and configured_instance_id():
        class SourceAuthorizedTasks:
            def submit(self,run_ids,question,owner,focus=None):
                import uuid
                from contextvars import copy_context
                from .zone_routes import _pool,_redis
                from ..zone_pages.agent import TaskStore
                from ..knowledge_access import current_access,AccessDenied
                from dataclasses import asdict
                import hashlib,json
                principal=current_access().principal
                stamp={**asdict(principal),'roles':sorted(principal.roles)}
                cache_key='km:rca:reuse:'+hashlib.sha256(json.dumps(['engineering-1',owner,stamp,run_ids,question,focus],sort_keys=True).encode()).hexdigest()
                redis=_redis();cached=redis.get(cache_key)
                if cached:
                    old_id=cached.decode() if isinstance(cached,bytes) else cached
                    try:old=TaskStore(redis).get(old_id,owner=owner)
                    except AccessDenied:
                        current_access().revalidate();old={'status':'invalidated'}
                    if old is None or old.get('status')=='done':return old_id
                    redis.delete(cache_key)
                task_id=str(uuid.uuid4())
                # One in-flight task per owner/identity version/evidence selection,
                # including requests from another browser or web replica.
                if not redis.set(cache_key,task_id,nx=True,ex=120):
                    pending=redis.get(cache_key)
                    if pending:return pending.decode() if isinstance(pending,bytes) else pending
                    raise RuntimeError('analysis reservation expired')
                def work():
                    from ..knowledge_access import current_access
                    try:
                        from .openai_compatible_client import RagBudget,rag_budget
                        from .knowledge_browse import engineering_knowledge
                        holder={}
                        def complete(messages):
                            if 'call' not in holder:holder['call']=default_llm()
                            return holder['call'](messages)
                        with rag_budget(RagBudget()) as budget:
                            value=rca_service.analyze(connect_,roles_(),complete,run_ids,question,focus,
                                knowledge=lambda pack,q: engineering_knowledge(pack['runs'],q))
                            value['budget']=budget.public()
                            if value['rca'].get('status')=='unavailable':value['rca']['attempts']=budget.calls
                        current_access().revalidate()
                        TaskStore(_redis()).save(task_id,dict(value,owner=owner,status='done'))
                        _redis().set(cache_key,task_id,ex=7200)
                    except Exception:
                        TaskStore(_redis()).save(task_id,dict(owner=owner,status='failed',detail='分析失敗或來源授權已失效'))
                        redis.delete(cache_key)
                try:_pool.submit(copy_context().run,work)
                except Exception:
                    redis.delete(cache_key);raise
                return task_id
            def fetch(self,task_id):
                from .zone_routes import _redis
                from ..zone_pages.agent import TaskStore
                return TaskStore(_redis()).get(task_id)
        queue=SourceAuthorizedTasks()
    else:queue = tasks or CeleryTasks()
    can_analyze = analyze_enabled or (lambda: tasks is not None or os.getenv("KM_RCA_ANALYZE") == "1")

    def _guard(request: Request) -> dict:
        identity = _identity(request)
        if os.getenv("KM_RCA_ENABLED") != "1" and connect is None:
            raise HTTPException(status_code=503, detail="RCA is not enabled")
        return identity

    def _pack(conn, run_ids: list[str], focus: dict | None = None) -> dict:
        try:
            return compare.build_pack(conn, run_ids, roles_(), focus)
        except compare.CompareError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None

    @router.get("/status")
    def status(request: Request):
        _guard(request)
        return {"compare": True, "analyze": bool(can_analyze())}

    @router.get("/runs")
    def list_runs(request: Request, product: str = "", report_type: str = ""):
        _guard(request)
        with connect_() as conn:
            rows = compare._rows(conn, """SELECT r.test_run_id, r.product_id, r.dut_model, r.report_type, r.technology, r.npi_stage, r.firmware_version, r.hardware_version,
                       r.chipset_vendor, r.test_date, r.overall_result, r.quality_status, r.formula_error_count, r.document_id, p.quality
                FROM km_test.test_run r LEFT JOIN km_test.report_package p USING (test_run_id)
                WHERE r.access_roles && %(roles)s AND r.publish_status = 'published' AND (%(p)s = '' OR r.product_id ILIKE %(l)s OR r.dut_model ILIKE %(l)s)
                  AND (%(t)s = '' OR r.report_type = %(t)s) ORDER BY r.product_id, r.test_date DESC NULLS LAST, r.report_type LIMIT 300""",
                {"roles": roles_(), "p": product, "l": "%" + product.replace("%", "").replace("_", r"\_") + "%", "t": report_type})
        for r in rows:
            r["test_date"] = r["test_date"].isoformat() if r["test_date"] else None
            r["error_summary"] = compare.error_summary(r.pop("quality"))
        return {"runs": rows, "report_types": sorted(query.REPORT_TYPES)}

    @router.get('/runs/{run_id:path}')
    def report_detail(run_id: str, request: Request):
        _guard(request)
        with connect_() as conn:
            rows=query._rows(conn,"""SELECT r.test_run_id,r.document_id,r.document_version,r.product_id,r.report_type,
                r.overall_result,p.quality FROM km_test.test_run r LEFT JOIN km_test.report_package p USING(test_run_id)
                WHERE r.test_run_id=%(run)s AND r.access_roles && %(roles)s AND r.publish_status='published'""",
                {'run':run_id,'roles':roles_()})
            if not rows:raise HTTPException(404,'report not found')
            row=rows[0];quality=row.pop('quality') or {}
            row['measurements']=query._rows(conn,"""SELECT test_case_id,test_case_name,metric_name,value,unit,value_basis,
                band,bandwidth_mhz,direction,source_sheet,source_cell_range FROM km_test.test_measurement
                WHERE test_run_id=%(run)s ORDER BY test_case_id,metric_name""",{'run':run_id})
            row['results']=query._rows(conn,"""SELECT test_case_id,item_label,result,criteria_value,criteria_unit,source_sheet,
                source_cell_range FROM km_test.test_item_result WHERE test_run_id=%(run)s ORDER BY test_case_id""",{'run':run_id})
            row['source_reported_evidence']=quality.get('source_text_evidence',[])
            return row

    @router.get('/benchmark')
    def benchmark(request: Request, apparatus_id: str=''):
        _guard(request)
        if len(apparatus_id)>200:raise HTTPException(422,'apparatus_id too long')
        with connect_() as conn:
            rows=query._rows(conn,"""SELECT r.test_run_id,r.document_id,r.document_version,r.product_id,r.report_type,
                m.test_case_id,m.metric_name,m.unit,m.band,m.bandwidth_mhz,m.direction,m.value_basis,
                count(*) AS samples,avg(m.value) AS average,min(m.value) AS minimum,max(m.value) AS maximum
                FROM km_test.test_measurement m JOIN km_test.test_run r USING(test_run_id)
                WHERE r.access_roles && %(roles)s AND r.publish_status='published'
                AND (%(apparatus)s='' OR EXISTS(SELECT 1 FROM km_test.test_condition c
                    WHERE c.test_run_id=r.test_run_id AND c.name='apparatus_id' AND c.text_value=%(apparatus)s))
                GROUP BY r.test_run_id,r.document_id,r.document_version,r.product_id,r.report_type,
                    m.test_case_id,m.metric_name,m.unit,m.band,m.bandwidth_mhz,m.direction,m.value_basis
                ORDER BY r.test_run_id,m.test_case_id,m.metric_name LIMIT 400""",{'roles':roles_(),'apparatus':apparatus_id})
        return {'apparatus_id':apparatus_id,'rows':rows,'comparison_basis':'same source and explicit conditions'}

    def engineering_view(run_ids, question='', request=None):
        from ..report_numeric import engineering
        from .knowledge_browse import engineering_knowledge
        from ..knowledge_access import current_access,AccessDenied
        from .openai_compatible_client import RagBudget,rag_budget
        with rag_budget(RagBudget()):
            with connect_() as conn:
                runs=compare.load_runs(conn,run_ids,roles_(),minimum=1,maximum=20)
                value=engineering.dossier(runs,compare.load_directions(conn))
                pack=compare.compare_runs(runs,compare.load_directions(conn)) if 2<=len(runs)<=compare.MAX_RUNS and len({r['report_type'] for r in runs})==1 else None
            evidence=engineering_knowledge(runs,question)
            value.update({k:v for k,v in evidence.items() if k!='texts'})
            value['comparison']=pack
            value['validation_strategy']=(engineering.strategy(runs,pack)+evidence.get('validation_strategy',[]))[:12]
            value['equipment_aggregates']=[]
            apparatus=sorted({aid for run in runs for aid in engineering.apparatus_ids(run)})
            if apparatus and request is not None:
                from .zone_routes import zone_equipment_analyses
                for aid in apparatus[:3]:
                    try:
                        original=zone_equipment_analyses('csit',aid,request)
                        value['equipment_aggregates'].append({'apparatus_id':aid,'status':'ok',**original})
                    except AccessDenied:raise
                    except Exception:
                        value['equipment_aggregates'].append({'apparatus_id':aid,'status':'unavailable','analyses':[]})
                value['equipment_aggregates_truncated']=len(apparatus)>3
            current_access().revalidate()
            return value

    @router.post('/engineering')
    def selected_engineering(body: EngineeringRequest, request: Request, response: Response):
        _guard(request)
        response.headers['Cache-Control']='private, no-store'
        try:return engineering_view(body.run_ids,body.question,request)
        except compare.CompareError as exc:raise HTTPException(422,str(exc)) from None

    @router.get('/engineering')
    def equipment_history(request: Request, response: Response, product_id: str=Query(default='',max_length=200),
                          apparatus_id: str=Query(default='',max_length=128)):
        _guard(request)
        if bool(product_id)==bool(apparatus_id):raise HTTPException(422,'請指定一個來源產品 ID 或 apparatus_id')
        with connect_() as conn:
            rows=compare._rows(conn,"""SELECT r.test_run_id FROM km_test.test_run r
                WHERE r.access_roles && %(roles)s AND r.publish_status='published'
                AND (%(product)s='' OR r.product_id=%(product)s)
                AND (%(apparatus)s='' OR EXISTS(SELECT 1 FROM km_test.test_condition c
                    WHERE c.test_run_id=r.test_run_id AND c.name='apparatus_id' AND c.text_value=%(apparatus)s))
                ORDER BY r.test_date DESC NULLS LAST,r.test_run_id LIMIT 21""",
                {'roles':roles_(),'product':product_id,'apparatus':apparatus_id})
        response.headers['Cache-Control']='private, no-store'
        if not rows:return {'reports':[],'trends':[],'cases':[],'validation_strategy':[],'note':'沒有符合此精確 ID 的可讀報告，不以相似名稱替代。'}
        value=engineering_view([r['test_run_id'] for r in rows[:20]],request=request)
        value.update(selection={'product_id':product_id,'apparatus_id':apparatus_id},truncated_reports=len(rows)>20)
        return value

    @router.post("/compare")
    def compare_endpoint(body: CompareRequest, request: Request):
        _guard(request)
        with connect_() as conn:
            return _pack(conn, body.run_ids, body.focus)

    @router.post("/analyze", status_code=202)
    def analyze(body: AnalyzeRequest, request: Request):
        identity = _guard(request)
        if not can_analyze():
            raise HTTPException(status_code=503, detail="RCA analysis is not enabled")
        with connect_() as conn:
            _pack(conn, body.run_ids, body.focus)  # an impossible selection fails here, at once, instead of after a queue wait
        try:
            task_id = queue.submit(body.run_ids, body.question.strip(), _owner(identity), body.focus)
        except Exception:  # noqa: BLE001 - broker down: the comparison still works
            logger.warning("RCA analysis could not be queued", exc_info=True)
            raise HTTPException(status_code=503, detail="分析佇列暫時無法使用") from None
        return {"task_id": task_id, "status": "submitted"}

    @router.get("/analyze/{task_id}")
    def analyze_result(task_id: str, request: Request):
        identity = _guard(request)
        try:
            value = queue.fetch(task_id)
        except Exception:  # noqa: BLE001
            logger.warning("RCA result lookup failed", exc_info=True)
            raise HTTPException(status_code=503, detail="分析結果暫時無法讀取") from None
        if value is None:
            return {"status": "running"}
        if value.get("owner") != _owner(identity):
            raise HTTPException(status_code=404, detail="task not found")
        return {k: v for k, v in value.items() if k != "owner" and not k.startswith("_authority_")}

    return router
