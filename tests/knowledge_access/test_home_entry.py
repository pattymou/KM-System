"""首頁薄介接檢查；全部為離線 fixtures，不連身分、來源或模型服務。"""
import asyncio
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch, Mock
from fastapi import Response, HTTPException
from starlette.requests import Request
from src.csit_integration_v1.zones import ZONE_BY_ID, UNCLASSIFIED, search_names
from src.web_api import knowledge_browse as browse, zone_routes as zones, llm_profiles as profiles
from src.knowledge_access import AccessDenied


class HomeEntry(TestCase):
    def test_hub_reuses_complete_known_source_scope(self):
        key, label, names = zones._zone('hub')
        self.assertEqual(key, 'hub')
        self.assertIn('全專區', label)
        self.assertEqual(set(names), {n for z in ZONE_BY_ID for n in search_names(z)} | {UNCLASSIFIED[1]})
        self.assertEqual(zones._zone('csit')[0], 'verification')
        with self.assertRaises(HTTPException): zones._zone('arbitrary')

    def test_global_model_policy_cannot_bypass_zone_restrictions(self):
        registry = profiles.Registry([], env={})
        blocked = profiles.Profile(id='fixture', label='fixture', source='auto', blocked_zones=('verification',))
        narrow = profiles.Profile(id='fixture', label='fixture', source='auto', allowed_zones=('hub',))
        for model in [blocked, narrow]:
            self.assertEqual(registry.why_not(model, 'hub', 'zone_answer')[1], 'zone_blocked')
        self.assertIsNone(registry.why_not(narrow, 'hub', 'keeper'))
        self.assertIsNone(registry.why_not(blocked, 'wifi', 'zone_answer'))
        broad = profiles.Profile(id='broad', label='fixture', source='auto', allowed_zones=tuple(ZONE_BY_ID)+('hub',))
        self.assertIsNone(registry.why_not(broad, 'hub', 'zone_answer'))
        self.assertIsNone(registry.why_not(profiles.AUTO_PROFILE, 'hub', 'zone_answer'))

    def test_latest_dates_are_ordered_without_counts_or_historical_rows(self):
        docs=[{'revision_id':str(i),'title':str(i),'_zone_id':'verification','document_date':date,'analysis_eligible':eligible} for i,(date,eligible) in enumerate([('',True),('2026-12-01',True),('2026-12-07T12:00:00Z',True),('2026-12-09',False),('invalid-date',True)])]
        values=browse._latest_updates(docs,10)
        self.assertEqual([v['revision_id'] for v in values],['2','1','0','4'])
        self.assertEqual(values[0]['zone'],'csit')
        self.assertNotIn('_zone_id',values[0])
        self.assertIsNone(values[-1]['updated_at'])
        self.assertEqual(len(browse._latest_updates(docs,1)),1)

    def test_updates_uses_authorized_projection_without_overview_or_facets(self):
        @contextmanager
        def readable(*args):
            self.assertEqual(args,({'sub':'fixture','instance_id':'test'},'all','csit_report',False))
            yield [{'revision_id':'fixture','title':'fixture','document_date':'2026-12-07','_zone_id':'verification'}],{'csit':{'status':'ok'}},[]
        request=Request({'type':'http','method':'GET','scheme':'https','path':'/api/knowledge/updates','query_string':b'limit=10&source_group=csit_report','headers':[]})
        response=Response()
        with patch.object(browse,'_identity',return_value={'sub':'fixture','instance_id':'test'}),patch.object(browse,'_readable',readable),patch.object(browse,'_overview',side_effect=AssertionError('unnecessary counts')),patch.object(browse,'facets',side_effect=AssertionError('unnecessary facets')),patch.object(browse,'_save_catalog_snapshot') as snapshot:
            result=asyncio.run(browse.updates(request,response,'csit_report',10))
        self.assertEqual(result['instance_id'],'test')
        self.assertEqual(len(result['items']),1)
        self.assertNotIn('overview',result)
        self.assertNotIn('facets',result)
        self.assertEqual(response.headers['cache-control'],'private, no-store')
        self.assertEqual(snapshot.call_args.args[2],'/api/knowledge/updates?limit=10&source_group=csit_report')

    def test_source_failure_is_not_empty_success(self):
        @contextmanager
        def unavailable(*args):
            raise AccessDenied('KM_SOURCE_AUTHORITY_UNAVAILABLE')
            yield
        with patch.object(browse,'_identity',return_value={}),patch.object(browse,'_readable',unavailable):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(browse.updates(Mock(),Response(),'',10))
        self.assertEqual(error.exception.status_code,403)
        self.assertEqual(error.exception.detail,'KM_SOURCE_AUTHORITY_UNAVAILABLE')

    def test_hub_submit_keeps_existing_engine_model_and_attachment_owner(self):
        identity={'sub':'fixture','instance_id':'test'}
        record={'sha256':'fixture'}
        store=Mock();store.get.return_value=record
        body=zones.AgentBody(question='fixture question',file_ids=['1111111111111111'])
        request=SimpleNamespace(state=SimpleNamespace(km_identity=identity))
        registry=Mock();registry.complete_for.return_value=(None,None)
        with patch('src.web_api.wifi8_routes._user_file_store',return_value=store),patch.object(profiles,'get_registry',return_value=registry),patch.object(zones,'_redis',return_value=Mock()),patch.object(zones.progress,'register'),patch.object(zones._pool,'submit') as submit:
            result=asyncio.run(zones.zone_ask('hub',body,request))
        self.assertEqual(result['status'],'submitted')
        registry.complete_for.assert_called_once_with(None,'hub','zone_answer',owner='fixture')
        store.get.assert_called_once_with({'user_id':'fixture','instance_id':'test'},body.file_ids[0])
        self.assertIs(submit.call_args.args[1],zones._run)
        self.assertIs(submit.call_args.args[5],body)

    def test_hub_expired_or_other_owner_attachment_never_submits(self):
        request=SimpleNamespace(state=SimpleNamespace(km_identity={'sub':'fixture','instance_id':'test'}))
        body=zones.AgentBody(question='fixture',file_ids=['1111111111111111'])
        store=Mock();store.get.return_value=None
        with patch('src.web_api.wifi8_routes._user_file_store',return_value=store),patch.object(zones._pool,'submit') as submit:
            with self.assertRaises(HTTPException) as error:
                asyncio.run(zones.zone_ask('hub',body,request))
        self.assertEqual(error.exception.status_code,409)
        submit.assert_not_called()
