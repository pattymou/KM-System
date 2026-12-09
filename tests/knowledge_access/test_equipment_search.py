"""設備契約、Session subject 與精簡 API 的離線合成檢查。"""
import copy
from dataclasses import replace
from datetime import datetime, timezone, timedelta
import unittest
from unittest.mock import patch
import httpx

from src.csit_access import AuthorityClient
from src.knowledge_access import AccessDenied
from tests.knowledge_access.test_authority import subject, Auth, Fence
from tests.knowledge_access import test_km_permissions


class EquipmentSearchTests(unittest.TestCase):
    def setUp(self):
        self.who=subject();self.requests=[];self.search_code=200;self.lookup_count=0;self.revoke_after=False
        self.authority=dict(subject=self.who.subject,account=self.who.account,department=self.who.department,
            identityCategory='RdApplicant',isActive=True,csitAccessActive=True,securityVersion=2,
            kmAccessStatus='Active',kmRole='User',kmAuthorizationVersion=7,csitAuthorizationVersion=3,
            checkedAtUtc=datetime.now(timezone.utc).isoformat())
        self.result=dict(items=[dict(equipmentId='EQ-1',equipmentName='Synthetic analyzer',model='MODEL-1',
            checkedAtUtc=datetime.now(timezone.utc).isoformat())],page=1,pageSize=20,hasMore=False)
        def handler(request):
            self.requests.append(request)
            if request.url.path.endswith('/equipment/search'):
                self.lookup_count+=1
                return httpx.Response(self.search_code,json=self.result,headers={'Cache-Control':'no-store'})
            value={**self.authority}
            if self.revoke_after and self.lookup_count:value['kmAccessStatus']='Disabled'
            return httpx.Response(200,json=value,headers={'Cache-Control':'no-store'})
        self.client=AuthorityClient('https://csit.example.test',Auth(),Fence(),httpx.MockTransport(handler))
        self.addCleanup(self.client.close)

    def test_name_model_and_page_use_only_verified_subject(self):
        for query,page,size in [(' analyzer ',1,20),('MODEL-1',2,50),('設備',100,1)]:
            self.result.update(page=page,pageSize=size)
            value=self.client.equipment_search(self.who,query,page,size)
            self.assertEqual(value,self.result)
            request=next(r for r in reversed(self.requests) if r.url.path.endswith('/equipment/search'))
            self.assertEqual(dict(request.url.params),dict(subject=self.who.subject,q=query.strip(),page=str(page),pageSize=str(size)))

    def test_invalid_queries_and_pagination_do_not_call_authority(self):
        for query,page,size in [('',1,20),(' x ',1,20),('x'*101,1,20),('model',0,20),('model',101,20),
                                ('model',True,20),('model',1,0),('model',1,51),('model',1,True)]:
            with self.subTest(query=query,page=page,size=size),self.assertRaises(AccessDenied):
                self.client.equipment_search(self.who,query,page,size)
        self.assertEqual(self.requests,[])

    def test_empty_means_successful_authoritative_empty_only(self):
        self.result['items']=[]
        self.assertEqual(self.client.equipment_search(self.who,'missing')['items'],[])
        for status in [400,401,403,404,500,503]:
            self.search_code=status
            with self.subTest(status=status),self.assertRaises(AccessDenied):self.client.equipment_search(self.who,'missing')

    def test_response_items_envelope_and_time_are_strict(self):
        original=copy.deepcopy(self.result)
        malformed=[{'items':[dict(original['items'][0],currentUser='PRIVATE')]},
                   {'items':[dict(original['items'][0],custodian='PRIVATE')]},
                   {'items':[dict(original['items'][0],model=42)]},
                   {'items':[dict(original['items'][0],equipmentName='')]},
                   {'items':[dict(original['items'][0],equipmentId='../asset')]},
                   {'items':[dict(original['items'][0],checkedAtUtc=(datetime.now(timezone.utc)-timedelta(seconds=61)).isoformat())]},
                   {'items':[dict(original['items'][0],checkedAtUtc=(datetime.now(timezone.utc)+timedelta(seconds=10)).isoformat())]},
                   {'items':[original['items'][0]]*21},{'items':[original['items'][0]]*2},
                   {'items':{}},{'page':True},{'page':2},{'pageSize':50},{'hasMore':'false'},
                   {'total':100},{'reservations':[]}]
        for change in malformed:
            self.result={**original,**change}
            with self.subTest(change=change),self.assertRaises(AccessDenied):self.client.equipment_search(self.who,'model')
        self.result=copy.deepcopy(original);del self.result['items'][0]['model']
        with self.assertRaises(AccessDenied):self.client.equipment_search(self.who,'model')

    def test_disabled_and_response_time_revocation_never_release_results(self):
        self.authority['kmAccessStatus']='Disabled'
        with self.assertRaisesRegex(AccessDenied,'KM_SUBJECT_REVOKED'):self.client.equipment_search(self.who,'model')
        self.assertEqual(self.lookup_count,0)
        self.authority['kmAccessStatus']='Active';self.revoke_after=True
        with self.assertRaisesRegex(AccessDenied,'KM_SUBJECT_REVOKED'):self.client.equipment_search(self.who,'model')


