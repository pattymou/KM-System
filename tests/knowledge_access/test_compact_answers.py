"""共用精簡回答、權威借用時間與原始檔名的合成檢查。"""
from dataclasses import replace
from datetime import datetime, timezone, timedelta
import copy
import unittest
from unittest.mock import patch

from src.csit_access import AuthorityClient
from src.knowledge_access import AccessDenied
from src.zone_pages.agent import grounding, ZoneAgent
from src.zone_pages.tools import equipment_answer, taipei_time
from tests.knowledge_access.test_authority import subject, Auth, Fence
from tests.knowledge_access import test_km_permissions


class CompactAnswerTests(unittest.TestCase):
    def test_los_structural_labels_do_not_count_as_claims(self):
        answer='結論：LOS模擬環境的直視路徑距離是3 m。[S1]\n\n**文件事實：**\nLOS連線描述為clear path 3 m。[S1]'
        result=grounding(answer,'',1,1,{'S1':'LOS clear path 3 m。'})
        self.assertEqual(result['summary']['claims'],2)
        self.assertEqual(result['summary']['claims_cited'],2)
        self.assertEqual(result['flagged'],[])
        for label in ['文件事實','操作流程','測試參數','注意事項','差異','無法確認事項']:
            self.assertEqual(grounding('## '+label+'\n'+answer,'',1,1,{'S1':'clear path 3 m'})['summary']['claims'],2)

    def test_heading_facts_bad_numbers_units_and_wrong_sources_still_fail(self):
        for answer in ['## LOS距離13 m。[S1]','LOS距離3 m。[S2]','LOS距離3 s。[S1]','LOS直視距離尚有其他額外限制。','## 差異為13 m。[S1]','## 無法確認事項：速度為13 Mbps。[S1]']:
            with self.subTest(answer=answer):
                self.assertEqual(grounding(answer,'',1,1,{'S1':'clear path 3 m','S2':'other path 13 m'})['status'],'insufficient')
        self.assertEqual(grounding('LOS距離3.0 m。 [S1]','',1,1,{'S1':'clear path 3 m'})['flagged'],[])

    def item(self, **change):
        return dict(equipmentId='EQ-1',equipmentName='合成設備',model='MODEL',isInUse=True,custodian='合成保管人',
                    checkedAtUtc=datetime.now(timezone.utc).isoformat(),borrowedUntilUtc='2026-12-10T04:00:00.123456+00:00',**change)

    def test_internal_and_rd_schemas_are_exact_and_no_legacy_fallback(self):
        client=AuthorityClient('https://csit.example.test',Auth(),Fence());self.addCleanup(client.close)
        internal=subject(roles='CsitStaff');external=subject()
        value=self.item()
        with patch.object(client,'verify',return_value=True),patch.object(client,'get',side_effect=lambda *a,**kw:copy.deepcopy(value)):
            self.assertEqual(client.equipment_status(internal,'EQ-1'),value)
            with self.assertRaises(AccessDenied):client.equipment_status(external,'EQ-1')
            value.pop('borrowedUntilUtc')
            self.assertNotIn('borrowedUntilUtc',client.equipment_status(external,'EQ-1'))
            with self.assertRaises(AccessDenied):client.equipment_status(internal,'EQ-1')
            for bad in [42,'2026-12-10T04:00:00','2026-12-10T12:00:00+08:00','invalid']:
                value['borrowedUntilUtc']=bad
                with self.subTest(bad=bad),self.assertRaises(AccessDenied):client.equipment_status(internal,'EQ-1')
            value['borrowedUntilUtc']=None
            self.assertIsNone(client.equipment_status(internal,'EQ-1')['borrowedUntilUtc'])
            value['currentUser']='PRIVATE'
            with self.assertRaises(AccessDenied):client.equipment_status(internal,'EQ-1')

    def test_table_taipei_unknown_unused_overdue_and_external(self):
        active=self.item();overdue={**active,'equipmentId':'EQ-2','equipmentName':'合成逾期','borrowedUntilUtc':'2020-01-01T00:00:00Z'}
        text=equipment_answer([active,overdue])
        self.assertIn('| 設備名稱 | 使用狀態 | 借用至 | 保管人 |',text)
        self.assertIn('2026/12/10 12:00',text);self.assertIn('使用中（逾期未還）',text)
        self.assertEqual(text.count('資料來源'),1);self.assertEqual(text.count('查核時間'),1)
        self.assertNotIn('.123456',text);self.assertNotIn('T04:00',text)
        self.assertIn('借用至：無法確認',equipment_answer([{**active,'borrowedUntilUtc':None}]))
        self.assertIn('借用至：—',equipment_answer([{**active,'isInUse':False,'borrowedUntilUtc':None}]))
        rd={k:v for k,v in active.items() if k!='borrowedUntilUtc'}
        self.assertNotIn('借用至',equipment_answer([rd,rd]));self.assertNotIn('逾期',equipment_answer([rd]))
        self.assertEqual(taipei_time('2026-12-10T04:00:00Z'),'2026/12/10 12:00')
        self.assertEqual(taipei_time('2026-12-10T04:00:00'),'無法確認')


class BorrowingRouteTests(unittest.TestCase):
    def setUp(self):test_km_permissions.BoundaryTests.setUp(self)

    def test_external_response_excludes_borrowing_even_if_adapter_is_wrong(self):
        value=CompactAnswerTests().item()
        with patch('src.csit_access.authority_client') as factory:
            factory.return_value.equipment_status.return_value=value
            response=self.client.get('/api/equipment/status?query=EQ-1')
        self.assertEqual(response.status_code,200)
        self.assertNotIn('borrowed_until',response.json()['items'][0])

    def test_internal_route_keeps_authoritative_end_across_both_instances(self):
        from src.km_permissions import Permissions
        import os
        self.context=replace(self.context,principal=subject(roles='CsitStaff'),permissions=Permissions(False,'user'))
        for instance in ['da40','test']:
            with patch.dict(os.environ,{'KM_INSTANCE_ID':instance}),patch('src.csit_access.authority_client') as factory:
                factory.return_value.equipment_status.return_value=CompactAnswerTests().item()
                result=self.client.get('/api/equipment/status?query=EQ-1')
                self.assertEqual(result.status_code,200)
                self.assertEqual(result.json()['items'][0]['borrowed_until'],'2026-12-10T04:00:00.123456Z')
