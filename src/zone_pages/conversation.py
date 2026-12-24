"""Two-hour task references and bounded, reauthorized extractive context; no history DB."""
import hashlib
import json
import os
import time
import uuid
from ..knowledge_access import AccessDenied, current_access, subject_stamp
from .agent import RESULT_TTL, continues_question, resets_context, document_reference


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class TaskReferences:
    def __init__(self, redis, owner, zone):
        self.redis, self.owner, self.zone = redis, owner, zone
        self.scope = _digest([owner, zone, os.getenv('KM_DEPLOYMENT_ID'), subject_stamp(),
                              getattr(current_access().permissions, 'stamp', None),current_access().deployment_receipt])

    def _conversation(self, cid):
        return 'zonepages:conversation:'+self.scope+':'+str(uuid.UUID(cid))

    def open(self, cid):
        if cid and self.redis.get(self._conversation(cid)+':closed'):
            raise AccessDenied('KM_CONVERSATION_CLOSED')

    def claim(self, body):
        self.open(body.conversation_id)
        task = str(uuid.uuid4())
        value = dict(task_id=task, scope=self.scope, zone=self.zone, owner=self.owner,
                     conversation_id=body.conversation_id, question=body.question,
                     fingerprint=_digest([body.question, body.file_ids, body.llm]), created_at=time.time())
        if body.request_id and body.conversation_id:
            key = self._conversation(body.conversation_id)+':request:'+body.request_id
            # Atomically publish both references before any worker can be submitted.
            raw, fresh = self.redis.eval("""
                local old=redis.call('GET',KEYS[1])
                if old then return {old,0} end
                redis.call('SET',KEYS[1],ARGV[1],'EX',ARGV[2])
                redis.call('SET',KEYS[2],ARGV[1],'EX',ARGV[2])
                return {ARGV[1],1}
                """,2,key,'zonepages:taskref:'+task,json.dumps(value),RESULT_TTL)
            if not fresh:
                old = json.loads(raw)
                if old.get('fingerprint') != value['fingerprint']:
                    raise AccessDenied('KM_REQUEST_REUSE_MISMATCH')
                return old, False
        else:
            self.redis.set('zonepages:taskref:'+task, json.dumps(value), ex=RESULT_TTL)
        return value, True

    def get(self, task):
        raw = self.redis.get('zonepages:taskref:'+task)
        if not raw:
            return None
        value = json.loads(raw)
        if value.get('scope') != self.scope:
            return None
        self.open(value.get('conversation_id'))
        return value

    def request(self, cid, request_id):
        self.open(cid)
        raw=self.redis.get(self._conversation(cid)+':request:'+str(uuid.UUID(request_id)))
        return json.loads(raw) if raw else None

    def close(self, cid):
        self.redis.set(self._conversation(cid)+':closed', '1', ex=RESULT_TTL)


def history_context(store, body, owner, zone):
    """Only server results enter context. A stale source is omitted, never trusted."""
    selected = []
    ids = list(dict.fromkeys(t.task_id for t in body.history if t.role == 'assistant' and t.task_id))[-8:]
    remaining = 6000  # conservative UTF-8/character bound inside the existing model budget
    access = current_access()
    for task in reversed(ids):
        before_deps = set(access.dependencies)
        try:
            refs=TaskReferences(store.redis,owner,zone)
            if store.redis.get('zonepages:taskref:'+task) and refs.get(task) is None:continue
            value = store.get(task, owner=owner, context_only=True)
        except AccessDenied as exc:
            access.dependencies.intersection_update(before_deps)
            if document_reference(body.question) or any(x in str(exc) for x in ('SUBJECT', 'CENTRAL', 'SYSTEM_ACCESS')):
                raise
            break
        if not value or value.get('_authority_zone') != zone or value.get('status') != 'completed':
            access.dependencies.intersection_update(before_deps)
            continue
        if value.get('conversation_id') != body.conversation_id:
            access.dependencies.intersection_update(before_deps)
            continue
        # A pronoun applies to the current thread, not every older subject.
        if selected and not continues_question(selected[-1].get('question',''),value):
            access.dependencies.intersection_update(before_deps)
            break
        # Explicit topic changes do not pull unrelated old answers into the prompt.
        if resets_context(body.question,value):
            access.dependencies.intersection_update(before_deps)
            continue
        followup=continues_question(body.question,value)
        if not followup:
            access.dependencies.intersection_update(before_deps)
            break
        if remaining < 300:
            access.dependencies.intersection_update(before_deps)
            break
        question = value.get('question', '')[:500]
        answer = value.get('answer_main', '')[:min(1400, remaining-500)]
        remaining -= len(question)+len(answer)
        selected.append({**value, '_context_question':question, '_context_answer':answer})
        if len(selected) == 4:
            break
    return list(reversed(selected))
