"""Isolated, invented technical properties; no service/data access."""
import copy,unittest
from unittest.mock import Mock,patch
from src.document_intelligence import understand,compile_document,chunk_understanding,compiled_properties
from src.zone_pages.facts import extract_fact
from src.zone_pages.agent import grounding,ZoneAgent
from src.zone_pages.planning import query_plan
from tests.knowledge_access import test_phase4_rag as fixtures

REF={'document_id':'isolated-source','version':3,'source_type':'VendorFile','source_entity_id':None}
def passage(text,**kw):return dict(content=text,source_reference=REF,evidence_kind='document_fact',analysis_eligible=True,**kw)
def compiled(text):
    a=understand(text,locations=[{'start':0,'end':len(text),'page':7}]);a['compiled']=compile_document(a,REF,'a'*64)
    return chunk_understanding(a,0,len(text),text)

class GenericProperties(unittest.TestCase):
    def test_unknown_labels_numeric_text_units_and_full_versions(self):
        for label,value in [('Oscillator drift','-4.2 ppm'),('Holdoff','15 µs'),('Carrier','2.4 GHz'),('Bias','1.8 V'),('Drain','12 mA'),('Thermal limit','85 °C'),('Delivery','94 Mbps'),('Error ratio','0.3 %'),('Encoding','OFDM'),('Firmware','2.4.19'),('Modulation family','custom-Q')]:
            text=f'Equipment: SYNTH-NOVA\n{label}: {value}\n'
            with self.subTest(label=label):
                for use_compiled in [False,True]:
                    p=passage(text)
                    if use_compiled:p['_compiled_properties']=compiled_properties(compiled(text),text,REF)
                    r=extract_fact(f'SYNTH-NOVA 的 {label} 是多少？',[p]);self.assertIsNotNone(r)
                    row=r['candidates'][0];self.assertEqual(row['raw_value'],value);self.assertEqual(row['source'],REF)
                    self.assertEqual(row['quote'],f'{label}: {value}')
                    self.assertEqual(r['method'],'validated_compiled_properties' if use_compiled else 'bounded_original_fields')
                    self.assertFalse(grounding(r['answer'],'',1,1,{'S1':text})['flagged'])
    def test_compiled_scope_digest_and_old_artifacts(self):
        text='Model: SYNTH-NOVA\nEncoding: OFDM\n';ann=compiled(text)
        self.assertTrue(compiled_properties(ann,text,REF))
        self.assertIsNone(compiled_properties(ann,text+'x',REF))
        self.assertIsNone(compiled_properties(ann,text,{**REF,'version':4}))
        old=copy.deepcopy(ann);old['compiled'].pop('property_schema');self.assertIsNone(compiled_properties(old,text,REF))
        tampered=copy.deepcopy(ann);tampered['properties'][0]['evidence']['start']+=1
        self.assertIsNone(compiled_properties(tampered,text,REF))
        malformed=copy.deepcopy(ann);malformed['properties'][0]['evidence']='invalid'
        self.assertIsNone(compiled_properties(malformed,text,REF))
    def test_conditions_conflicts_versions_and_no_implicit_conversion(self):
        def p(value='10 ms',extra=''):return passage('Equipment: SYNTH-NOVA\nDelay ceiling: '+value+'\n'+extra)
        q='SYNTH-NOVA Delay ceiling 是多少？'
        self.assertIsNone(extract_fact(q,[p(extra='Condition: indoor')]))
        self.assertIsNotNone(extract_fact(q+' indoor',[p(extra='Condition: indoor')]))
        for rows in [[p(),p('12 ms')],[p(),p('0.01 s')],[p('3 mW'),p('3 MW')],[p(extra='Firmware: v1'),p(extra='Firmware: v2')],[p('unknown')],[p('approximately 10 ms')],[p(extra='Equipment: SYNTH-OTHER')]]:
            self.assertIsNone(extract_fact(q,rows))
        self.assertIsNone(extract_fact('比較'+q,[p()]))
        self.assertIsNone(extract_fact(q,[{**p(),'analysis_eligible':False}]))
        self.assertIsNone(extract_fact(q,[{**p(),'source_reference':None}]))
        self.assertIsNone(extract_fact(q,[passage('Equipment: SYNTH-NOVA\n# Chamber setup\nDelay ceiling: 10 ms\n# Other setup\nDelay ceiling: 10 ms')]))
    def test_chunk_inherits_document_entity_and_page_without_reanalysis(self):
        text='Equipment: SYNTH-NOVA\nEncoding: OFDM\n';start=text.index('Encoding')
        a=understand(text,locations=[{'start':0,'end':len(text),'page':4}]);a['compiled']=compile_document(a,REF)
        ann=chunk_understanding(a,start,len(text),text[start:]);rows=compiled_properties(ann,text[start:],REF)
        p=passage(text[start:],_compiled_properties=rows)
        with patch('src.document_intelligence.understand',side_effect=AssertionError('must reuse ingestion analysis')):
            r=extract_fact('SYNTH-NOVA Encoding 是什麼？',[p])
        self.assertEqual(r['candidates'][0]['location']['location']['page'],4)
    def test_unknown_scope_and_untranslated_labels_use_rag(self):
        self.assertIsNone(extract_fact('SYNTH-NOVA 延遲是多少？',[passage('Equipment: SYNTH-NOVA\nDelay ceiling: 10 ms')]))
        self.assertIsNone(extract_fact('SYNTH-NOVA Encoding 是什麼？',[passage('Encoding: OFDM')]))
    def test_generic_fact_question_skips_model_planning(self):
        model=Mock(side_effect=AssertionError('not needed'))
        self.assertEqual(query_plan('SYNTH-NOVA Oscillator drift 是多少？',complete=model)['tools'],['qdrant'])
        model.assert_not_called()
    def test_markdown_key_value_representation(self):
        r=extract_fact('SYNTH-NOVA Framing 是什麼？',[passage('| Equipment | SYNTH-NOVA |\n| Framing | differential |')])
        self.assertIsNotNone(r)

    def test_bounded_analysis_cannot_hide_a_second_entity(self):
        from src.document_intelligence import MAX_OBSERVATIONS
        text='Equipment: SYNTH-NOVA\n'+''.join(f'Field-{i}: text\n' for i in range(MAX_OBSERVATIONS))+'Equipment: SYNTH-OTHER\n'
        self.assertIsNone(extract_fact('SYNTH-NOVA Field-0 是什麼？',[passage(text)]))

