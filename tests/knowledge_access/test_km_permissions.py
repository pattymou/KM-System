"""Focused capability checks using existing authority fixtures, not real login acceptance."""
import json
import os
import tempfile
import unittest
import uuid
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
from fastapi import FastAPI, Request, WebSocket
from fastapi.testclient import TestClient
from src.knowledge_access import AccessContext, AccessDenied, ResourceGrant, knowledge_scope, revalidate_result
from src.km_permissions import Permissions, PermissionDenied, ALL_ZONES, RD_ZONES
from src.csit_access import ResourceRef
from src.web_api.instance_auth_routes import InstanceAuthMiddleware, router, equipment_router
from src import km_control as control
from tests.knowledge_access.test_authority import subject, policy, fixture_context


class CapabilityTests(unittest.TestCase):
    def test_authoritative_class_and_admin_separation(self):
        p=Permissions.verified(subject(roles='CsitStaff Admin'),{'role':'user'})
        self.assertEqual(p.zones,ALL_ZONES)
        self.assertFalse(p.public()['maintenance'])
        for roles in ['', 'CsitStaff RdApplicant']:
            with self.assertRaises(AccessDenied):subject(roles=roles)
        rd=Permissions.verified(subject(),{'role':'admin'})
        self.assertFalse(rd.public()['maintenance'])

    def test_rd_seven_entries_and_forbidden_direct_paths(self):
        p=Permissions(True,'user');self.assertEqual(len(p.zones)+1,7)
        for zone in RD_ZONES:p.page('/wifi8/' if zone=='wifi' else f'/zones/{zone}/')
        for path in ['/zones/lab/','/zones/admin/index.html','/zones/integrations/','/hub/#documents','/chat.html','/control-admin.html','/zones/%6cab/','/zones/../lab/']:
            with self.subTest(path=path),self.assertRaises(AccessDenied):p.page(path)
        for path in ['/api/zones/lab/overview','/api/legacy/search','/api/csit/records/x','/api/zones/hub/agent','/api/export/pdf','/api/zones/equipment/documents','/api/knowledge/catalog','/api/llm/profiles']:
            with self.subTest(path=path),self.assertRaises(AccessDenied):p.http(path)
        with self.assertRaises(PermissionDenied) as exc:p.http('/api/zones/cert/overview')
        self.assertEqual(exc.exception.status_code,503)
        p.http('/api/knowledge/catalog','zone=wifi')
        with self.assertRaises(AccessDenied):p.http('/api/knowledge/catalog','zone=wifi&zone=lab')

    def test_existing_import_and_sidecar_capabilities_are_not_replaced(self):
        internal=Permissions(False,'user');rd=Permissions(True,'user')
        for path in ['/api/dev-upload/config','/api/wifi8/packages']:
            internal.http(path,method='POST')  # Native capability/importer guard still applies.
            with self.assertRaises(AccessDenied):rd.http(path,method='POST')

    def test_department_reports_and_cases_no_grant_bypass(self):
        for kind in ['TestReport','VerificationApplicationAttachment']:
            for department,allowed in [('RD-A',True),('RD-B',False)]:
                who=subject(department);ref=ResourceRef(str(uuid.uuid4()),1,kind,str(uuid.uuid4()))
                value=policy(ref,approvedGrants={'sharedTechnicalApproved':False,'departments':['RD-B'],'accounts':[who.account]})
                c,client=fixture_context(who,{(ref.document_id,1,kind):value});self.addCleanup(client.close)
                c=replace(c,permissions=Permissions(True,'admin'));c.register('s','v1',ref)
                # Preserve the verified fixture resolver's original reference registry.
                c.references['s','v1']=ref
                if allowed:c.require('s','v1')
                else:
                    with self.subTest(kind=kind),self.assertRaises(AccessDenied):c.require('s','v1')

    def test_shared_documents_require_approved_acl_and_allowed_zone(self):
        ref=ResourceRef(str(uuid.uuid4()),1,'DocumentLibraryFile',str(uuid.uuid4()))
        for zones,scope,approved,allowed in [(('wifi',),'SharedTechnical',True,True),(('lab',),'SharedTechnical',True,False),(('wifi','lab'),'SharedTechnical',True,False),((),'SharedTechnical',True,False),(('wifi',),'CsitInternal',False,False),(('wifi',),'SharedTechnical',False,False)]:
            value=policy(ref,accessScope=scope,approvedGrants={'sharedTechnicalApproved':approved,'departments':[],'accounts':[]})
            c,client=fixture_context(subject(),{(ref.document_id,1,ref.source_type):value});self.addCleanup(client.close)
            c=replace(c,permissions=Permissions(True,'user'),resolve_zones=lambda *args:zones);c.register('s','v1',ref)
            if allowed:c.require('s','v1')
            else:
                with self.subTest(zones=zones,scope=scope),self.assertRaises(AccessDenied):c.require('s','v1')

    def test_equipment_sources_never_enter_rd_rag(self):
        for kind in ['EquipmentAttachment','VendorFile']:
            ref=ResourceRef(str(uuid.uuid4()),1,kind,str(uuid.uuid4()));value=policy(ref)
            c,client=fixture_context(subject(),{(ref.document_id,1,kind):value});self.addCleanup(client.close)
            c=replace(c,permissions=Permissions(True,'user'));c.register('s','v1',ref)
            with self.assertRaises(AccessDenied):c.require('s','v1')

    def test_cache_requires_current_capability_stamp(self):
        c=AccessContext(subject(),lambda _:True,lambda *a:None,permissions=Permissions(True,'user'))
        with knowledge_scope(c),self.assertRaisesRegex(AccessDenied,'KM_CACHED_SCOPE_STALE'):revalidate_result({'_km_permissions':Permissions(False,'user').stamp})

    def test_home_sources_only_permitted_zones_and_external_packages_deny(self):
        from src.web_api import knowledge_browse as browse
        c=AccessContext(subject(),lambda _:True,lambda *a:None,permissions=Permissions(True,'user'))
        with knowledge_scope(c),patch.object(browse,'_csit_documents',return_value=[]) as docs:
            with browse._readable({},'all','',scoped_navigation=True) as (_,status,names):
                self.assertNotIn('實驗室管理專區',names);self.assertNotIn('設備儀器專區',names)
                self.assertEqual(status['external']['status'],'denied')
            with self.assertRaises(AccessDenied):
                with browse._readable({},'all',''):pass

    def test_keeper_never_recommends_hidden_zones_or_tools(self):
        from tests.knowledge_access.test_keeper_restore import KeeperRestore
        context=AccessContext(subject(),lambda _:True,lambda *a:None,permissions=Permissions(True,'user'))
        with knowledge_scope(context):
            value=KeeperRestore().route('測試環境如何建置',('wifi',),True)
        self.assertNotIn('lab',value['authorized_zones']);self.assertEqual(value['zones'],[])
        self.assertNotIn('lab',[z['id'] for z in value['all_zones']])
        self.assertIn('equipment',value['authorized_zones'])

    def test_numeric_and_graph_sources_use_same_department_gate(self):
        from src.knowledge_sources import numeric_scope, require_reference
        refs=[ResourceRef(str(uuid.uuid4()),1,'TestReport') for _ in range(2)]
        policies={(r.document_id,1,r.source_type):policy(r,owningDepartment=department) for r,department in zip(refs,['RD-A','RD-B'])}
        context,client=fixture_context(subject(),policies);self.addCleanup(client.close)
        context=replace(context,permissions=Permissions(True,'user'))
        conn=SimpleNamespace(execute=lambda *a:SimpleNamespace(fetchall=lambda:[('run-a',refs[0].document_id,None,1),('run-b',refs[1].document_id,None,1)]))
        with knowledge_scope(context):
            sql,params=numeric_scope(conn,'SELECT * FROM km_test.test_run',{})
            self.assertEqual(params['_km_allowed_runs'],['run-a']);self.assertIn('_km_scoped_test_run',sql)
            with self.assertRaises(AccessDenied):require_reference(refs[1])

    def test_metadata_zone_resolver_handles_graph_reference_and_mixed_zones(self):
        from src.zone_pages.catalog import ZoneCatalog
        ref=ResourceRef(str(uuid.uuid4()),1,'DocumentLibraryFile',str(uuid.uuid4()))
        point=lambda zone:SimpleNamespace(payload={'document_id':ref.document_id,'document_version':1,'source_entity_id':ref.source_entity_id,'source_type':ref.source_type,'topic_zone':zone})
        cat=ZoneCatalog(None,None,sources=[('fixture',None,'content',[])])
        with patch.object(cat,'_points',return_value=[point('WiFi 知識專區')]):self.assertEqual(cat.source_zones('CSIT:key',ref),('wifi',))
        with patch.object(cat,'_points',return_value=[point('WiFi 知識專區'),point('實驗室管理專區')]):self.assertEqual(cat.source_zones('cache:key',ref),('lab','wifi'))

    def test_legacy_control_grants_never_create_central_entitlement(self):
        import time
        with tempfile.TemporaryDirectory() as tmp:
            registry=control.ControlRegistry('sqlite:///'+tmp+'/control.db')
            uid=str(uuid.uuid4());now=int(time.time())
            with registry._connection() as conn:conn.execute('INSERT INTO km_users VALUES(?,?,?,?,?,?,?,?)',(uid,'fixture','not-a-login-password','active',False,1,now,now))
            with self.assertRaises(control.ControlAuthorizationError):registry.validate_entry_claims(uid,'test','user',1)
            registry.grant(uid,uid,'test','user');epoch=registry.get_user(uid).session_epoch
            with self.assertRaises(control.ControlAuthorizationError):registry.validate_entry_claims(uid,'test','user',epoch)
            with self.assertRaises(control.ControlAuthorizationError):registry.validate_entry_claims(uid,'da40','user',1)
            registry.revoke_grant(uid,uid,'test')
            with self.assertRaises(control.ControlAuthorizationError):registry.validate_entry_claims(uid,'test','user',1)
            registry.grant(uid,uid,'test','user');registry.set_user_status(uid,uid,'disabled')
            with self.assertRaises(control.ControlAuthorizationError):registry.validate_entry_claims(uid,'test','user',1)


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.context=AccessContext(subject(),lambda _:True,lambda *a:None,permissions=Permissions(True,'user'))
        self.env=patch.dict(os.environ,{'KM_INSTANCE_ID':'test','KM_CONTROL_PUBLIC_ORIGIN':'https://km.example.test:3030'});self.env.start();self.addCleanup(self.env.stop)
        app=FastAPI();app.include_router(router)
        @app.get('/api/zones/{zone}/overview')
        async def overview(zone:str):return {'zone':zone}
        @app.websocket('/api/zones/{zone}/agent/ws')
        async def ws(websocket:WebSocket,zone:str):
            await websocket.accept();await websocket.send_json({'zone':zone});await websocket.close()
        app.add_middleware(InstanceAuthMiddleware)
        self.client=TestClient(app)
        self.claims=patch('src.web_api.instance_auth_routes.verify_entry_session',return_value={'sub':'fixture','instance_id':'test','role':'user','epoch':1});self.claims.start();self.addCleanup(self.claims.stop)
        self.registry=patch('src.web_api.instance_auth_routes.ControlRegistry.from_environment');self.registry.start();self.addCleanup(self.registry.stop)
        self.source=patch('src.knowledge_access.source_context',side_effect=lambda *a:self.context);self.source.start();self.addCleanup(self.source.stop)

    def test_me_and_original_url_checks_both_instances(self):
        for instance in ['da40','test']:
            with patch.dict(os.environ,{'KM_INSTANCE_ID':instance}):
                self.assertEqual(self.client.get('/api/auth/me').json()['permissions']['user_class'],'external_rd')
                self.assertEqual(self.client.get('/api/auth/me',headers={'x-km-original-uri':'/zones/lab/'}).status_code,403)
                self.assertEqual(self.client.get('/api/auth/me',headers={'x-km-original-uri':'/api/export/pdf'}).status_code,403)
                self.assertEqual(self.client.get('/api/auth/me',headers={'x-km-original-uri':'/zones/mobile/'}).status_code,200)
        self.assertEqual(self.client.get('/api/zones/lab/overview').status_code,403)
        self.assertEqual(self.client.get('/api/wifi8/overview').json()['zone'],'wifi')

    def test_equipment_projection_has_only_allowed_fields(self):
        from src.web_api.instance_auth_routes import EquipmentStatusView
        view=EquipmentStatusView(equipment_id='fixture',name='fixture instrument',current_user='PRIVATE',reservations=['PRIVATE'],maintenance='PRIVATE')
        self.assertEqual(set(view.model_dump()),{'equipment_id','name','model','in_use','custodian','checked_at','borrowed_until'})
        self.assertIsNone(view.in_use)

    def test_equipment_endpoint_returns_no_internal_data_on_authority_gap(self):
        with patch('src.csit_access.authority_client') as authority:
            authority.return_value.equipment_status.side_effect=AccessDenied('KM_SOURCE_AUTHORITY_UNAVAILABLE')
            r=self.client.get('/api/equipment/status?query=fixture')
        self.assertEqual(r.status_code,503)
        self.assertEqual(set(r.json()),{'detail'});self.assertIn('無法確認',r.json()['detail'])

    def test_equipment_endpoint_uses_context_and_rejects_frontend_subject(self):
        from datetime import datetime, timezone
        with patch('src.csit_access.authority_client') as authority:
            authority.return_value.equipment_status.return_value=dict(equipmentId='EQ-1',equipmentName='Fixture',
                model=None,isInUse=True,custodian='Fixture keeper',checkedAtUtc=datetime.now(timezone.utc).isoformat())
            response=self.client.get('/api/equipment/status?query=EQ-1')
            self.assertEqual(response.status_code,200)
            self.assertEqual(set(response.json()['items'][0]),{'equipment_id','name','model','in_use','custodian','checked_at'})
            authority.return_value.equipment_status.assert_called_once_with(self.context.principal,'EQ-1')
            self.assertEqual(self.client.get('/api/equipment/status?query=EQ-1&subject=other').status_code,422)

    def test_no_grant_disabled_anonymous_and_revoked(self):
        with patch('src.web_api.instance_auth_routes.verify_entry_session',side_effect=control.ControlAuthenticationError('invalid')):self.assertEqual(self.client.get('/api/auth/me').status_code,401)
        with patch('src.web_api.instance_auth_routes.ControlRegistry.from_environment') as r:
            for reason in ['disabled','grant revoked']:
                r.return_value.validate_entry_claims.side_effect=control.ControlAuthorizationError(reason)
                self.assertEqual(self.client.get('/api/auth/me').status_code,403)
        with patch('src.web_api.instance_auth_routes.ControlRegistry.from_environment') as r:
            r.return_value.validate_entry_claims.side_effect=control.ControlAuthorityUnavailable('synthetic authority outage')
            self.assertEqual(self.client.get('/api/auth/me').status_code,503)
        self.context=replace(self.context,verify_subject=lambda _:False)
        self.assertEqual(self.client.get('/api/auth/me').status_code,403)

    def test_internal_all_zones_without_admin_promotion(self):
        self.context=replace(self.context,principal=subject(roles='CsitStaff Admin'),permissions=Permissions(False,'user'))
        self.assertEqual(len(self.client.get('/api/auth/me').json()['permissions']['zones']),9)
        for z in ALL_ZONES:self.assertEqual(self.client.get(f'/api/zones/{z}/overview').status_code,200)
        self.assertEqual(self.client.get('/api/admin/stats').status_code,403)

    def test_permitted_websocket_keeps_current_source_context(self):
        with self.client.websocket_connect('/api/zones/wifi/agent/ws',headers={'origin':'https://km.example.test:3030'}) as ws:
            self.assertEqual(ws.receive_json(),{'zone':'wifi'})

    def test_websocket_legacy_and_foreign_origins_deny_before_accept(self):
        from starlette.websockets import WebSocketDisconnect
        for url,origin in [('/ws','https://km.example.test:3030'),('/api/zones/lab/agent/ws','https://km.example.test:3030'),('/api/zones/wifi/agent/ws','https://foreign.example.test')]:
            with self.subTest(url=url),self.assertRaises(WebSocketDisconnect):
                with self.client.websocket_connect(url,headers={'origin':origin}):pass
