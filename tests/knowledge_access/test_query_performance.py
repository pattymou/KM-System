"""以合成邊界驗證去重、並行及確定性擷取；實際速度另由受控 DEV 診斷量測。"""
import time
import threading
import unittest
from dataclasses import replace
from unittest.mock import patch
from src.knowledge_access import AccessContext,AccessDenied,ResourceGrant,knowledge_scope
from src.km_permissions import Permissions
from src.zone_pages.facts import extract_fact
from src.zone_pages.tools import ToolExecutor,equipment_lookup
from src.zone_pages.planning import query_plan
from src.web_api.openai_compatible_client import RagBudget
from src.query_metrics import measurements,snapshot,stage
from tests.knowledge_access.test_authority import subject


class PerformanceSafety(unittest.TestCase):
    def test_manifest_revalidation_keeps_fresh_source_checks_and_end_revocation(self):
        calls=[];active=[True]
        def verify(p):calls.append('identity');return active[0]
        def resolve(p,key,revision):
            calls.append(key)
            if key=='second':active[0]=False
            return ResourceGrant(key,revision,'shared','',True,True,True,'current')
        c=AccessContext(subject(),verify,resolve,dependencies={('first','v1'),('second','v1')})
        with self.assertRaisesRegex(AccessDenied,'KM_SUBJECT_REVOKED'):c.revalidate()
        self.assertEqual(calls.count('identity'),2)
        self.assertIn('first',calls);self.assertIn('second',calls)

    def test_new_source_always_checks_identity_and_policy_no_ttl_cache(self):
        seen=[]
        def grant(p,k,r):seen.append('policy');return ResourceGrant(k,r,'shared','',True,True,True,'current')
        c=AccessContext(subject(),lambda p:seen.append('identity') or True,grant)
        c.require('doc','v1');c.require('doc','v1')
        self.assertEqual(seen,['identity','policy','identity','policy'])

    def test_revoked_source_and_generation_change_still_fail(self):
        granted=[ResourceGrant('doc','v1','shared','',True,True,True,'v1')]
        c=AccessContext(subject(),lambda p:True,lambda *a:granted[0]);c.require('doc','v1')
        granted[0]=replace(granted[0],policy_version='v2')
        with self.assertRaisesRegex(AccessDenied,'KM_SOURCE_GENERATION_CHANGED'):c.revalidate()
        granted[0]=replace(granted[0],source_allows=False)
        with self.assertRaisesRegex(AccessDenied,'KM_SOURCE_ACCESS_DENIED'):c.revalidate()

    def test_equipment_has_bounded_parallelism_order_and_complete_metrics(self):
        lock=threading.Lock();running=[0];peak=[0];auth=[]
        c=AccessContext(subject(),lambda p:auth.append(1) or True,lambda *a:None,permissions=Permissions(False,'user'))
        class Client:
            def equipment_search(self,p,q,*args):
                with lock:running[0]+=1;peak[0]=max(peak[0],running[0])
                time.sleep(.025)
                with lock:running[0]-=1
                if q=='Missing':return {'items':[],'hasMore':False}
                return {'items':[dict(equipmentId=q,equipmentName=q,model=None)],'hasMore':False}
            def equipment_status(self,p,q):
                if q=='Denied':raise AccessDenied('KM_EQUIPMENT_ACCESS_DENIED')
                return dict(equipmentId=q,equipmentName=q,model=None,isInUse=False,custodian='fixture',checkedAtUtc='2026-12-10T00:00:00Z')
        plan=query_plan('Alpha、Beta、Gamma目前有人使用嗎');plan['entities']=['Alpha','Beta','Missing','Denied']
        with knowledge_scope(c),measurements():
            executor=ToolExecutor(plan,RagBudget());result=equipment_lookup(plan,executor,Client());metrics=snapshot()
        self.assertEqual([r['query'] for r in result['results']],plan['entities'])
        self.assertEqual([r['status'] for r in result['results']],['ok','ok','empty','denied'])
        self.assertEqual(result['status'],'partial');self.assertGreater(peak[0],1);self.assertLessEqual(peak[0],3)
        self.assertEqual(metrics['equipment_search']['calls'],4);self.assertEqual(metrics['equipment_status']['calls'],3)
        self.assertEqual(len(auth),2)  # one fresh check at each empty-manifest batch boundary

    def test_equipment_central_revocation_is_global_not_partial_success(self):
        active=[True];c=AccessContext(subject(),lambda p:active[0],lambda *a:None,permissions=Permissions(False,'user'))
        class Client:
            def equipment_search(self,*args):active[0]=False;return {'items':[],'hasMore':False}
        plan=query_plan('Alpha目前有人使用嗎')
        with knowledge_scope(c),self.assertRaisesRegex(AccessDenied,'KM_SUBJECT_REVOKED'):
            equipment_lookup(plan,ToolExecutor(plan,RagBudget()),Client())

    def test_pool_does_not_expand_tool_or_model_budget(self):
        c=AccessContext(subject(),lambda p:True,lambda *a:None,permissions=Permissions(False,'user'))
        plan=query_plan('Alpha目前有人使用嗎');executor=ToolExecutor(plan,RagBudget())
        with knowledge_scope(c):
            for _ in range(4):executor.call('equipment_search',{'query':'Alpha'},lambda:None)
            with self.assertRaisesRegex(AccessDenied,'KM_TOOL_BUDGET_EXCEEDED'):executor.call('equipment_search',{'query':'Alpha'},lambda:None)