class EquipmentRouteTests(unittest.TestCase):
    def setUp(self):
        test_km_permissions.BoundaryTests.setUp(self)
        self.result=dict(items=[dict(equipmentId='EQ-1',equipmentName='Synthetic',model='M',
            checkedAtUtc=datetime.now(timezone.utc).isoformat())],page=1,pageSize=20,hasMore=False)

    def test_route_search_selection_and_status_do_not_accept_subject(self):
        with patch('src.csit_access.authority_client') as factory:
            upstream=factory.return_value;upstream.equipment_search.return_value=self.result
            response=self.client.get('/api/equipment/search?q=model')
            self.assertEqual(response.status_code,200)
            self.assertEqual(set(response.json()['items'][0]),{'equipmentId','equipmentName','model','checkedAtUtc'})
            upstream.equipment_search.assert_called_once_with(self.context.principal,'model',1,20)
            upstream.equipment_status.return_value=dict(**self.result['items'][0],isInUse=False,custodian='Synthetic keeper')
            self.assertEqual(self.client.get('/api/equipment/status?query=EQ-1').json()['items'][0]['in_use'],False)
            upstream.equipment_status.assert_called_once_with(self.context.principal,'EQ-1')
            for query in ['q=model&subject=other','q=a&q=b','q=model&page=1&page=2','q=model&instance_id=test','q=model&pageSize=1&pageSize=2']:
                self.assertEqual(self.client.get('/api/equipment/search?'+query).status_code,422)
            self.assertEqual(upstream.equipment_search.call_count,1)

    def test_unavailable_and_revoked_are_not_reported_as_empty(self):
        with patch('src.csit_access.authority_client') as factory:
            factory.return_value.equipment_search.side_effect=AccessDenied('KM_SOURCE_AUTHORITY_UNAVAILABLE')
            response=self.client.get('/api/equipment/search?q=model')
            self.assertEqual(response.status_code,503);self.assertNotIn('items',response.json())
            factory.return_value.equipment_search.side_effect=AccessDenied('KM_SUBJECT_REVOKED')
            self.assertEqual(self.client.get('/api/equipment/search?q=model').status_code,403)
            factory.return_value.equipment_search.side_effect=AccessDenied('KM_EQUIPMENT_QUERY_REQUIRED')
            self.assertEqual(self.client.get('/api/equipment/search?q=x').status_code,422)

    def test_anonymous_and_revoked_context_cannot_search(self):
        from src.km_control import ControlAuthenticationError
        with patch('src.web_api.instance_auth_routes.verify_entry_session',side_effect=ControlAuthenticationError('invalid')):
            self.assertEqual(self.client.get('/api/equipment/search?q=model').status_code,401)
        self.context=replace(self.context,verify_subject=lambda _:False)
        with patch('src.csit_access.authority_client') as factory:
            self.assertEqual(self.client.get('/api/equipment/search?q=model').status_code,403)
            factory.assert_not_called()


if __name__=='__main__':unittest.main()

class EquipmentDenialTests(unittest.TestCase):
    setUp=EquipmentSearchTests.setUp

    def test_explicit_business_forbidden_is_distinct_from_outage(self):
        self.search_code=403
        with self.assertRaisesRegex(AccessDenied,'KM_EQUIPMENT_ACCESS_DENIED'):self.client.equipment_search(self.who,'model')
        self.search_code=503
        with self.assertRaisesRegex(AccessDenied,'KM_SOURCE_AUTHORITY_UNAVAILABLE'):self.client.equipment_search(self.who,'model')
