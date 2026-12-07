"""Focused navigation returns and owner/source-validated catalogue reuse."""
import asyncio
import unittest
from unittest.mock import patch
from fastapi import HTTPException, Response
from starlette.requests import Request
from src.knowledge_access import AccessContext, Principal, ResourceGrant, knowledge_scope
from src.csit_access import ResourceRef
from src.web_api import knowledge_browse as browse
from src.web_api.instance_auth_routes import safe_return_path


class Redis:
    def __init__(self): self.data={}
    def set(self,key,value,**kwargs): self.data[key]=value
    def get(self,key): return self.data.get(key)


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.identity={'sub':'fixture-owner','instance_id':'da40','role':'user','epoch':1}
        self.redis=Redis();self.active=True;self.subject_active=True;self.version='1'
        self.principal=Principal('https://id.example.test','fixture-sub','fixture','RD',frozenset({'RdApplicant'}),1,1)
        self.context=AccessContext(self.principal,lambda p:self.subject_active,
            lambda p,k,r:ResourceGrant(k,r,'shared','',self.active,True,True,self.version))
        self.context.register('source','1',ResourceRef('11111111-1111-4111-8111-111111111111',1,'VendorFile'))
        self.key='/api/knowledge/catalog?zone=all&page_size=1'
        self.result={'overview':{'sources':[{'count':3}]},'instance_id':'da40','documents':[]}
        with patch.object(browse.csit,'_redis',return_value=self.redis),knowledge_scope(self.context):
            self.context.require('source','1');browse._save_catalog_snapshot(self.identity,self.result,self.key)
        self.receipt=self.result['snapshot_id']
    def fetch(self,identity=None,key=None):
        request=Request({'type':'http','method':'GET','path':'/','headers':[]})
        request.state.km_identity=identity or self.identity
        context=AccessContext(self.principal,lambda p:self.subject_active,
            lambda p,k,r:ResourceGrant(k,r,'shared','',self.active,True,True,self.version))
        with patch.object(browse,'source_context',return_value=context),patch.object(browse.csit,'_redis',return_value=self.redis):
            return asyncio.run(browse.catalog_snapshot(self.receipt,request,Response(),key or self.key))
    def test_authorized_snapshot_returns_stats_without_internal_manifest(self):
        result=self.fetch();self.assertEqual(result['overview']['sources'][0]['count'],3)
        self.assertFalse(any(key.startswith('_authority') for key in result))
    def test_another_owner_or_instance_cannot_reuse_snapshot(self):
        for identity in [{**self.identity,'sub':'other'},{**self.identity,'instance_id':'test'}]:
            with self.assertRaises(HTTPException) as exc:self.fetch(identity)
            self.assertEqual(exc.exception.status_code,404)
    def test_revoked_source_discards_cached_content(self):
        self.active=False
        with self.assertRaises(HTTPException) as exc:self.fetch()
        self.assertEqual(exc.exception.status_code,409)
    def test_changed_generation_discards_cached_content(self):
        self.version='2'
        with self.assertRaises(HTTPException) as exc:self.fetch()
        self.assertEqual(exc.exception.status_code,409)
    def test_revoked_subject_cannot_reuse_snapshot(self):
        self.subject_active=False
        with self.assertRaises(HTTPException) as exc:self.fetch()
        self.assertEqual(exc.exception.status_code,403)
    def test_expired_receipt_requires_fresh_catalog(self):
        import time
        with patch.object(browse.time,'time',return_value=time.time()+601):
            with self.assertRaises(HTTPException) as exc:self.fetch()
        self.assertEqual(exc.exception.status_code,410)
    def test_different_catalog_filter_cannot_reuse_snapshot(self):
        with self.assertRaises(HTTPException) as exc:self.fetch(key=self.key+'&model=other')
        self.assertEqual(exc.exception.status_code,404)
    def test_home_and_known_zones_are_safe_returns(self):
        self.assertEqual(safe_return_path(None),'/hub/')
        for path in ['/hub/','/wifi8/','/zones/csit/','/zones/mobile/']:
            self.assertEqual(safe_return_path(path),path)
        for path in ['//other.example/','https://other.example/','/hub/?next=https://other.example','/hub/#documents','/unregistered/']:
            self.assertEqual(safe_return_path(path),'/hub/')
