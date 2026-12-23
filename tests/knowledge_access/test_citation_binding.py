"""Synthetic shared citation boundaries; no real model, account or database."""
from dataclasses import asdict
import json,unittest,uuid
from src.csit_access import ResourceRef,policy_hash
from src.knowledge_access import AccessDenied
from src.zone_pages.agent import ZoneAgent,grounding,citation_check,passage_evidence,TaskStore
from src.web_api.openai_compatible_client import RagBudget,RagBudgetExceeded,rag_budget
from tests.knowledge_access import test_phase4_rag as fixtures
from tests.knowledge_access.test_authority import policy


class CellBinding(unittest.TestCase):
    def test_neighbouring_cell_cannot_supply_missing_reference(self):
        g=grounding('| Metric | MODEL500 | MODEL700 |\n| --- | --- | --- |\n| Bias | 1.8 V | 3.3 V [S2] |','',2,2,{'S1':'Bias 1.8 V','S2':'Bias 3.3 V'})
        self.assertEqual(g['summary']['claims'],2);self.assertEqual(g['summary']['claims_cited'],1)
        self.assertTrue(any(f['kind']=='no_source' and '1.8 V' in f['text'] for f in g['flagged']))
    def test_wrong_cell_sources_cannot_pool_their_values(self):
        g=grounding('| Metric | A | B |\n| --- | --- | --- |\n| Bias | 3.3 V [S1] | 1.8 V [S2] |','',2,2,{'S1':'Bias 1.8 V','S2':'Bias 3.3 V'})
        self.assertEqual(g['status'],'insufficient');self.assertEqual(g['summary']['values_not_found'],2)
    def test_short_non_numeric_cell_still_needs_its_own_reference(self):
        g=grounding('| Mode | TCP | UDP [S2] |','',2,2,{'S1':'TCP','S2':'UDP'})
        self.assertEqual(g['summary']['claims'],2);self.assertTrue(any(f.get('text')=='TCP' for f in g['flagged']))
    def test_correct_cells_numeric_header_and_empty_cells(self):
        g=grounding('| Metric | MODEL500 | MODEL700 |\n| --- | --- | --- |\n| Bias | 1.8 V [S1] | 3.3 V [S2] |\n| Extra | — | N/A |','',2,2,{'S1':'Bias 1.8 V','S2':'Bias 3.3 V'})
        self.assertEqual(g['summary']['claims'],2);self.assertFalse(g['flagged'])
        self.assertTrue(grounding('| Bias 99 V | Value [S1] |\n| --- | --- |','',1,1,{'S1':'Bias 1.8 V'})['flagged'])
    def test_original_count_translation_is_not_silently_normalized(self):
        self.assertTrue(grounding('並行通道為17條。[S1]','',1,1,{'S1':'17 active channels'})['flagged'])
        self.assertFalse(grounding('並行通道為17 active channels。[S1]','',1,1,{'S1':'17 active channels'})['flagged'])
    def test_checker_uses_only_evidence_actually_shown_to_model(self):
        p={'content':'x'*701+'\nBias: 99 V'}
        self.assertEqual(citation_check('Bias: 99 V。[S1]',[p])['status'],'insufficient')
        p['compiled_summary']='Bias: 99 V'
        self.assertIn('99 V',passage_evidence(p));self.assertFalse(citation_check('Bias: 99 V。[S1]',[p])['flagged'])


