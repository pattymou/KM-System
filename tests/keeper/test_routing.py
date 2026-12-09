"""合成分類器測試；不呼叫模型、不查真實資料。"""
import json
from datetime import datetime
from unittest import TestCase
from zoneinfo import ZoneInfo
from src.keeper import routing


def model(operation='unknown', zones=(), **extra):
    return lambda messages: json.dumps(dict(intent='route', operation=operation, zones=[{'id': z} for z in zones], **extra))


def broken(messages):
    raise RuntimeError('synthetic outage')


class KeeperIntent(TestCase):
    def ids(self, out): return [z['id'] for z in out['zones']]

    def test_operations_override_nouns_and_wrong_model_destinations(self):
        cases=[('LOS的環境明天下午是否有被預約','equipment','reservation_availability'),('LOS 明天下午是否被預約','equipment','reservation_availability'),
               ('LOS 環境如何架設','lab','lab_setup'),('LOS Throughput 測試結果','csit','test_report'),
               ('Chariot 目前有人使用嗎','equipment','equipment_live_status'),
               ('WiFi 7 與 WiFi 8 的差異','wifi','technical_knowledge'),
               ('比較兩份測試報告','csit','test_report'),('查詢某機種的驗證進度','csit','case_progress'),
               ('設備保管人是誰','equipment','equipment_live_status')]
        for q,z,op in cases:
            for complete in (None, broken, model('technical_knowledge',['wifi','csit','equipment'])):
                with self.subTest(q=q, complete=complete):
                    out=routing.route(q,complete)
                    self.assertEqual(self.ids(out),[z]);self.assertEqual(out['understanding']['operation'],op)

    def test_renamed_objects_and_varied_operations_are_generic(self):
        for noun in ('Alpha Chamber','機房資源B','MODEL-X900'):
            for tail,zone in [('明天上午是否被預約','equipment'),('環境如何搭建','lab'),('測試結果','csit'),('現在有人使用嗎','equipment')]:
                self.assertEqual(self.ids(routing.route(noun+tail,None)),[zone])

    def test_unknown_technology_asks_instead_of_inventing_equipment_route(self):
        for q in ('Chariot 測試方法','LOS 與 NLOS 的差異','某場研討會講義'):
            out=routing.route(q,None);self.assertEqual(out['zones'],[]);self.assertTrue(out['clarify'])
        out=routing.route('Chariot 測試方法',model('test_method',['equipment']))
        self.assertEqual(self.ids(out),['equipment'])

    def test_semantic_model_handles_unlisted_phrasing(self):
        out=routing.route('Alpha chamber 下週二那段時間還排得進去嗎',model('reservation_availability',['lab']))
        self.assertEqual(self.ids(out),['equipment']);self.assertEqual(out['decision_trace']['operation_source'],'model')

    def test_live_lookup_does_not_call_document_index(self):
        def forbidden(q): self.fail('live operation must not query document metadata')
        out=routing.route('MODEL-X900 明天下午是否被預約',None,entity_zones=forbidden)
        self.assertEqual(self.ids(out),['equipment']);self.assertFalse(out['decision_trace']['entity_lookup_used'])

    def test_entity_is_supplementary_after_intent_not_early_return(self):
        calls=[]
        out=routing.route('MODEL-X900',lambda m: calls.append(m) or json.dumps({'intent':'route','zones':[]}),entity_zones=lambda q:[{'id':'cert','count':2}])
        self.assertEqual(len(calls),1);self.assertEqual(self.ids(out),['cert'])
        out=routing.route('MODEL-X900 測試報告',model(zones=['wifi']),entity_zones=lambda q:[{'id':'wifi','count':99}])
        self.assertEqual(self.ids(out),['csit'])

    def test_no_padding_seminar_and_valid_domain_candidates(self):
        self.assertEqual(self.ids(routing.route('5G 研討會講義',None)),['mobile'])
        out=routing.route('WiFi 與 5G 差異',None)
        self.assertEqual(set(self.ids(out)),{'wifi','mobile'});self.assertTrue(out['clarify'])

    def test_admission_denial_does_not_substitute_unrelated_zone(self):
        out=routing.route('環境如何建置',model(zones=['wifi']),allowed_zone_ids=['wifi','equipment'])
        self.assertEqual(out['intent'],'denied');self.assertEqual(out['zones'],[])
        self.assertEqual(out['decision_trace']['candidates_before_permissions'],['lab'])
        self.assertEqual(out['decision_trace']['candidates_after_permissions'],[])

    def test_external_booking_is_denied_but_safe_status_remains(self):
        for q in ('儀器明天下午是否被預約','設備操作手冊'):
            out=routing.route(q,None,allowed_zone_ids=['equipment'],external=True)
            self.assertEqual(out['intent'],'denied');self.assertFalse(out['zones'])
        out=routing.route('設備保管人是誰',None,allowed_zone_ids=['equipment'],external=True)
        self.assertEqual(self.ids(out),['equipment']);self.assertEqual(out['capability']['status'],'available')

    def test_booking_limits_not_current_usage_or_fabricated_availability(self):
        out=routing.route('環境明天下午是否被預約',None)
        self.assertEqual(out['capability']['status'],'unavailable');self.assertIn('不能代替預約查詢',out['answer'])
        self.assertEqual(out['understanding']['data_kind'],'live_business');self.assertEqual(out['understanding']['object_kind'],'environment')
        self.assertNotIn('未被預約',out['answer'])

    def test_relative_time_is_explicit_local_and_never_invents_slot_bounds(self):
        out=routing.route('環境明天下午是否被預約',None,now=datetime(2026,12,31,23,tzinfo=ZoneInfo('Asia/Taipei')))
        self.assertEqual({k:v for k,v in out['understanding']['time'].items() if k!='context'},{'text':'明天下午','date':'2027-01-01','period':'下午','timezone':'Asia/Taipei'})
        self.assertIsNone(out['understanding']['time']['context']['query_start_utc'])
        self.assertFalse(out['understanding']['time']['context']['period_resolved'])
        self.assertNotIn('start',out['understanding']['time'])

    def test_model_failure_and_invalid_payload_have_observable_fallback(self):
        for complete in (broken,lambda m:'{bad',lambda m:'[]',lambda m:'{"intent":"invented"}'):
            out=routing.route('環境如何建置',complete)
            self.assertEqual(out['mode'],'fallback');self.assertFalse(out['decision_trace']['llm_ok']);self.assertTrue(out['decision_trace']['llm_error'])
            self.assertEqual(self.ids(out),['lab'])

    def test_untrusted_model_answers_entities_and_urls_not_forwarded(self):
        raw=lambda m:json.dumps({'intent':'route','zones':[{'id':'wifi','url':'https://evil.test','reason':'secret answer 12.5'}], 'entity':'invented secret', 'answer':'secret answer 12.5','time_text':'invented date'})
        out=routing.route('WiFi 概念',raw)
        text=json.dumps(out,ensure_ascii=False)
        self.assertNotIn('12.5',text);self.assertNotIn('evil.test',text);self.assertNotIn('invented secret',text)
        self.assertEqual(out['zones'][0]['url'],'/wifi8/')

    def test_catalogue_complete_and_status_honest(self):
        config=routing._config();self.assertEqual(len(config['zones']),9)
        for cap in config['capabilities'].values():
            self.assertTrue(cap['zones']);self.assertIn(cap['status'],('available','unavailable','source_acl'))
        self.assertEqual(config['capabilities']['reservation_availability']['status'],'unavailable')

    def test_help_and_news_do_not_claim_source_counts(self):
        help_out=routing.route('如何使用',lambda m:json.dumps({'intent':'help'}),allowed_zone_ids=['wifi'])
        self.assertEqual(self.ids({'zones':help_out['all_zones']}),['wifi'])
        out=routing.route('有什麼最新動態',lambda m:json.dumps({'intent':'news','zones':[]}),stats={'wifi':{'week':999}})
        self.assertNotIn('999',out['answer']);self.assertEqual(out['zones'],[])
