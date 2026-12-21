"""Contracts reproduced during internal real-RAG acceptance; no live services."""
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
import test_phase4_rag as fixtures
from src.zone_pages.agent import grounding


class AcceptanceDefects(unittest.TestCase):
    setUp=fixtures.RagTests.setUp

    def test_structural_compact_headings_are_not_uncited_facts(self):
        answer='\n'.join('## '+v for v in ['測試結果比較表','AI 工程分析','建議驗證方向','工程結論'])+'\nPower: 23 dBm。[S1]'
        checked=grounding(answer,'Power: 23 dBm',1,1,{'S1':'Power: 23 dBm'})
        self.assertEqual(checked['summary']['claims'],1)
        self.assertEqual(checked['status'],'source_referenced')
        self.assertEqual(grounding('## 工程結論：Power 99 dBm [S1]','',1,1,{'S1':'Power: 23 dBm'})['status'],'insufficient')

    def test_web_download_does_not_import_worker_client(self):
        from src.web_api import zone_routes as routes
        import builtins
        real_import=builtins.__import__
        def web_import(name,*args,**kwargs):
            if name.endswith('doclib_client'):raise ModuleNotFoundError('Worker module absent from Web image')
            return real_import(name,*args,**kwargs)
        remote=Mock();reply=Mock();reply.status_code=200;reply.iter_bytes.return_value=[b'original document']
        remote.http.stream.return_value.__enter__=Mock(return_value=reply)
        remote.http.stream.return_value.__exit__=Mock(return_value=False)
        remote.base='https://source.example.test'
        with patch.object(routes,'_identity'),patch.object(routes,'_zone',return_value=('equipment','設備',[])),patch.object(routes,'_doc',return_value=self.doc),patch('src.csit_access.authority_client',return_value=remote),patch('builtins.__import__',side_effect=web_import):
            result=asyncio.run(routes.zone_document_download('equipment','doc:1',SimpleNamespace()))
        self.assertEqual(result.body,b'original document')
        self.assertIn('/vendor-files/',remote.http.stream.call_args.args[1])

    def test_revoked_source_never_opens_download_transport(self):
        from src.web_api import zone_routes as routes
        from src.csit_access import policy_hash
        from src.knowledge_access import AccessDenied
        p=self.policies[self.ref.document_id,1,'VendorFile'];p['isRevoked']=True;p['policyHash']=policy_hash(p)
        with patch.object(routes,'_identity'),patch.object(routes,'_zone',return_value=('equipment','設備',[])),patch.object(routes,'_doc',return_value=self.doc),patch('src.csit_access.authority_client') as remote:
            with self.assertRaises(AccessDenied):asyncio.run(routes.zone_document_download('equipment','doc:1',SimpleNamespace()))
        remote.assert_not_called()
