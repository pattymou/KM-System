"""導引只依中央專區准入；來源API、RAG與資料ACL不受改動。"""
import asyncio
import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch, Mock
from fastapi import HTTPException
from src.web_api import keeper_routes as keeper, llm_profiles, knowledge_browse
from src.knowledge_access import AccessDenied


class KeeperRestore(TestCase):
    def route(self,q='WiFi 技術差異',allowed=('wifi',),external=False,failure=False,revoke_after=False):
        checks=[]
        def verify():
            checks.append(True)
            if failure or (revoke_after and len(checks)>2): raise AccessDenied('KM_SUBJECT_REVOKED')
        context=SimpleNamespace(permissions=SimpleNamespace(zones=allowed,external=external),revalidate=verify)
        complete=lambda messages:json.dumps({'intent':'route','zones':[{'id':'wifi'}]})
        registry=Mock();registry.complete_for.return_value=(complete,SimpleNamespace(id='fixture',label='合成模型'))
        request=SimpleNamespace(state=SimpleNamespace(km_identity={'sub':'fixture-owner','instance_id':'test'}))
        with patch.object(keeper,'_allow',return_value=True),patch.object(llm_profiles,'get_registry',return_value=registry),patch('src.knowledge_access.source_context',return_value=context),patch.object(knowledge_browse,'_readable',side_effect=AssertionError('navigation must not inspect documents')):
            return asyncio.run(keeper.keeper_route(keeper.RouteBody(question=q,stats={'wifi':{'week':999}}),request))

    def test_no_readable_documents_still_routes_to_admitted_zone(self):
        out=self.route();self.assertEqual([z['id'] for z in out['zones']],['wifi'])
        self.assertEqual(out['authorized_zones'],['wifi']);self.assertIsNone(out['clarify'])

    def test_denied_zone_never_replaced_with_admitted_unrelated_zone(self):
        out=self.route('測試環境如何建置',('wifi',))
        self.assertEqual(out['intent'],'denied');self.assertEqual(out['zones'],[])

    def test_no_admission_returns_no_target(self):
        out=self.route(allowed=());self.assertEqual(out['zones'],[]);self.assertEqual(out['authorized_zones'],[])

    def test_authority_failure_and_revocation_reject_response(self):
        for opts in ({'failure':True},{'revoke_after':True}):
            with self.subTest(opts=opts),self.assertRaises(HTTPException) as caught:self.route(**opts)
            self.assertEqual(caught.exception.status_code,403)

    def test_external_no_reservations_but_safe_live_status(self):
        out=self.route('設備明天下午是否被預約',('equipment',),True)
        self.assertEqual(out['intent'],'denied');self.assertEqual(out['zones'],[])
        out=self.route('設備保管人是誰',('equipment',),True)
        self.assertEqual([z['id'] for z in out['zones']],['equipment'])

    def test_live_navigation_has_no_document_index_dependency(self):
        out=self.route('設備明天下午是否被預約',('equipment',))
        self.assertEqual(out['capability']['status'],'unavailable')
        self.assertFalse(out['decision_trace']['entity_lookup_used'])
        self.assertIn('目的專區仍會驗證',out['source_note'])