class ExactFacts(unittest.TestCase):
    def passage(self,entity='ALPHA',value='3 m',**changes):
        return dict(content='Resource: '+entity+'\nReach: '+value,
                    source_reference={'document_id':'fixture','version':2},evidence_kind='document_fact',**changes)

    def test_exact_resource_property_quote_and_original_reference(self):
        p=self.passage();r=extract_fact('ALPHA Reach 是多少？',[p])
        self.assertEqual(r['candidates'][0]['quote'],'Reach: 3 m');self.assertIn('[S1]',r['answer'])
        self.assertEqual(r['method'],'bounded_original_fields')
        self.assertIsNone(extract_fact('ALPHA Reach 是多少？',[self.passage('NALPHA')]))
        # A translated property needs semantic evidence, never a guessed metric alias.
        self.assertIsNone(extract_fact('ALPHA距離是多少？',[p]))

    def test_conflict_uncertainty_and_wrong_property_fall_back(self):
        q='ALPHA Reach 是多少？'
        for passages in [[self.passage(),self.passage(value='5 m')],
                         [self.passage(),self.passage(value='unknown')],
                         [self.passage(value='example 3 m')],
                         [self.passage(value='no clear path 3 m')],
                         [{**self.passage(),'content':'Resource: ALPHA\nOther property: 3 m'}]]:
            with self.subTest(passages=passages):self.assertIsNone(extract_fact(q,passages))

    def test_complex_questions_missing_provenance_and_other_dimensions_fall_back(self):
        for q in ['比較ALPHA與BETA Reach？','ALPHA操作流程與Reach是多少？','ALPHA延遲是多少？','Reach是多少？']:
            self.assertIsNone(extract_fact(q,[self.passage()]))
        for change in [{'source_reference':None},{'evidence_kind':'graph_association'},{'analysis_eligible':False}]:
            self.assertIsNone(extract_fact('ALPHA Reach 是多少？',[{**self.passage(),**change}]))


