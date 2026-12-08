"""恢復導引的薄介接檢查：沿原分類器，全部合成來源與離線模型。"""
import asyncio
import json
import runpy
from contextlib import contextmanager
from types import SimpleNamespace
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch, Mock
from fastapi import HTTPException
from src.web_api import keeper_routes as keeper, llm_profiles
from src.knowledge_access import AccessDenied


class KeeperRestore(TestCase):
    def route(self, payload, readable=('wifi',), failure=False):
        @contextmanager
        def sources(*args,**kwargs):
            if failure: raise AccessDenied('KM_SOURCE_AUTHORITY_UNAVAILABLE')
            yield [{'_zone_id':zone,'title':'fixture document','classification_values':{}} for zone in readable],{},[]
        complete=lambda messages:json.dumps(payload,ensure_ascii=False)
        registry=Mock();registry.complete_for.return_value=(complete,SimpleNamespace(id='fixture',label='離線測試'))
        request=SimpleNamespace(state=SimpleNamespace(km_identity={'sub':'fixture-owner','instance_id':'test'}))
        from src.web_api import knowledge_browse
        with patch.object(keeper,'_allow',return_value=True),patch.object(llm_profiles,'get_registry',return_value=registry),patch.object(knowledge_browse,'_readable',sources),patch.object(knowledge_browse,'_overview',return_value={'zones':[]}):
            value=asyncio.run(keeper.keeper_route(keeper.RouteBody(question='WiFi 技術詢問'),request))
        registry.complete_for.assert_called_once_with(None,'hub','keeper',owner='fixture-owner')
        return value

    def test_single_readable_candidate_keeps_original_route(self):
        value=self.route({'intent':'route','zones':[{'id':'wifi','reason':'技術範圍'}]})
        self.assertEqual([z['id'] for z in value['zones']],['wifi'])
        self.assertEqual(value['authorized_zones'],['wifi'])
        self.assertEqual(value['zones'][0]['url'],'/wifi8/')
        self.assertIsNone(value['clarify'])

    def test_unreadable_suggestion_is_removed_without_guessing_a_new_destination(self):
        value=self.route({'intent':'route','zones':[{'id':'csit','reason':'測試報告'}]})
        self.assertEqual(value['zones'],[])
        self.assertTrue(value['clarify'])
        self.assertEqual([z['id'] for z in value['all_zones']],['wifi'])

    def test_multiple_candidates_and_unclear_choices_stay_readable(self):
        value=self.route({'intent':'route','zones':[{'id':'wifi'},{'id':'mobile'}]},('wifi','mobile'))
        self.assertEqual(len(value['zones']),2)
        value=self.route({'intent':'help'},('wifi',))
        self.assertEqual([z['id'] for z in value['all_zones']],['wifi'])

    def test_no_readable_source_never_returns_a_navigation_target(self):
        value=self.route({'intent':'route','zones':[{'id':'wifi'}]},())
        self.assertEqual(value['authorized_zones'],[])
        self.assertEqual(value['zones'],[])
        self.assertEqual(value['all_zones'],[])

    def test_authority_failure_remains_explicit(self):
        with self.assertRaises(HTTPException) as caught:self.route({},failure=True)
        self.assertEqual(caught.exception.status_code,403)
        self.assertEqual(caught.exception.detail,'KM_SOURCE_AUTHORITY_UNAVAILABLE')

    def test_original_guide_pointer_uncertainty_and_no_answer_rules(self):
        original=runpy.run_path(str(Path(__file__).parents[1]/'keeper/test_routing.py'))
        for name in ['test_without_a_model_the_keywords_still_give_a_pointer','test_nothing_matching_asks_back_and_lists_every_island','test_the_keeper_never_carries_an_answer_from_the_model','test_a_seminar_question_always_lists_at_least_two_candidate_zones_and_says_they_are_candidates']:
            with self.subTest(original=name):original[name]()
