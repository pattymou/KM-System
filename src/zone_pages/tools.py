"""Validated invocations of the existing read-only adapters, never model-supplied endpoints."""
from collections import Counter
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from contextlib import contextmanager
import threading
from ..query_metrics import stage
from ..knowledge_access import current_access, AccessDenied
from .planning import TOOLS


class ToolExecutor:
    def __init__(self, plan, budget):
        self.plan,self.budget,self.counts,self.events=plan,budget,Counter(),[]
        self._lock=threading.Lock()
        self._live_batch=False

    @contextmanager
    def equipment_batch(self):
        access=current_access();self.budget.check();access.revalidate()
        if access.permissions is None:raise AccessDenied('KM_ZONE_POLICY_REQUIRED')
        access.permissions.zone('equipment',data=False)
        self._live_batch=True
        try:
            yield
            self.budget.check();access.revalidate()
        finally:self._live_batch=False

    @contextmanager
    def case_batch(self):
        access=current_access();self.budget.check();access.revalidate()
        if access.permissions is None:raise AccessDenied('KM_ZONE_POLICY_REQUIRED')
        access.permissions.zone('csit',data=False)
        self._live_batch=True
        try:
            yield
            self.budget.check();access.revalidate()
        finally:self._live_batch=False

    def call(self, tool, params, action):
        allowed={'qdrant':{'query'},'neo4j':{'query'},'timescale':{'query'},'metadata':set(),
                 'equipment_search':{'query'},'equipment_status':{'equipment_id'},
                 'equipment_reservation_availability':{'equipment_id','from_utc','to_utc'},
                 'environment_search':{'query'},
                 'environment_reservation_availability':{'environment_id','from_utc','to_utc'},
                 'verification_application_search':{'application_no','product_model','project_name','status','case_status','query'},
                 'verification_application_progress':{'application_no'},
                 'system_time':set(),'general_knowledge':{'query'}}
        if tool not in self.plan['tools'] or tool not in TOOLS or set(params)!=allowed[tool]:raise AccessDenied('KM_TOOL_NOT_ALLOWED')
        optional_empty_tools={'environment_search','verification_application_search'}
        for value in params.values():
            min_len=0 if tool in optional_empty_tools else 1
            if not isinstance(value,str) or not min_len<=len(value)<=2000:raise AccessDenied('KM_TOOL_PARAMETERS_INVALID')
        if tool=='equipment_search' and not 2<=len(params['query'])<=100:raise AccessDenied('KM_EQUIPMENT_QUERY_REQUIRED')
        if tool in {'equipment_status','equipment_reservation_availability'}:
            import re
            if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',params['equipment_id']):raise AccessDenied('KM_EQUIPMENT_ID_REQUIRED')
        if tool=='verification_application_progress':
            import re
            if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',params['application_no']):raise AccessDenied('KM_LIVE_QUERY_INVALID')
        with self._lock:
            if sum(self.counts.values())>=12 or self.counts[tool]>=TOOLS[tool]['max_calls']:raise AccessDenied('KM_TOOL_BUDGET_EXCEEDED')
            self.counts[tool]+=1
        live_tools={'equipment_search','equipment_status','equipment_reservation_availability','environment_search','environment_reservation_availability','verification_application_search','verification_application_progress'}
        live_batch=self._live_batch and tool in live_tools
        self.budget.check();access=current_access()
        if not live_batch:access.revalidate()
        if tool.startswith(('equipment_','environment_')):
            if access.permissions is None:raise AccessDenied('KM_ZONE_POLICY_REQUIRED')
            access.permissions.zone('equipment',data=False)
            if tool in {'equipment_reservation_availability','environment_search','environment_reservation_availability'} and access.permissions.external:
                raise AccessDenied('KM_EQUIPMENT_ACCESS_DENIED')
        if tool.startswith('verification_application_'):
            if access.permissions is None:raise AccessDenied('KM_ZONE_POLICY_REQUIRED')
            access.permissions.zone('csit',data=False)
        event={'tool':tool,'status':'started'};self.events.append(event)
        try:
            with stage(tool):value=action()
            self.budget.check()
            if not live_batch:access.revalidate()
            event['status']='completed';return value
        except Exception:
            event['status']='failed';raise


