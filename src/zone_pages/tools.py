"""Validated invocations of the existing read-only adapters, never model-supplied endpoints."""
from collections import Counter
from ..query_metrics import stage
from ..knowledge_access import current_access, AccessDenied
from .planning import TOOLS


class ToolExecutor:
    def __init__(self, plan, budget):
        self.plan,self.budget,self.counts,self.events=plan,budget,Counter(),[]

    def call(self, tool, params, action):
        allowed={'qdrant':{'query'},'neo4j':{'query'},'timescale':{'query'},'metadata':set(),
                 'equipment_search':{'query'},'equipment_status':{'equipment_id'},'system_time':set(),'general_knowledge':{'query'}}
        if tool not in self.plan['tools'] or tool not in TOOLS or set(params)!=allowed[tool]:raise AccessDenied('KM_TOOL_NOT_ALLOWED')
        for value in params.values():
            if not isinstance(value,str) or not 1<=len(value)<=2000:raise AccessDenied('KM_TOOL_PARAMETERS_INVALID')
        if tool=='equipment_search' and not 2<=len(params['query'])<=100:raise AccessDenied('KM_EQUIPMENT_QUERY_REQUIRED')
        if tool=='equipment_status':
            import re
            if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',params['equipment_id']):raise AccessDenied('KM_EQUIPMENT_ID_REQUIRED')
        if sum(self.counts.values())>=8 or self.counts[tool]>=TOOLS[tool]['max_calls']:raise AccessDenied('KM_TOOL_BUDGET_EXCEEDED')
        self.budget.check();access=current_access();access.revalidate()
        if tool.startswith('equipment_'):
            if access.permissions is None:raise AccessDenied('KM_ZONE_POLICY_REQUIRED')
            access.permissions.zone('equipment',data=False)
        self.counts[tool]+=1
        event={'tool':tool,'status':'started'};self.events.append(event)
        try:
            with stage(tool):value=action()
            self.budget.check();access.revalidate();event['status']='completed';return value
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
        if not items:return {'status':'empty','answer':'權威查詢成功，目前沒有符合名稱或型號的可用結果。','items':[]}
        exact=[i for i in items if entity.casefold() in {str(i[k]).casefold() for k in ('equipmentId','equipmentName','model')}]
        selected=exact[0] if len(exact)==1 else items[0] if len(items)==1 and not found['hasMore'] else None
        if selected is None:
            return {'status':'clarification','answer':'有多個設備符合條件，請提供精確設備識別碼再確認目前使用狀態。\n'+ '\n'.join(i['equipmentId']+'：'+i['equipmentName']+'／'+str(i['model'] or '') for i in items),'items':items}
        item=executor.call('equipment_status',{'equipment_id':selected['equipmentId']},lambda:client.equipment_status(access.principal,selected['equipmentId']))
        answer=item['equipmentName']+'（'+str(item['model'] or '')+'）目前'+('使用中' if item['isInUse'] else '未使用')+'；保管人：'+item['custodian']+'。\n權威查核時間：'+item['checkedAtUtc']+'。這是目前狀態，不代表其他時段的預約狀態。'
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
    for entity in entities:
        value=_equipment_one({**plan,'entity':entity},executor,client)
        results.append({'query':entity,**value});items.extend(value['items'] if value['status']=='ok' else [])
    status='ok' if all(v['status']=='ok' for v in results) else 'partial' if items else results[0]['status'] if len(results)==1 else 'unavailable'
    return {'status':status,'items':items,'results':results,
            'answer':'\n\n'.join((v['query']+'：\n' if len(results)>1 else '')+v['answer'] for v in results)}