class RepairBinding(unittest.TestCase):
    setUp=fixtures.RagTests.setUp
    def run_answer(self,replies,*,budget=None,callback=None,question='整理設備測試參數',direct=False):
        self.hit['chunk']['content']='Equipment: NOVA\nChannels: 17 active channels\nBias: 1.8 V\n'
        replies=iter(replies);self.calls=[];self.events=[];budget=budget or RagBudget()
        def complete(messages):
            budget.reserve(messages,512,0);self.calls.append(messages)
            value=next(replies)
            if isinstance(value,Exception):raise value
            if callback:callback(len(self.calls))
            return value
        with rag_budget(budget):
            result=ZoneAgent(self.catalog,complete).answer(task_id='binding',zone_label='設備',zone_names=['設備'],question='逐字引用設備' if direct else question,history=[],owner={'user_id':'u'},file_records={},emit=self.events.append)
        return result
    def test_one_correction_keeps_source_id_and_exact_count_text(self):
        r=self.run_answer(['並行通道為17條。[S1]','並行通道為17 active channels。[S1]'])
        self.assertEqual(len(self.calls),2);self.assertEqual(r['citation_repair']['status'],'corrected');self.assertFalse(r['grounding']['flagged'])
        self.assertTrue(r['citation_repair']['initial']['flagged']);self.assertEqual(r['citations'][0]['source_reference'],asdict(self.ref))
        self.assertEqual(''.join(e['text'] for e in self.events if e['type']=='delta'),r['answer_main'])
        self.assertIn('17 active channels',self.calls[1][1]['content']);self.assertIn('數值',self.calls[1][-1]['content'])
    def test_missing_comparison_cell_corrected_without_retrieval_or_renumbering(self):
        r=self.run_answer(['| Bias | 1.8 V |','| Bias | 1.8 V [S1] |'])
        self.assertEqual(self.search.call_count,1);self.assertEqual(r['citation_repair']['status'],'corrected');self.assertFalse(r['grounding']['flagged'])
    def test_two_source_correction_keeps_each_document_version_bound(self):
        other=ResourceRef(str(uuid.uuid4()),2,'VendorFile',None)
        self.policies[other.document_id,2,'VendorFile']=policy(other,owningDepartment='RD-A')
        self.context.register('other','doc:2',other)
        hit={'doc':{**self.doc,'_source_key':'other','revision_id':'doc:2'},'chunk':{'content':'Equipment: QUASAR\nBias: 3.3 V','location_label':'段落'},'score':1}
        self.search.return_value=[self.hit,hit]
        r=self.run_answer(['| Bias | 3.3 V [S1] | 1.8 V [S2] |','| Bias | 1.8 V [S1] | 3.3 V [S2] |'])
        self.assertEqual(r['citation_repair']['status'],'corrected')
        self.assertEqual([c['source_reference'] for c in r['citations']],[asdict(self.ref),asdict(other)])
        self.assertEqual(len(r['_authority_sources']),2)
    def test_already_valid_answer_uses_one_call(self):
        r=self.run_answer(['Bias: 1.8 V。[S1]'])
        self.assertEqual(len(self.calls),1);self.assertEqual(r['citation_repair']['status'],'not_needed')
    def test_rejected_correction_retains_original_and_real_warning(self):
        original='Bias: 99 V。[S1]';r=self.run_answer([original,'Bias: 88 V。[S1]'])
        self.assertNotIn('99 V',r['answer_main']);self.assertNotIn('88 V',r['answer_main']);self.assertEqual(r['citation_repair']['status'],'rejected');self.assertTrue(r['grounding']['flagged'])
        self.assertEqual(len(self.calls),2)
    def test_unknown_reference_is_not_accepted_as_success(self):
        r=self.run_answer(['Bias: 99 V。[S1]','Bias: 1.8 V。[S999]'])
        self.assertEqual(r['citation_repair']['status'],'rejected');self.assertTrue(r['grounding']['flagged'])
    def test_no_third_call_when_planning_already_spent_budget(self):
        budget=RagBudget();budget.reserve([],512,0)
        r=self.run_answer(['Bias: 99 V。[S1]'],budget=budget)
        self.assertEqual(len(self.calls),1);self.assertEqual(r['budget']['model_attempts'],2)
        self.assertEqual(r['citation_repair']['status'],'skipped_budget');self.assertTrue(r['grounding']['flagged'])
    def test_oversized_correction_does_not_relax_prompt_budget(self):
        original='說明'*20000+'\nBias: 99 V。[S1]'
        r=self.run_answer([original]);self.assertEqual(len(self.calls),1);self.assertEqual(r['citation_repair']['status'],'skipped_budget')
    def test_model_outage_preserves_original_warning(self):
        r=self.run_answer(['Bias: 99 V。[S1]',RuntimeError('synthetic outage')])
        self.assertEqual(r['citation_repair']['status'],'unavailable');self.assertTrue(r['grounding']['flagged'])
    def test_revocation_before_correction_blocks_answer(self):
        def revoke(call):
            if call==1:
                p=self.policies[self.ref.document_id,1,'VendorFile'];p['isRevoked']=True;p['policyHash']=policy_hash(p)
        with self.assertRaises(AccessDenied):self.run_answer(['Bias: 99 V。[S1]'],callback=revoke)
        self.assertEqual(len(self.calls),1);self.assertFalse(any(e['type']=='delta' for e in self.events))
    def test_revocation_during_correction_blocks_answer(self):
        def revoke(call):
            if call==2:
                p=self.policies[self.ref.document_id,1,'VendorFile'];p['isRevoked']=True;p['policyHash']=policy_hash(p)
        with self.assertRaises(AccessDenied):self.run_answer(['Bias: 99 V。[S1]','Bias: 1.8 V。[S1]'],callback=revoke)
        self.assertFalse(any(e['type']=='delta' for e in self.events))
    def test_overall_deadline_is_not_extended_for_correction(self):
        ticks=[0];budget=RagBudget(clock=lambda:ticks[0])
        def expire(call):
            if call==2:ticks[0]=91
        with self.assertRaises(RagBudgetExceeded):self.run_answer(['Bias: 99 V。[S1]','Bias: 1.8 V。[S1]'],budget=budget,callback=expire)
        self.assertFalse(any(e['type']=='delta' for e in self.events))
    def test_direct_quotes_stay_zero_model_calls(self):
        r=self.run_answer([],direct=True)
        self.assertEqual(self.calls,[]);self.assertIsNone(r['citation_repair'])
    def test_repaired_result_recovery_still_revalidates_original_dependency(self):
        r=self.run_answer(['Bias: 99 V。[S1]','Bias: 1.8 V。[S1]']);store=TaskStore(fixtures.Redis());store.save('binding',r)
        self.assertEqual(store.get('binding',owner={'user_id':'u'})['answer_main'],r['answer_main'])
        self.assertIsNone(store.get('binding',owner={'user_id':'other'}))
        p=self.policies[self.ref.document_id,1,'VendorFile'];p['isRevoked']=True;p['policyHash']=policy_hash(p)
        with self.assertRaises(AccessDenied):store.get('binding',owner={'user_id':'u'})