class PerRequestAclDeduplicationSafety(unittest.TestCase):
    def _catalog_fixture(self, *, dept_b_secret='SECRET_RD_B'):
        import uuid
        from qdrant_client import QdrantClient, models
        from src.zone_pages.catalog import ZoneCatalog
        from src.csit_access import ResourceRef
        client = QdrantClient(':memory:')
        self.addCleanup(client.close)
        col = 'p2_acl_fixture'
        client.create_collection(col, vectors_config=models.VectorParams(size=3, distance=models.Distance.COSINE))
        specs = [
            ('shared-doc', 'shared', '', False, 'Shared tech spec 42 dBm'),
            ('rda-doc', 'department', 'RD-A', False, 'RD-A spec 55 dBm'),
            ('rdb-doc', 'department', 'RD-B', True, dept_b_secret),
            ('csit-doc', 'csit_internal', 'CSIT', False, 'CSIT internal procedure 77 dBm'),
        ]
        grants = {}
        points = []
        refs = {}
        for idx, (name, scope, dept, is_report, text) in enumerate(specs, 1):
            did = str(uuid.uuid5(uuid.NAMESPACE_DNS, f'p2-{name}'))
            rev = f'{did}:v1'
            key = f'{col}:{rev}'
            stype = 'TestReport' if is_report else 'VendorFile'
            refs[key] = ResourceRef(did, 1, stype, did)
            grants[key] = ResourceGrant(key, rev, scope, dept, True, True, True, 'pv1', report=is_report)
            points.append(models.PointStruct(
                id=did, vector=[1.0, 0.0, 0.0],
                payload={'source_entity_id': did, 'document_id': did, 'document_version': 1, 'source_type': stype,
                         'doc_name': name, 'topic_zone': 'Wi-Fi', 'index_state': 'Current', 'content': text}
            ))
        client.upsert(col, points)
        catalog = ZoneCatalog(client, lambda _: [[1.0, 0.0, 0.0]], sources=((col, None, 'content', ()),))
        return catalog, grants, refs

    def test_documents_and_search_fence_mid_scan_revocation_and_preserve_isolation(self):
        catalog, grants, _ = self._catalog_fixture()
        # 1. Cross-department & cross-role isolation with fenced batch check
        rd_a = subject('RD-A', roles='RdApplicant')
        id_calls = []; pol_calls = []
        ctx_a = AccessContext(
            rd_a,
            lambda p: id_calls.append(p.account) or True,
            lambda p, k, r: pol_calls.append(k) or grants.get(k),
        )
        with knowledge_scope(ctx_a):
            docs = catalog.documents(['Wi-Fi'])
        self.assertEqual({d['title'] for d in docs}, {'shared-doc', 'rda-doc'})
        # Entry + exit fence = 2 identity checks total (not 2*N), 1 policy per unique doc = 4
        self.assertEqual(len(id_calls), 2)
        self.assertEqual(len(pol_calls), 4)

        # 2. Mid-scan subject revocation must fail closed before returning any doc
        active = [True]
        def revoke_on_second(p, k, r):
            if len(pol_calls) >= 5: active[0] = False
            pol_calls.append(k)
            return grants.get(k)
        ctx_rev = AccessContext(rd_a, lambda p: active[0], revoke_on_second)
        with knowledge_scope(ctx_rev), self.assertRaisesRegex(AccessDenied, 'KM_SUBJECT_REVOKED'):
            catalog.documents(['Wi-Fi'])

        # 3. Authority outage mid-scan remains fail-closed (never empty list)
        def outage(p, k, r):
            raise AccessDenied('KM_SOURCE_AUTHORITY_UNAVAILABLE')
        ctx_err = AccessContext(rd_a, lambda p: True, outage)
        with knowledge_scope(ctx_err), self.assertRaisesRegex(AccessDenied, 'KM_SOURCE_AUTHORITY_UNAVAILABLE'):
            catalog.documents(['Wi-Fi'])

        # 4. Different account (RD-B) sees only shared + RD-B, never RD-A or CSIT internal
        rd_b = subject('RD-B', roles='RdApplicant')
        ctx_b = AccessContext(rd_b, lambda p: True, lambda p, k, r: grants.get(k))
        with knowledge_scope(ctx_b):
            docs_b = catalog.documents(['Wi-Fi'])
        self.assertEqual({d['title'] for d in docs_b}, {'shared-doc', 'rdb-doc'})

    def test_central_verified_token_is_single_shot_and_principal_and_base_bound(self):
        from src.knowledge_access import _central_verified, consume_central_verified
        p1 = subject('RD-A'); p2 = subject('RD-B')
        tok = _central_verified.set(('https://csit.example.test', p1))
        try:
            # Wrong base or wrong principal must NEVER consume or match
            self.assertFalse(consume_central_verified('https://other.example.test', p1))
            self.assertFalse(consume_central_verified('https://csit.example.test', p2))
            # Exact match succeeds once, then immediately consumed (single-shot)
            self.assertTrue(consume_central_verified('https://csit.example.test', p1))
            self.assertFalse(consume_central_verified('https://csit.example.test', p1))
        finally:
            _central_verified.reset(tok)

    def test_egress_verified_is_single_shot_context_bound_and_never_skips_failover_retry(self):
        import os
        from unittest.mock import Mock
        from src.web_api.openai_compatible_client import OpenAICompatibleClient, rag_budget
        calls_1 = []; calls_2 = []
        ctx1 = AccessContext(subject('RD-A'), lambda p: calls_1.append(1) or True, lambda *a: None)
        ctx2 = AccessContext(subject('RD-B'), lambda p: calls_2.append(1) or True, lambda *a: None)
        resp = Mock(); resp.json.return_value = {'choices': [{'message': {'content': 'ok'}}]}
        budget = RagBudget()
        with patch.dict(os.environ, {'P2_TEST_KEY': 'synthetic'}), patch('requests.post', return_value=resp), rag_budget(budget):
            client = OpenAICompatibleClient('approved', 'https://model.example.test/v1', api_key_env='P2_TEST_KEY')
            with knowledge_scope(ctx1), ctx1.egress_verified():
                # 1st chat consumes the single-shot token (0 extra revalidate)
                client.chat([])
                self.assertEqual(len(calls_1), 0)
                # 2nd chat inside same block (e.g., retry/failover) MUST revalidate freshly!
                client.chat([])
                self.assertEqual(len(calls_1), 1)
            # Outside egress_verified, chat ALWAYS revalidates freshly
            budget2 = RagBudget()
            with rag_budget(budget2), knowledge_scope(ctx1):
                client.chat([])
                self.assertEqual(len(calls_1), 2)
            # Token bound to ctx1 never applies to ctx2
            budget3 = RagBudget()
            with rag_budget(budget3), knowledge_scope(ctx2), ctx1.egress_verified():
                client.chat([])
                self.assertEqual(len(calls_2), 1)

    def test_cached_result_revalidation_and_task_save_preserve_all_revocation_and_generation_gates(self):
        from dataclasses import asdict
        from src.zone_pages.agent import TaskStore
        from src.csit_access import ResourceRef
        from tests.knowledge_access import test_phase4_rag as fixtures
        ref = ResourceRef('33333333-3333-4333-8333-333333333333', 1, 'VendorFile', '33333333-3333-4333-8333-333333333333')
        state = {'active': True, 'gen': 'pv1', 'allows': True}
        id_calls = []; pol_calls = []
        p = subject('RD-A')
        def make_ctx(who=p):
            c = AccessContext(
                who,
                lambda w: id_calls.append(w.account) or state['active'],
                lambda w, k, r: pol_calls.append(k) or ResourceGrant(k, r, 'department', 'RD-A', state['allows'], state['allows'], True, state['gen']),
            )
            c.register('col:v1', 'v1', ref)
            return c
        store = TaskStore(fixtures.Redis())
        owner = {'user_id': 'u1'}
        # Save in request 1 (single fenced pass instead of double)
        with knowledge_scope(make_ctx()):
            store.save('t1', {'task_id': 't1', 'owner': owner, 'answer_main': 'ok', '_authority_sources': [('col:v1', 'v1')]})
        self.assertEqual(len(id_calls), 2)
        self.assertEqual(len(pol_calls), 1)

        # Load in request 2 (fresh, zero cross-request cache!)
        id_calls.clear(); pol_calls.clear()
        with knowledge_scope(make_ctx()):
            loaded = store.get('t1', owner=owner)
            self.assertEqual(loaded['answer_main'], 'ok')
        self.assertEqual(len(id_calls), 2)
        self.assertEqual(len(pol_calls), 1)

        # Different account owner gets None
        with knowledge_scope(make_ctx()):
            self.assertIsNone(store.get('t1', owner={'user_id': 'u2'}))

        # Stale session version rejected
        stale_p = replace(p, security_version=p.security_version + 1)
        with knowledge_scope(make_ctx(stale_p)), self.assertRaisesRegex(AccessDenied, 'KM_CACHED_AUTHORITY_STALE'):
            store.get('t1', owner=owner)

        # Source generation changed rejected
        state['gen'] = 'pv2'
        with knowledge_scope(make_ctx()), self.assertRaisesRegex(AccessDenied, 'KM_CACHED_SOURCE_GENERATION_STALE'):
            store.get('t1', owner=owner)
        state['gen'] = 'pv1'

        # Source revoked rejected
        state['allows'] = False
        with knowledge_scope(make_ctx()), self.assertRaisesRegex(AccessDenied, 'KM_SOURCE_ACCESS_DENIED'):
            store.get('t1', owner=owner)
        state['allows'] = True

        # Subject disabled rejected
        state['active'] = False
        with knowledge_scope(make_ctx()), self.assertRaisesRegex(AccessDenied, 'KM_SUBJECT_REVOKED'):
            store.get('t1', owner=owner)

    def test_zero_model_agent_request_reduces_redundant_acl_calls_while_keeping_all_boundaries(self):
        from src.zone_pages.agent import ZoneAgent, TaskStore
        from tests.knowledge_access import test_phase4_rag as fixtures
        catalog, grants, refs = self._catalog_fixture()
        id_calls = []; pol_calls = []
        p = subject('RD-A', roles='RdApplicant')
        ctx = AccessContext(
            p,
            lambda w: id_calls.append(1) or True,
            lambda w, k, r: pol_calls.append(k) or grants.get(k),
        )
        # Stub model (0 real LLM network calls) returns valid cited answer
        agent = ZoneAgent(catalog, lambda msgs: 'Shared tech spec 42 dBm。[S1]')
        store = TaskStore(fixtures.Redis())
        with knowledge_scope(ctx), measurements():
            res = agent.answer(
                task_id='p2-zero-llm', zone_label='WiFi 知識專區', zone_names=['Wi-Fi'],
                question='Shared tech spec 是多少？', history=[], owner={'user_id': 'u1'},
                file_records={}, emit=lambda _: None,
            )
            store.save('p2-zero-llm', res)
        self.assertEqual(res['grounding']['status'], 'source_referenced')
        self.assertTrue(res['citations'])
        # Previously: documents (8 id + 8 pol) + search line 248 (2 id + 2 pol) + search line 319 + tool post +
        # agent:984 + agent:1090/1092 + agent:1145/1146 + save (2 passes) = ~24+ id & ~22+ pol for 2 visible + 2 denied docs.
        # Now with every boundary preserved: <= 12 identity checks & <= 14 policy checks!
        self.assertLessEqual(len(id_calls), 12)
        self.assertLessEqual(len(pol_calls), 14)


