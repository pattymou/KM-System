"""Synthetic contract checks only; never a real identity acceptance result."""
import copy
import json
import os
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
import httpx
from src.csit_access import AuthorityClient
from src.knowledge_access import AccessDenied, AccessContext, knowledge_scope, revalidate_result, subject_stamp
from src.km_permissions import Permissions
from tests.knowledge_access.test_authority import subject, Auth, Fence


class CentralAccessTests(unittest.TestCase):
    def setUp(self):
        self.who=subject()
        self.value=dict(subject=self.who.subject,account=self.who.account,department='RD-A',
            identityCategory='RdApplicant',isActive=True,csitAccessActive=True,kmAccessStatus='Active',
            kmRole='User',securityVersion=2,kmAuthorizationVersion=7,csitAuthorizationVersion=3,
            checkedAtUtc=datetime.now(timezone.utc).isoformat())
        self.requests=[];self.code=200
        self.equipment=dict(equipmentId='EQ-1',equipmentName='Synthetic',model='M',isInUse=True,
            custodian='Custodian',checkedAtUtc=datetime.now(timezone.utc).isoformat())
        def handler(request):
            self.requests.append(request)
            value=self.value
            if request.url.path.endswith('/access-status'):
                value=dict(schemaVersion='1.0',sourceSystem='CSIT',subject=self.who.subject,account=self.who.account,
                    department='RD-A',accessScope='RdApplicant',isCsitInternal=False,isAdmin=False,isTeamLeader=False,
                    isActive=True,securityVersion=2,authorizationVersion=3,checkedAtUtc=self.value['checkedAtUtc'],
                    enforcementRules=dict(adminBypassesDepartmentIsolation=False,teamLeaderBypassesDepartmentIsolation=False,rejectOnVersionMismatch=True))
            return httpx.Response(self.code,json=self.equipment if '/equipment/' in request.url.path else value,headers={'Cache-Control':'no-store'})
        self.client=AuthorityClient('https://csit.example.test',Auth(),Fence(),httpx.MockTransport(handler))
        self.addCleanup(self.client.close)

    def test_independent_access_and_distinct_versions(self):
        self.assertTrue(self.client.verify(self.who))
        self.value.update(csitAccessActive=False,csitAuthorizationVersion=None)
        self.assertFalse(self.client.verify(self.who))
        self.assertTrue(self.client.verify(replace(self.who,authorization_version=7)))
        self.assertFalse(self.client.verify(replace(self.who,authorization_version=7,km_authorization_version=3)))

    def test_revocation_and_identity_mismatches_fail_closed(self):
        original=copy.deepcopy(self.value)
        for change in [dict(kmAccessStatus='Disabled'),dict(kmAccessStatus='Pending'),dict(isActive=False),
            dict(kmAuthorizationVersion=8),dict(securityVersion=3),dict(department='RD-B'),
            dict(account='other'),dict(identityCategory='CsitStaff'),dict(kmRole='Admin')]:
            self.value={**original,**change}
            with self.subTest(change=change):self.assertFalse(self.client.verify(self.who))
        for change in [dict(subject=subject().subject),dict(checkedAtUtc=(datetime.now(timezone.utc)-timedelta(seconds=61)).isoformat()),
            dict(kmRole='Editor',kmAccessStatus='Unknown'),dict(securityVersion=True)]:
            self.value={**original,**change}
            with self.subTest(change=change),self.assertRaises(AccessDenied):self.client.verify(self.who)
        self.value=original
        for code in [401,403,404,500,503]:
            self.code=code
            with self.subTest(code=code),self.assertRaises(AccessDenied):self.client.verify(self.who)

    def test_legacy_requires_explicit_dev_switch_and_control_remains_separate(self):
        who=replace(self.who,km_role=None,km_authorization_version=None)
        self.value.update(kmAccessStatus='NotConfigured',kmRole=None,kmAuthorizationVersion=None,isActive=False)
        with patch.dict(os.environ,{'KM_CENTRAL_ACCESS_LEGACY_FALLBACK':'false'}):self.assertFalse(self.client.verify(who))
        with patch.dict(os.environ,{'KM_CENTRAL_ACCESS_LEGACY_FALLBACK':'true'}):
            self.assertTrue(self.client.verify(who))
            self.value['kmAccessStatus']='Disabled';self.assertFalse(self.client.verify(who))
        self.assertEqual(Permissions.verified(self.who,{'role':'admin'}).km_role,'user')
        self.assertEqual(Permissions.verified(replace(self.who,km_role='Admin'),{'role':'user'}).km_role,'user')

    def test_equipment_session_subject_and_exact_field_allowlist(self):
        value=self.client.equipment_status(self.who,'EQ-1')
        self.assertTrue(value['isInUse'])
        req=next(r for r in self.requests if '/equipment/' in r.url.path)
        self.assertEqual(req.url.params['subject'],self.who.subject)
        for extra in ['currentUser','reservations','history','maintenance','calibration','documents']:
            self.equipment[extra]='secret'
            with self.subTest(extra=extra),self.assertRaises(AccessDenied):self.client.equipment_status(self.who,'EQ-1')
            del self.equipment[extra]
        self.equipment['isInUse']=None
        with self.assertRaises(AccessDenied):self.client.equipment_status(self.who,'EQ-1')

    def test_revoked_background_socket_and_history_cannot_reuse_context(self):
        context=AccessContext(self.who,self.client.verify,lambda *a:None,permissions=Permissions(True,'user'))
        with knowledge_scope(context):
            saved={'_authority_subject':subject_stamp(),'_km_permissions':context.permissions.stamp,
                   '_authority_sources':[],'_authority_references':[],'_authority_generations':[]}
            revalidate_result(saved)
            self.value['kmAccessStatus']='Disabled'
            with self.assertRaises(AccessDenied):context.revalidate()
            with self.assertRaises(AccessDenied):revalidate_result(saved)
        self.value['kmAccessStatus']='Active'
        with knowledge_scope(replace(context,principal=replace(self.who,km_authorization_version=8))):
            with self.assertRaisesRegex(AccessDenied,'KM_CACHED_AUTHORITY_STALE'):revalidate_result(saved)

    def test_existing_binding_claim_change_revokes_all_old_control_and_entry_epochs(self):
        from src.km_control import ControlRegistry, ControlError
        with tempfile.TemporaryDirectory() as directory:
            registry=ControlRegistry('sqlite:///'+directory+'/control.sqlite')
            admin=registry.bootstrap_admin('synthetic-admin','synthetic-password')
            profile=dict(account='synthetic',department='RD-A',csit_roles='RdApplicant',security_version=2,
                         authorization_version=3,km_role='User',km_authorization_version=7)
            identity=registry.upsert_external_identity(self.who.issuer,self.who.subject,profile)
            registry.approve_external_identity(admin.user_id,identity['identity_id'],admin.user_id)
            before=registry.get_user(admin.user_id)
            registry.upsert_external_identity(self.who.issuer,self.who.subject,{**profile,'km_authorization_version':8})
            after=registry.get_user(admin.user_id)
            self.assertGreater(after.session_epoch,before.session_epoch)

    def test_oidc_preserves_original_six_and_adds_km_claims(self):
        from src.oidc_control import OIDCSettings
        original=['account','department','csit_roles','security_version','authorization_version','data_access_level']
        env={'KM_OIDC_ENABLED':'true','KM_OIDC_CLAIM_MAPPING_JSON':json.dumps({k:k for k in original})}
        for key in ['ISSUER','AUTHORIZATION_ENDPOINT','TOKEN_ENDPOINT','JWKS_URI','REDIRECT_URI','POST_LOGOUT_REDIRECT_URI']:
            env['KM_OIDC_'+key]='https://identity.example.test/'+key.lower()
        env['KM_OIDC_CLIENT_ID']='synthetic-km'
        with patch.dict(os.environ,env):
            settings=OIDCSettings.from_environment()
            claims={k:'synthetic' for k in original};claims.update(km_role='User',km_authorization_version=7)
            self.assertEqual({k:settings.profile(claims)[k] for k in claims},claims)

    def test_external_approval_and_revocation_revalidate_cached_results(self):
        from src.external_sharing import authorize, source_receipt
        doc=dict(revision_id='external:synthetic-v1',origin_url='https://example.test/technical',
            source_kind='daily_digest',title='WiFi',summary='Technical information',_zone_id='wifi',analysis_eligible=True)
        key,fingerprint=source_receipt(doc)
        context=AccessContext(self.who,lambda _:True,lambda *a:None,permissions=Permissions(True,'user'))
        with tempfile.TemporaryDirectory() as directory,knowledge_scope(context):
            path=Path(directory)/'policy.json'
            data=dict(schema_version=1,sources=[dict(source_id=key,fingerprint=fingerprint,zone='wifi',status='Approved',
                revoked=False,policy_version=1,approved_by='SyntheticOwner',approval_evidence='synthetic-evidence',
                expires_at=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat())])
            path.write_text(json.dumps(data));path.chmod(0o600)
            with patch.dict(os.environ,{'KM_EXTERNAL_SHARING_POLICY_FILE':str(path)}):
                authorize(doc);context.revalidate()
                data['sources'][0]['revoked']=True;path.write_text(json.dumps(data))
                with self.assertRaises(AccessDenied):context.revalidate()
                with self.assertRaises(AccessDenied):authorize(doc)

if __name__=='__main__':unittest.main()
