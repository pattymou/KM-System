"""An authoritative policy absence denies one source; an outage still aborts."""
import unittest
from unittest.mock import Mock, patch
import httpx
from src.csit_access import AuthorityClient, ResourceRef
from src.knowledge_access import AccessDenied, knowledge_scope
from src.zone_pages.catalog import _permitted
from test_authority import Auth, Fence, policy, fixture_context, subject

REF=ResourceRef('11111111-1111-4111-8111-111111111111',1,'VendorFile')
PROBLEM={'type':'https://tools.ietf.org/html/rfc9110#section-15.5.5','title':'Not Found','status':404}

class MissingPolicyTests(unittest.TestCase):
    def client(self,status=404,headers=None,body=None):
        return AuthorityClient('https://csit.example.test',Auth(),Fence(),httpx.MockTransport(lambda req:httpx.Response(status,json=body if body is not None else PROBLEM,headers=headers or {'Cache-Control':'no-store','Content-Type':'application/problem+json'})))
    def test_uncached_canonical_policy_404_denies_exact_source(self):
        c=self.client()
        with self.assertRaises(AccessDenied) as exc:c.policy(REF)
        self.assertEqual(str(exc.exception),'KM_SOURCE_ACCESS_DENIED');self.assertFalse(c.fence.values)
    def test_identity_404_is_not_a_document_denial(self):
        with self.assertRaises(AccessDenied) as exc:self.client().identity(REF.document_id)
        self.assertEqual(str(exc.exception),'KM_SOURCE_AUTHORITY_UNAVAILABLE')
    def test_auth_and_service_errors_remain_fail_closed(self):
        for status in [401,403,429,500,502,503]:
            with self.subTest(status=status),self.assertRaises(AccessDenied) as exc:self.client(status).policy(REF)
            self.assertEqual(str(exc.exception),'KM_SOURCE_AUTHORITY_UNAVAILABLE')
    def test_cached_or_noncanonical_404_is_unavailable(self):
        for headers,body in [({'Cache-Control':'public','Content-Type':'application/problem+json'},PROBLEM),({'Cache-Control':'no-store','Age':'1','Content-Type':'application/problem+json'},PROBLEM),({'Cache-Control':'no-store','Content-Type':'application/json'},PROBLEM),({'Cache-Control':'no-store','Content-Type':'application/problem+json'},{'status':404})]:
            with self.subTest(headers=headers),self.assertRaises(AccessDenied) as exc:self.client(headers=headers,body=body).policy(REF)
            self.assertEqual(str(exc.exception),'KM_SOURCE_AUTHORITY_UNAVAILABLE')
    def test_valid_policy_still_requires_signature_and_lineage(self):
        c=self.client(200,{'Cache-Control':'no-store'},policy(REF))
        self.assertEqual(c.policy(REF)['documentId'],REF.document_id)
        c=self.client(200,{'Cache-Control':'no-store'},policy())
        with self.assertRaises(AccessDenied) as exc:c.policy(REF)
        self.assertEqual(str(exc.exception),'KM_SOURCE_POLICY_INVALID')
    def test_catalog_filters_only_the_denied_source_and_propagates_outage(self):
        context=Mock();context.require.side_effect=[AccessDenied('KM_SOURCE_ACCESS_DENIED'),Mock(),AccessDenied('KM_SOURCE_AUTHORITY_UNAVAILABLE')]
        with patch('src.zone_pages.catalog.current_access',return_value=context):
            self.assertFalse(_permitted('missing','1'));self.assertTrue(_permitted('valid','1'))
            with self.assertRaises(AccessDenied):_permitted('outage','1')

    def test_duplicate_denied_chunks_never_read_content_or_repeat_policy(self):
        from types import SimpleNamespace
        from src.zone_pages.catalog import ZoneCatalog
        from src.knowledge_access import AccessContext, ResourceGrant
        valid=ResourceRef('22222222-2222-4222-8222-222222222222',1,'VendorFile')
        def point(ref,n):return SimpleNamespace(id=n,payload={'document_id':ref.document_id,'document_version':1,'source_type':'VendorFile','source_entity_id':ref.document_id,'topic_zone':'產品驗證專區'})
        denied,good=point(REF,1),point(valid,2);checks=[]
        def resolve(who,key,rev):
            checks.append(key)
            if REF.document_id in key:raise AccessDenied('KM_SOURCE_ACCESS_DENIED')
            return ResourceGrant(key,rev,'shared','',True,True,True,'1')
        context=AccessContext(subject(),lambda who:True,resolve)
        q=Mock();q.retrieve.return_value=[good]
        catalog=ZoneCatalog(q,Mock(),sources=[('fixture',None,'content',[])])
        with knowledge_scope(context),patch.object(catalog,'_points',return_value=iter([denied,denied,good])):
            result=catalog.documents(['產品驗證專區'])
        self.assertEqual(len(result),1);self.assertEqual(q.retrieve.call_count,1)
        self.assertEqual(sum(REF.document_id in key for key in checks),1)

    def test_existing_standalone_deep_links_survive_safe_entry(self):
        from src.web_api.instance_auth_routes import safe_return_path
        for value in ['/zones/csit/rca.html','/legacy/','/legacy/index.html','/hub/islands.html','/wifi8-import.html']:
            self.assertEqual(safe_return_path(value),value)
        for value in ['//other.example/','/zones/csit/rca.html?outside=true','/unregistered/']:
            self.assertEqual(safe_return_path(value),'/hub/')
