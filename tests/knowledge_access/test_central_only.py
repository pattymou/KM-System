"""Central-only session/registry integration using isolated SQLite and mock M2M."""
import copy
import hashlib
import json
import os
from pathlib import Path
import secrets
import tempfile
import unittest
import uuid
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import patch, Mock
from urllib.parse import urlsplit, parse_qs
import httpx
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from src import km_control as control
from src import central_identity as central
from src.knowledge_access import AccessDenied, Principal, source_context, knowledge_scope, subject_stamp, revalidate_result
from src.csit_access import AuthorityClient
from src.km_permissions import Permissions
from tests.knowledge_access.test_authority import subject, Auth, Fence


class CentralOnlyTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.path=Path(self.directory.name);self.who=subject()
        self.profile=dict(account=self.who.account,department=self.who.department,csit_roles='RdApplicant',
            security_version=2,authorization_version=3,km_role='User',km_authorization_version=7,data_access_level='Department')
        self.state=dict(subject=self.who.subject,account=self.who.account,department=self.who.department,
            identityCategory='RdApplicant',isActive=True,csitAccessActive=True,securityVersion=2,
            kmAccessStatus='Active',kmRole='User',kmAuthorizationVersion=7,csitAuthorizationVersion=3,
            checkedAtUtc=datetime.now(timezone.utc).isoformat())
        self.value=copy.deepcopy(self.state)
        self.client=AuthorityClient('https://csit.example.test',Auth(),Fence(),httpx.MockTransport(
            lambda request:httpx.Response(200,json=self.value,headers={'Cache-Control':'no-store'})))
        self.addCleanup(self.client.close)
        env=dict(KM_CONTROL_DB_URL='sqlite:///'+str(self.path/'control.sqlite'),KM_OIDC_ISSUER=self.who.issuer,
            KM_CONTROL_SESSION_SIGNING_KEY=secrets.token_urlsafe(40),KM_ENTRY_SESSION_SIGNING_KEY=secrets.token_urlsafe(40),
            KM_ENABLED_INSTANCE_IDS='da40,test',KM_INSTANCE_ID='da40',KM_CONTROL_PUBLIC_ORIGIN='https://km.example.test',
            KM_DEV_PUBLIC_ORIGIN='https://km.example.test',KM_DA40_PUBLIC_ORIGIN='https://km.example.test',
            KM_TEST_PUBLIC_ORIGIN='https://km.example.test',KM_DEPLOYMENT_POLICY_FILE=str(self.path/'scope.json'),KM_DEPLOYMENT_ID='synthetic-dev',
            KM_DEPLOYMENT_KIND='dev',KM_DEVELOPER_ACCESS_POLICY_FILE=str(self.path/'developers.json'),
            KM_CENTRAL_ACCESS_LEGACY_FALLBACK='true')
        self.env=patch.dict(os.environ,env);self.env.start();self.addCleanup(self.env.stop)
        for name in ['central_client','authority_client']:
            patcher=patch('src.csit_access.'+name,return_value=self.client);patcher.start();self.addCleanup(patcher.stop)
        self.policy=dict(schema_version=1,policy_version=1,approved_by='SyntheticOwner',approval_evidence='Synthetic-only',
            expires_at=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat(),
            deployment_id='synthetic-dev',environment='dev',issuer=self.who.issuer,instance_id='da40')
        self.developers={**self.policy,'developers':[dict(issuer=self.who.issuer,subject=self.who.subject)]}
        for field in ['environment','issuer','instance_id']:self.developers.pop(field)
        self.write_policy()
        self.registry=control.ControlRegistry.from_environment()

    def write_policy(self):
        path=self.path/'scope.json';path.write_text(json.dumps(self.policy));path.chmod(0o600)
        path=self.path/'developers.json';path.write_text(json.dumps(self.developers));path.chmod(0o600)

    def login(self):
        snapshot=central.snapshot(self.who.issuer,self.who.subject,self.profile)
        user=self.registry.project_central_identity(snapshot)
        return user,snapshot

    def test_active_user_needs_no_legacy_account_or_manual_binding(self):
        self.assertEqual(self.registry.list_users(),[])
        user,claims=self.login()
        self.assertEqual(user.user_id,central.user_id(self.who))
        self.assertFalse(user.is_admin)
        self.assertEqual(self.registry.list_external_identities(),[])
        self.assertEqual(self.registry.grants_for(user.user_id),[dict(instance_id='da40',role='user')])
        self.assertEqual(self.login()[0].session_epoch,user.session_epoch)
        self.assertEqual(len(self.registry.list_users()),1)
        self.registry.validate_entry_claims(user.user_id,'da40','user',user.session_epoch,claims)
        with self.assertRaises(control.ControlError):
            self.registry.validate_entry_claims(user.user_id,'test','user',user.session_epoch,claims)

    def test_old_users_grants_history_and_same_name_do_not_become_authority(self):
        old=self.registry.bootstrap_admin(self.who.account,secrets.token_urlsafe(20))
        self.registry.grant(old.user_id,old.user_id,'test','admin')
        with self.registry._connection() as c:
            c.execute('CREATE TABLE owned_history (owner TEXT, payload TEXT)')
            c.execute('INSERT INTO owned_history VALUES (?,?)',(old.user_id,'historical-content'))
            before=dict(c.execute('SELECT * FROM km_users WHERE user_id=?',(old.user_id,)).fetchone())
        user,claims=self.login()
        self.assertNotEqual(user.user_id,old.user_id);self.assertFalse(user.is_admin)
        with self.registry._connection() as c:
            self.assertEqual(dict(c.execute('SELECT * FROM km_users WHERE user_id=?',(old.user_id,)).fetchone()),before)
            self.assertEqual(c.execute('SELECT owner FROM owned_history').fetchone()['owner'],old.user_id)
        self.assertEqual(self.registry.grants_for(old.user_id),[dict(instance_id='test',role='admin')])
        with self.assertRaises(control.ControlError):self.registry.authenticate(old.username,'anything')
        with self.assertRaises(control.ControlError):self.registry.validate_entry_claims(old.user_id,'test','admin',old.session_epoch)

    def test_missing_deployment_or_developer_policy_never_infers_access(self):
        for key in ['KM_DEPLOYMENT_POLICY_FILE','KM_DEVELOPER_ACCESS_POLICY_FILE']:
            with patch.dict(os.environ,{key:''}):
                with self.assertRaises(AccessDenied):self.login()
        self.developers['developers']=[];self.write_policy()
        with self.assertRaisesRegex(AccessDenied,'KM_DEV_ACCESS_DENIED'):self.login()
        self.assertEqual(self.registry.list_users(),[])

    def test_notconfigured_pending_disabled_and_outage_never_use_legacy_fallback(self):
        self.registry.bootstrap_admin('legacy',secrets.token_urlsafe(20))
        for status in ['NotConfigured','Pending','Disabled']:
            self.value={**self.state,'kmAccessStatus':status}
            with self.subTest(status=status),self.assertRaises(AccessDenied):self.login()
        self.value={**self.state,'isActive':False}
        with self.assertRaises(AccessDenied):self.login()
        with patch.object(self.client,'get',side_effect=AccessDenied('KM_SOURCE_AUTHORITY_UNAVAILABLE')):
            with self.assertRaises(AccessDenied):self.login()
        self.assertEqual(len(self.registry.list_users()),1)

    def test_central_roles_override_local_flags_without_csit_admin_inheritance(self):
        user,claims=self.login()
        self.assertEqual(Permissions.verified(self.who,{'role':'admin'}).km_role,'user')
        self.value={**self.state,'identityCategory':'CsitStaff','kmRole':'Admin'}
        self.profile.update(csit_roles='CsitStaff',km_role='Admin')
        admin,auth=self.login();self.assertTrue(admin.is_admin)
        principal=central.principal_from_session(auth)
        self.assertEqual(Permissions.verified(principal,{'role':'user'}).km_role,'admin')
        self.value={**self.value,'kmRole':'User','kmAuthorizationVersion':8}
        self.profile.update(km_role='User',km_authorization_version=8)
        downgraded,new=self.login();self.assertFalse(downgraded.is_admin)
        self.assertGreater(downgraded.session_epoch,admin.session_epoch)
        with self.assertRaises(control.ControlError):self.registry.validate_entry_claims(admin.user_id,'da40','admin',admin.session_epoch,auth)

    def test_old_cookies_and_forged_role_or_identity_are_rejected(self):
        old=control._issue_token(dict(sub='legacy',aud='km-control',epoch=1,admin=True),'KM_CONTROL_SESSION_SIGNING_KEY',100)
        with self.assertRaises(control.ControlError):control.verify_control_session(old)
        old=control._issue_token(dict(sub='legacy',aud='km-da40',instance_id='da40',role='admin',epoch=1),'KM_ENTRY_SESSION_SIGNING_KEY',100)
        with self.assertRaises(control.ControlError):control.verify_entry_session(old,'da40')
        user,claims=self.login()
        for override in [dict(role='admin'),dict(identity_subject=subject().subject),dict(identity_issuer='https://other.example.test')]:
            with self.subTest(override=override),self.assertRaises(AccessDenied):central.authorize({**claims,**override})

    def test_encrypted_handoff_is_one_time_tamper_proof_and_instance_bound(self):
        user,claims=self.login();code=self.registry.create_central_login_code(user,'da40',claims)
        self.assertNotIn(self.who.account,code);self.assertNotIn(self.who.subject,code)
        with self.assertRaises(control.ControlError):self.registry.consume_central_login_code(code,'test')
        with self.assertRaises(control.ControlError):self.registry.consume_central_login_code(code[:-3]+'abc','da40')
        consumed,role,saved=self.registry.consume_central_login_code(code,'da40')
        self.assertEqual((consumed.user_id,role),(user.user_id,'user'))
        with self.assertRaises(control.ControlError):self.registry.consume_central_login_code(code,'da40')
        entry=control.issue_entry_session(user.user_id,'da40',role,user.session_epoch,saved)
        self.assertEqual(control.verify_entry_session(entry,'da40')['identity_subject'],self.who.subject)

    def test_new_login_does_not_upgrade_old_handoff_cookie_or_cache(self):
        user,claims=self.login();claims['epoch']=user.session_epoch;claims['instance_id']='da40'
        code=self.registry.create_central_login_code(user,'da40',claims)
        context=source_context(claims)
        with knowledge_scope(context):
            saved=dict(_authority_subject=subject_stamp(),_km_permissions=context.permissions.stamp,
                _authority_sources=[],_authority_references=[],_authority_generations=[])
            revalidate_result(saved)
        self.value['kmAuthorizationVersion']=8;self.profile['km_authorization_version']=8
        self.login()
        with self.assertRaises(control.ControlError):self.registry.consume_central_login_code(code,'da40')
        with self.assertRaises(control.ControlError):self.registry.validate_entry_claims(user.user_id,'da40','user',user.session_epoch,claims)
        with knowledge_scope(context),self.assertRaises(AccessDenied):revalidate_result(saved)

    def test_revocation_stops_existing_context_and_approved_policy_changes_require_login(self):
        user,claims=self.login();claims.update(epoch=user.session_epoch,instance_id='da40');context=source_context(claims)
        context.revalidate();self.value['kmAccessStatus']='Disabled'
        with self.assertRaises(AccessDenied):context.revalidate()
        self.value=copy.deepcopy(self.state)
        self.policy['policy_version']=2;self.write_policy()
        with self.assertRaises(AccessDenied):central.authorize(claims,'da40')
        user,new=self.login()
        self.assertEqual(self.registry.grants_for(user.user_id),[dict(instance_id='da40',role='user')])
        self.assertEqual({g['instance_id'] for g in self.registry.grants_for(user.user_id)},{'da40'})

    def test_invalid_expired_and_writable_scope_policy_fail_closed(self):
        for patcher in [dict(expires_at='2000-01-01T00:00:00Z'),dict(approved_by=''),dict(policy_version=0)]:
            original=copy.deepcopy(self.policy);self.policy.update(patcher);self.write_policy()
            with self.assertRaises(AccessDenied):self.login()
            self.policy=original
        self.write_policy();(self.path/'scope.json').chmod(0o666)
        with self.assertRaises(AccessDenied):self.login()

    def test_production_uses_deployment_scope_without_per_user_grants(self):
        self.policy['environment']='production';self.write_policy()
        with patch.dict(os.environ,{'KM_DEPLOYMENT_KIND':'production','KM_DEVELOPER_ACCESS_POLICY_FILE':''}):
            user,claims=self.login()
            self.assertEqual(central.authorize(claims)[1],('da40',))
            self.assertEqual(self.registry.list_external_identities(),[])
            with self.assertRaises(AccessDenied):central.authorize(claims,'test')
            self.policy['instance_id']='test';self.write_policy()
            with patch.dict(os.environ,{'KM_INSTANCE_ID':'test'}),self.assertRaises(AccessDenied):self.login()

    def test_dev_membership_is_independent_of_km_admin_and_csit_staff(self):
        self.value.update(identityCategory='CsitStaff',kmRole='Admin')
        self.profile.update(csit_roles='CsitStaff Admin',km_role='Admin')
        self.developers['developers']=[];self.write_policy()
        with self.assertRaisesRegex(AccessDenied,'KM_DEV_ACCESS_DENIED'):self.login()

    def test_developer_revocation_invalidates_existing_code_session_and_context(self):
        user,claims=self.login();claims.update(epoch=user.session_epoch,instance_id='da40')
        code=self.registry.create_central_login_code(user,'da40',claims)
        context=source_context(claims)
        self.developers['developers']=[];self.write_policy()
        with self.assertRaises(AccessDenied):context.revalidate()
        with self.assertRaises(control.ControlError):self.registry.consume_central_login_code(code,'da40')
        with self.assertRaises(control.ControlError):self.registry.validate_entry_claims(user.user_id,'da40','user',user.session_epoch,claims)

    def test_deployment_identity_issuer_and_runtime_plane_must_match(self):
        _,claims=self.login()
        for key,value in [('KM_DEPLOYMENT_ID','other-dev'),('KM_DEPLOYMENT_KIND','production'),('KM_INSTANCE_ID','test')]:
            with self.subTest(key=key),patch.dict(os.environ,{key:value}),self.assertRaises(AccessDenied):
                central.authorize(claims)
        self.policy['issuer']='https://other.example.test';self.write_policy()
        with self.assertRaises(AccessDenied):self.login()

    def test_malformed_and_expired_developer_policies_are_denied(self):
        original=copy.deepcopy(self.developers)
        for changed in [dict(deployment_id='other'),dict(expires_at='2000-01-01T00:00:00Z'),
                        dict(developers=[{'issuer':self.who.issuer,'subject':'invalid'}]),
                        dict(developers=original['developers']*2),dict(approved_by=''),
                        dict(developers=[{**original['developers'][0],'role':'Admin'}])]:
            self.developers={**original,**changed};self.write_policy()
            with self.subTest(changed=changed),self.assertRaises(AccessDenied):self.login()
        self.developers=original;self.write_policy();(self.path/'developers.json').chmod(0o666)
        with self.assertRaises(AccessDenied):self.login()

    def test_legacy_instance_policy_cannot_authorize_without_deployment_policy(self):
        with patch.dict(os.environ,{'KM_DEPLOYMENT_POLICY_FILE':'','KM_CENTRAL_INSTANCE_POLICY_FILE':str(self.path/'scope.json')}):
            with self.assertRaises(AccessDenied):self.login()

    def test_policy_owner_symlink_and_nonregular_files_fail_closed(self):
        (self.path/'linked.json').symlink_to(self.path/'scope.json')
        os.mkfifo(self.path/'fifo')
        for file in ['linked.json','fifo']:
            with patch.dict(os.environ,{'KM_DEPLOYMENT_POLICY_FILE':str(self.path/file)}),self.assertRaises(AccessDenied):self.login()
        with patch.dict(os.environ,{'KM_POLICY_OWNER_UID':'invalid'}),self.assertRaises(AccessDenied):self.login()
        with patch.dict(os.environ,{'KM_POLICY_OWNER_UID':str(os.geteuid())}):self.assertEqual(self.login()[1]['role'],'user')

    def test_control_routes_retire_local_management_and_complete_central_callback(self):
        from src import control_auth_routes as routes
        app=FastAPI();app.include_router(routes.router);app.include_router(routes.oidc_router)
        settings=Mock(issuer=self.who.issuer,client_auth_method='client_secret_basic')
        settings.exchange_code.return_value={'id_token':'synthetic-only'}
        settings.validate_id_token.return_value={**self.profile,'sub':self.who.subject}
        settings.profile.return_value=self.profile
        with patch.dict(os.environ,{'KM_DA40_PUBLIC_ORIGIN':'https://km.example.test:3030'}),TestClient(app,base_url='https://km.example.test:3030') as client:
            for path in ['/api/auth/register','/api/auth/login','/api/auth/admin/users','/api/auth/admin/oidc-bindings']:
                response=client.get(path) if '/admin/' in path else client.post(path,json=dict(username='legacy',password='synthetic-only'))
                self.assertEqual(response.status_code,410,path)
            state,_,_=self.registry.create_oidc_transaction()
            client.cookies.set(routes.TRANSACTION_COOKIE,hashlib.sha256(state.encode()).hexdigest(),path='/oidc/')
            with patch.object(routes,'_oidc_settings',return_value=settings):
                response=client.get('/oidc/callback',params=dict(code='synthetic-only',state=state),follow_redirects=False)
            self.assertEqual(response.status_code,303)
            response=client.get('/api/auth/me');self.assertEqual(response.status_code,200)
            self.assertFalse(response.json()['is_admin']);self.assertEqual(response.json()['instances'],[dict(instance_id='da40',role='user')])
            self.assertEqual(response.json()['entry_instance'],'da40')
            self.assertEqual(client.post('/api/auth/select-instance',json=dict(instance_id='test')).status_code,403)
            selected=client.post('/api/auth/select-instance',json=dict(instance_id='da40'))
            self.assertEqual(selected.status_code,200)
            self.assertEqual(urlsplit(selected.json()['redirect_url']).port,3030)
            code=parse_qs(urlsplit(selected.json()['redirect_url']).query)['code'][0]
            self.registry.consume_central_login_code(code,'da40')
            self.value['kmAccessStatus']='Disabled'
            self.assertEqual(client.get('/api/auth/me').status_code,401)

    def test_callback_failure_audit_preserves_field_structure_and_safe_reason(self):
        from src import control_auth_routes as routes
        app=FastAPI();app.include_router(routes.oidc_router)
        for failure in ['profile','central','projection','unknown']:
            self.value=copy.deepcopy(self.state)
            profile={**self.profile}
            if failure=='profile':profile['csit_roles']=['PRIVATE-CLAIM-VALUE']
            if failure=='central':self.value['kmRole']='Admin'
            settings=Mock(issuer=self.who.issuer,client_auth_method='client_secret_basic')
            settings.exchange_code.return_value={'id_token':'PRIVATE-TOKEN'}
            settings.validate_id_token.return_value={'sub':self.who.subject}
            settings.profile.return_value=profile
            with TestClient(app,base_url='https://km.example.test:3030') as client:
                state,_,_=self.registry.create_oidc_transaction()
                client.cookies.set(routes.TRANSACTION_COOKIE,hashlib.sha256(state.encode()).hexdigest(),path='/oidc/')
                with patch.object(routes,'_oidc_settings',return_value=settings),self.assertLogs(routes.logger,level='INFO') as logs:
                    if failure=='projection':
                        with patch.object(control.ControlRegistry,'project_central_identity',side_effect=control.ControlAuthorizationError('PRIVATE-EXCEPTION')):
                            response=client.get('/oidc/callback',params=dict(code='PRIVATE-CODE',state=state),follow_redirects=False)
                    elif failure=='unknown':
                        with patch('src.central_identity.snapshot',side_effect=AccessDenied('PRIVATE-EXCEPTION')):
                            response=client.get('/oidc/callback',params=dict(code='PRIVATE-CODE',state=state),follow_redirects=False)
                    else:response=client.get('/oidc/callback',params=dict(code='PRIVATE-CODE',state=state),follow_redirects=False)
                self.assertEqual(response.status_code,401)
                self.assertEqual(response.json()['detail'],'KM_CENTRAL_ACCESS_DENIED')
                self.assertNotIn(routes.CONTROL_COOKIE,response.cookies)
                audit='\n'.join(logs.output)
                expected={'profile':'KM_SUBJECT_AUTHORITY_UNAVAILABLE','central':'KM_CENTRAL_ACCESS_DENIED',
                          'projection':'ControlAuthorizationError','unknown':'KM_IDENTITY_VALIDATION_FAILED'}[failure]
                self.assertIn('reason='+expected,audit)
                self.assertIn('step=central_projection' if failure=='projection' else 'step=central_access_validation',audit)
                self.assertLess(audit.index('step=profile_claims'),audit.index('result=FAIL'))
                self.assertIn('csit_roles:list' if failure=='profile' else 'csit_roles:str',audit)
                for secret in ['PRIVATE-TOKEN','PRIVATE-CODE','PRIVATE-CLAIM-VALUE','PRIVATE-EXCEPTION',self.who.subject,self.who.account]:
                    self.assertNotIn(secret,audit)

    def test_missing_km_pair_is_completed_only_from_fresh_central_authority(self):
        legacy={k:v for k,v in self.profile.items() if k not in {'km_role','km_authorization_version'}}
        with self.assertRaises(AccessDenied):central.snapshot(self.who.issuer,self.who.subject,legacy)
        with patch.dict(os.environ,{'KM_DEPLOYMENT_KIND':'production'}),patch.object(self.client,'km_access',wraps=self.client.km_access) as lookup:
            with self.assertRaises(AccessDenied):central.snapshot(self.who.issuer,self.who.subject,legacy,complete_missing_km_claims=True)
            lookup.assert_not_called()
        claims=central.snapshot(self.who.issuer,self.who.subject,legacy,complete_missing_km_claims=True)
        self.assertEqual(claims['role'],'user')
        self.assertEqual(claims['identity_profile']['km_authorization_version'],7)
        self.assertEqual(claims['identity_profile']['authorization_version'],legacy['authorization_version'])
        self.assertNotIn('km_role',legacy) # never mutate the signed input
        central.authorize(claims)
        self.value={**self.state,'kmAuthorizationVersion':8}
        with self.assertRaises(AccessDenied):central.authorize(claims)
        with self.assertRaises(AccessDenied):central.principal_from_session({**claims,'identity_profile':legacy})
        self.value={**self.state,'kmAccessStatus':'Disabled'}
        with self.assertRaises(AccessDenied):central.authorize(claims)

    def test_legacy_claim_completion_never_bypasses_identity_versions_or_eligibility(self):
        legacy={k:v for k,v in self.profile.items() if k not in {'km_role','km_authorization_version'}}
        for changes in [dict(kmAccessStatus=s) for s in ['Disabled','Pending','NotConfigured']]+[
            dict(isActive=False),dict(account='other-account'),dict(department='other-department'),
            dict(identityCategory='CsitStaff'),dict(securityVersion=3),dict(csitAuthorizationVersion=4),
            dict(subject=str(uuid.uuid4())),dict(kmRole='Unsupported'),dict(kmAuthorizationVersion=None)]:
            self.value={**self.state,**changes}
            with self.subTest(changes=tuple(changes)),self.assertRaises(AccessDenied):
                central.snapshot(self.who.issuer,self.who.subject,legacy,complete_missing_km_claims=True)
        self.value=copy.deepcopy(self.state)
        with patch.object(self.client,'get',side_effect=AccessDenied('KM_SOURCE_AUTHORITY_UNAVAILABLE')),self.assertRaises(AccessDenied):
            central.snapshot(self.who.issuer,self.who.subject,legacy,complete_missing_km_claims=True)
        self.developers['developers']=[];self.write_policy()
        with self.assertRaisesRegex(AccessDenied,'KM_DEV_ACCESS_DENIED'):
            central.snapshot(self.who.issuer,self.who.subject,legacy,complete_missing_km_claims=True)

    def test_verified_legacy_callback_enters_control_but_partial_null_or_stale_claims_deny(self):
        from src import control_auth_routes as routes
        app=FastAPI();app.include_router(routes.router);app.include_router(routes.oidc_router)
        fields={k:k for k in self.profile}
        legacy={k:str(v) if k.endswith('_version') else v for k,v in self.profile.items() if k not in {'km_role','km_authorization_version'}}
        cases=[({},303),({'km_role':None,'km_authorization_version':None},401),
               ({'km_role':'User'},401),({'km_authorization_version':'7'},401),
               ({'km_role':'Admin','km_authorization_version':'7'},401),
               ({'km_role':'User','km_authorization_version':'6'},401)]
        for additions,expected in cases:
            raw={**legacy,**additions,'sub':self.who.subject}
            settings=Mock(issuer=self.who.issuer,client_auth_method='client_secret_basic',claim_mapping=fields)
            settings.exchange_code.return_value={'id_token':'synthetic-only'}
            settings.validate_id_token.return_value=raw
            settings.profile.side_effect=lambda claims:{k:claims.get(v) for k,v in fields.items()}
            with self.subTest(keys=tuple(additions)),TestClient(app,base_url='https://km.example.test:3030') as client:
                state,_,_=self.registry.create_oidc_transaction()
                client.cookies.set(routes.TRANSACTION_COOKIE,hashlib.sha256(state.encode()).hexdigest(),path='/oidc/')
                with patch.object(routes,'_oidc_settings',return_value=settings):
                    response=client.get('/oidc/callback',params=dict(code='synthetic-only',state=state),follow_redirects=False)
                    self.assertEqual(response.status_code,expected)
                    replay=client.get('/oidc/callback',params=dict(code='synthetic-only',state=state),follow_redirects=False)
                    self.assertEqual(replay.status_code,401)
                if expected==303:
                    self.assertEqual(client.get('/api/auth/me').status_code,200)
                    self.assertEqual(client.get('/api/auth/me').json()['entry_instance'],'da40')
                else:self.assertNotIn(routes.CONTROL_COOKIE,response.cookies)

    def test_control_me_authority_failure_during_response_fails_closed(self):
        from src import control_auth_routes as routes
        user,claims=self.login();app=FastAPI();app.include_router(routes.router)
        with TestClient(app,base_url='https://km.example.test') as client:
            client.cookies.set(routes.CONTROL_COOKIE,control.issue_control_session(user,claims))
            with patch.object(self.client,'verify',side_effect=[True,AccessDenied('KM_SOURCE_AUTHORITY_UNAVAILABLE')]):
                response=client.get('/api/auth/me')
            self.assertEqual(response.status_code,503)
            self.assertEqual(response.json(),{'detail':'KM_CENTRAL_AUTHORITY_UNCONFIRMED'})

    def test_oidc_callback_explains_missing_or_denied_dev_admission_without_projection(self):
        from src import control_auth_routes as routes
        app=FastAPI();app.include_router(routes.oidc_router)
        settings=Mock(issuer=self.who.issuer,client_auth_method='client_secret_basic')
        settings.exchange_code.return_value={'id_token':'synthetic-only'}
        settings.validate_id_token.return_value={**self.profile,'sub':self.who.subject}
        settings.profile.return_value=self.profile
        for members,expected in [(None,503),([],403)]:
            self.developers['developers']=members;self.write_policy()
            state,_,_=self.registry.create_oidc_transaction()
            with TestClient(app,base_url='https://km.example.test') as client:
                client.cookies.set(routes.TRANSACTION_COOKIE,hashlib.sha256(state.encode()).hexdigest(),path='/oidc/')
                with patch.object(routes,'_oidc_settings',return_value=settings):
                    response=client.get('/oidc/callback',params=dict(code='synthetic-only',state=state),follow_redirects=False)
                self.assertEqual(response.status_code,expected)
                self.assertIn('開發',response.text)
                self.assertNotIn(routes.CONTROL_COOKIE,client.cookies)
            self.assertEqual(self.registry.list_users(),[])

    def test_web_callback_uses_immutable_central_snapshot(self):
        from src.web_api.instance_auth_routes import router as web_routes, InstanceAuthMiddleware
        user,claims=self.login();code=self.registry.create_central_login_code(user,'da40',claims)
        web=FastAPI();web.include_router(web_routes);web.add_middleware(InstanceAuthMiddleware)
        with TestClient(web,base_url='https://km.example.test') as data:
            entry=data.get('/api/auth/callback',params=dict(code=code),follow_redirects=False)
            self.assertEqual(entry.status_code,303)
            self.assertEqual(data.get('/api/auth/me').status_code,200)
            self.value['kmAccessStatus']='Disabled'
            self.assertIn(data.get('/api/auth/me').status_code,[401,403])

    def test_handoff_expires_without_reissuing_new_authority(self):
        user,claims=self.login();code=self.registry.create_central_login_code(user,'da40',claims)
        later=control._now()+61
        with patch('src.km_control._now',return_value=later):
            with self.assertRaises(control.ControlError):self.registry.consume_central_login_code(code,'da40')

    def test_websocket_revocation_denies_before_data_send(self):
        from src.web_api.instance_auth_routes import InstanceAuthMiddleware
        user,claims=self.login();entry=control.issue_entry_session(user.user_id,'da40','user',user.session_epoch,claims)
        app=FastAPI()
        @app.websocket('/api/zones/wifi/agent/ws')
        async def ws(socket:WebSocket):
            await socket.accept()
            self.value['kmAccessStatus']='Disabled'
            await socket.send_json({'data':'must-not-leave-server'})
        app.add_middleware(InstanceAuthMiddleware)
        with TestClient(app,base_url='https://km.example.test') as client:
            client.cookies.set('km_entry_session',entry)
            with client.websocket_connect('/api/zones/wifi/agent/ws',headers={'origin':'https://km.example.test'}) as socket:
                with self.assertRaises(WebSocketDisconnect):socket.receive_json()

if __name__=='__main__':unittest.main()