def _equipment_one(plan, executor, client=None):
    """Strict safe projections are validated again by the existing authority client."""
    access=current_access();entity=plan['entity']
    if not 2<=len(entity)<=100:
        return {'status':'clarification','answer':'請提供至少兩個字元的設備名稱、型號或精確設備識別碼。','items':[]}
    if client is None:
        from ..csit_access import authority_client
        client=authority_client()
    try:
        found=executor.call('equipment_search',{'query':entity},lambda:client.equipment_search(access.principal,entity,1,5))
        items=found['items']
        if not items:
            import re
            if re.fullmatch(r'[A-Za-z0-9_.-]{2,100}', entity) and re.search(r'\d', entity):
                try:
                    item=executor.call('equipment_status',{'equipment_id':entity},lambda:client.equipment_status(access.principal,entity))
                    return {'status':'ok','answer':equipment_answer([item]),'items':[item]}
                except AccessDenied as exc:
                    if str(exc) == 'KM_EQUIPMENT_NOT_FOUND':
                        return {'status':'empty','answer':'權威查詢成功，目前沒有符合名稱、型號或設備編號的可用結果。','items':[]}
                    raise
            return {'status':'empty','answer':'權威查詢成功，目前沒有符合名稱或型號的可用結果。','items':[]}
        exact=[i for i in items if entity.casefold() in {str(i[k]).casefold() for k in ('equipmentId','equipmentName','model')}]
        selected=exact[0] if len(exact)==1 else items[0] if len(items)==1 and not found['hasMore'] else None
        if selected is None:
            return {'status':'clarification','answer':'有多個設備符合條件，請提供精確設備識別碼再確認目前使用狀態。\n'+ '\n'.join(i['equipmentId']+'：'+i['equipmentName']+'／'+str(i['model'] or '') for i in items),'items':items}
        item=executor.call('equipment_status',{'equipment_id':selected['equipmentId']},lambda:client.equipment_status(access.principal,selected['equipmentId']))
        answer=equipment_answer([item])
        return {'status':'ok','answer':answer,'items':[item]}
    except AccessDenied as exc:
        code=str(exc)
        if code in {'KM_EQUIPMENT_ACCESS_DENIED','KM_ZONE_ACCESS_DENIED','KM_ZONE_POLICY_REQUIRED'}:
            return {'status':'denied','answer':'目前身分無權執行此設備查詢。','items':[]}
        if code in {'KM_SOURCE_AUTHORITY_UNAVAILABLE','KM_EQUIPMENT_AUTHORITY_UNAVAILABLE'}:
            return {'status':'source_unavailable','answer':'設備權威來源暫時無法確認；不能判定為查無設備或未使用。','items':[]}
        raise


def equipment_lookup(plan, executor, client=None):
    entities=plan.get('entities') or [plan['entity']]
    if len(entities)>4:
        return {'status':'clarification','answer':'每次最多查詢四個設備，請縮小查詢範圍。','items':[],'results':[]}
    results=[];items=[]
    # Each AuthorityClient call still verifies the subject before and after its
    # HTTP request and validates its exact projection. Batch boundaries also
    # check the full local/central policy; no positive authorization is cached.
    with executor.equipment_batch():
        if len(entities)==1:values=[_equipment_one({**plan,'entity':entities[0]},executor,client)]
        else:
            with ThreadPoolExecutor(max_workers=min(3,len(entities)),thread_name_prefix='km-equipment') as pool:
                futures=[pool.submit(copy_context().run,_equipment_one,{**plan,'entity':entity},executor,client) for entity in entities]
                values=[future.result() for future in futures]
    for entity,value in zip(entities,values):
        results.append({'query':entity,**value});items.extend(value['items'] if value['status']=='ok' else [])
    status='ok' if all(v['status']=='ok' for v in results) else 'partial' if items else results[0]['status'] if len(results)==1 else 'unavailable'
    failures='\n\n'.join(v['query']+'：'+v['answer'] for v in results if v['status']!='ok')
    return {'status':status,'items':items,'results':results,
            'answer':'\n\n'.join(filter(None,[equipment_answer(items),failures]))}


def taipei_time(value):
    if not value: return '無法確認'
    try:
        parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
        if parsed.tzinfo is None: return '無法確認'
        return parsed.astimezone(ZoneInfo('Asia/Taipei')).strftime('%Y/%m/%d %H:%M')
    except (TypeError,ValueError,AttributeError): return '無法確認'


def equipment_answer(items):
    """Only current borrowed records can supply an end time; RD has no end column."""
    if not items: return ''
    internal=all('borrowedUntilUtc' in item for item in items)
    cell=lambda value:str(value or '').replace('|','\\|').replace('\n',' ').replace('\r',' ')
    def row(item):
        state='使用中' if item['isInUse'] else '未使用'
        end=item.get('borrowedUntilUtc')
        if internal and item['isInUse'] and end:
            if datetime.fromisoformat(end.replace('Z','+00:00')) < datetime.now(timezone.utc): state='使用中（逾期未還）'
        until=taipei_time(end) if item['isInUse'] else '—'
        name=item['equipmentName']+(('（'+item['model']+'）') if item.get('model') else '')
        return [cell(name),state,*([until] if internal else []),cell(item['custodian'])]
    if len(items)==1:
        values=row(items[0]);answer=values[0]+'：'+values[1]+('；借用至：'+values[2] if internal else '')+'；保管人：'+values[-1]+'。'
    else:
        columns=['設備名稱','使用狀態',*(['借用至'] if internal else []),'保管人']
        answer='| '+' | '.join(columns)+' |\n| '+' | '.join(['---']*len(columns))+' |\n'+'\n'.join('| '+' | '.join(row(item))+' |' for item in items)
    checked='、'.join(dict.fromkeys(taipei_time(item['checkedAtUtc']) for item in items))
    return answer+'\n\n查核時間：'+checked+'（Asia/Taipei） · 資料來源：CSIT 即時狀態。'