class GroundingFormats(unittest.TestCase):
    def test_identifier_digits_do_not_turn_table_header_into_a_fact(self):
        answer='| Field | MODEL500 | NOVA700 |\n| --- | --- | --- |\n| Coding | OFDM [S1] | OFDM [S2] |'
        g=grounding(answer,'',2,2,{'S1':'Coding OFDM','S2':'Coding OFDM'})
        self.assertEqual(g['summary']['claims'],1);self.assertFalse(g['flagged'])

    def test_numeric_table_heading_is_still_an_assertion(self):
        self.assertTrue(grounding('| Bias 99 V | Value |\n| --- | --- |','',1,1,{'S1':'Bias 1.8 V'})['flagged'])

    def test_titles_and_table_header_not_counted_but_real_rows_are(self):
        a='### SYNTH-NOVA 操作流程\n| 項目 | 設定 |\n| --- | --- |\n| Bias | 1.8 V [S1] |'
        g=grounding(a,'',1,1,{'S1':'Bias: 1.8 V'})
        self.assertEqual(g['summary']['claims'],1);self.assertFalse(g['flagged'])
    def test_wrong_units_sign_versions_sources_and_missing_real_claim_still_warn(self):
        for answer,source in [('Bias 1.8 A。[S1]','Bias 1.8 V'),('Drift 4.2 ppm。[S1]','Drift -4.2 ppm'),('Firmware 2.4.2。[S1]','Firmware 2.4.1'),('Firmware v2.4.2。[S1]','Firmware v2.4.1'),('Firmware V2.4.1_new。[S1]','Firmware V2.4.1_old'),('Power 3 mW。[S1]','Power 3 MW'),('### 距離是9 m [S1]','距離3 m'),('Encoding is OFDM','Encoding OFDM')]:
            with self.subTest(answer=answer):self.assertTrue(grounding(answer,'',1,1,{'S1':source})['flagged'])
        self.assertTrue(grounding('10 streams。[S1]','',2,2,{'S1':'duration 60 s','S2':'10 streams'})['flagged'])

class AgentFastPath(unittest.TestCase):
    setUp=fixtures.RagTests.setUp
    # Inherit source ACL integration cases, with a genuinely generic property query.
    def test_revoked_source_cannot_take_generic_path(self):
        from src.knowledge_access import AccessDenied
        from src.csit_access import policy_hash
        def revoked(*args,**kwargs):
            policy=self.policies[self.ref.document_id,1,'VendorFile'];policy['isRevoked']=True;policy['policyHash']=policy_hash(policy)
            return [self.hit]
        self.hit['chunk']['content']='Model: MODEL-A\nEncoding: OFDM\n';self.search.side_effect=revoked
        with self.assertRaises(AccessDenied):
            ZoneAgent(self.catalog,self.model).answer(task_id='r',zone_label='RF',zone_names=['RF'],question='MODEL-A Encoding 是什麼？',history=[],owner={'user_id':'u'},file_records={},emit=lambda e:None)
        self.model.assert_not_called()

    def test_generic_path_revalidates_and_uses_no_model(self):
        self.hit['chunk']['content']='Model: MODEL-A\nEncoding: OFDM\n'
        a=understand(self.hit['chunk']['content']);a['compiled']=compile_document(a,__import__('dataclasses').asdict(self.ref))
        self.hit['chunk']['document_intelligence']=chunk_understanding(a,0,len(self.hit['chunk']['content']),self.hit['chunk']['content'])
        r=ZoneAgent(self.catalog,self.model).answer(task_id='g',zone_label='RF',zone_names=['RF'],question='MODEL-A Encoding 是什麼？',history=[],owner={'user_id':'u'},file_records={},emit=lambda e:None)
        self.model.assert_not_called();self.assertEqual(r['fact_extraction']['method'],'validated_compiled_properties')
        self.assertFalse(r['grounding']['flagged']);self.assertTrue(self.context.dependencies)