class AdaptiveRagStep2Tests(unittest.TestCase):
    def test_reasoning_effort_routing_switch_and_multiturn_complexity(self):
        import os
        from unittest.mock import Mock
        from src.zone_pages.planning import select_reasoning_effort, response_strategy
        from src.web_api.openai_compatible_client import OpenAICompatibleClient, reasoning_effort
        # Simple general & simple 2-source doc lookup -> none
        self.assertEqual(select_reasoning_effort({'numeric': False, 'graph': False}, response_strategy('RSRP 與 SINR 是什麼？'), passages=[]), 'none')
        self.assertEqual(select_reasoning_effort({'numeric': False, 'graph': False}, response_strategy('為什麼 WiFi 訊號正常但傳輸慢？'), passages=[{}, {}]), 'none')
        # Complex engineering, multi-source, threshold, repair, complex multi-turn -> low
        self.assertEqual(select_reasoning_effort({'numeric': True, 'graph': False}, response_strategy('比較兩產品並提供改善建議'), passages=[{}, {}, {}], product_analysis=True), 'low')
        self.assertEqual(select_reasoning_effort({'numeric': False, 'graph': False}, response_strategy('那未達標的產品還差多少？只改善 TRP 能保證嗎？'), passages=[{}, {}], has_history=True, intent='threshold', question='那未達標的產品還差多少？只改善 TRP 能保證嗎？'), 'low')
        self.assertEqual(select_reasoning_effort({}, {'mode': 'analysis', 'formula_detail': False}, repair=True), 'low')
        # Disable switch falls back to None (no reasoning_effort sent)
        with patch.dict(os.environ, {'KM_ADAPTIVE_REASONING_EFFORT': '0'}):
            self.assertIsNone(select_reasoning_effort({'numeric': True}, {'mode': 'analysis', 'formula_detail': False}, product_analysis=True))
        # OpenAICompatibleClient applies adaptive effort on primary only, never overriding backup/explicit extra_payload
        captured = []
        resp = Mock(); resp.json.return_value = {'choices': [{'message': {'content': 'ok'}}]}
        def fake_post(url, headers, json, timeout):
            captured.append(dict(json)); return resp
        with patch.dict(os.environ, {'ADAPTIVE_KEY': 'k'}), patch('requests.post', side_effect=fake_post):
            primary = OpenAICompatibleClient('gpt-5.6-luna', 'https://sub2api.example.test/v1', api_key_env='ADAPTIVE_KEY', provider='sub2api')
            backup = OpenAICompatibleClient('gpt-oss-120b', 'https://modaone.example.test/v1', api_key_env='ADAPTIVE_KEY', extra_payload={'reasoning_effort': 'low'}, provider='modaone')
            with reasoning_effort('none'):
                primary.chat([])
                backup.chat([])
            primary.chat([])  # outside context -> no reasoning_effort injected
        self.assertEqual(captured[0].get('reasoning_effort'), 'none')
        self.assertEqual(captured[1].get('reasoning_effort'), 'low')
        self.assertNotIn('reasoning_effort', captured[2])

    def test_public_general_query_isolates_missing_mention_enterprise_passages_and_keeps_valid_guides(self):
        from src.zone_pages.agent import _has_applicable_public_evidence
        plan = query_plan('RSRP、RSRQ、SINR 分別代表什麼？三者與訊號品質及吞吐量有什麼關係？', current_zone='mobile')
        self.assertEqual(len(plan['queries']), 1)
        negative_only = [{'content': 'DEV-A100 模擬表。\n若 SINR、RSRP、RSRQ 缺值，應標示未量測，不可推算。'}]
        self.assertFalse(_has_applicable_public_evidence('RSRP、RSRQ、SINR 分別代表什麼？', negative_only))
        affirmative_guide = [{'content': 'Wi-Fi 7 Multi-Link Operation (MLO) 支援 STR 與 NSTR 雙鏈路模式。'}]
        self.assertTrue(_has_applicable_public_evidence('WiFi 7 MLO 有哪些運作模式？', affirmative_guide))

    def test_pdf_table_header_unit_binding_is_exact_and_never_guesses_missing_units(self):
        from src.zone_pages.agent import citation_check
        pdf_table = (
            '數值與單位\n\n'
            ' 模擬產     頻                  TRP     TRS     DL       UL       DL 門檻\n'
            '                頻寬                                                     結果\n'
            ' 品       段                  (dBm)   (dBm)   (Mbps)   (Mbps)   (Mbps)\n\n'
            ' DEV-           100         23.5    -98.2   850      120\n'
            '         n78                                                  700      PASS\n'
            ' A100           MHz         dBm     dBm     Mbps     Mbps\n'
        )
        pipe_table = '欄位 | DL (Mbps) | DL 門檻 (Mbps)\nDEV-A100 | 850 | 700\n'
        p_pdf = [{'content': pdf_table}]
        p_pipe = [{'content': pipe_table}]
        self.assertEqual(citation_check('DEV-A100 DL 850 Mbps，UL 120 Mbps，TRP 23.5 dBm，TRS -98.2 dBm。[S1]', p_pdf)['flagged'], [])
        self.assertEqual(citation_check('DL 門檻為 700 Mbps。[S1]', p_pipe)['flagged'], [])
        # Wrong value, wrong unit, wrong column, unstated header unit MUST remain flagged
        for bad in ('DL 999 Mbps。[S1]', 'DL 850 dBm。[S1]', '頻寬 100 dBm。[S1]', '頻寬 100 GHz。[S1]'):
            self.assertTrue(citation_check(bad, p_pdf)['flagged'], bad)
