"""Source evidence, existing-store projection and retry scope; no external calls."""
import json
from types import SimpleNamespace
from unittest.mock import Mock,MagicMock
from src.document_intelligence import understand,evidence,comparison,chunk_understanding,remap_locations
from src.csit_integration_v1.doclib_metadata import clean_semantic
from src.csit_integration_v1.pipeline import Extraction,enrich_extraction,stable_id
from src.csit_integration_v1.doclib_pipeline import DocLibQdrantWriter
from src.csit_integration_v1.writers import Neo4jWriter

TEXT='# RF 測試\n型號: MODEL-A\n測試條件: 25 °C\nThroughput: >= 100 Mbps\n測試結果: PASS\n異常: timeout\n解決: reconnect\n限制: 僅限室內\nMODEL-A supports 802.11ax\n'

def test_facts_preserve_quote_offsets_section_page_and_inference_separation():
    a=understand(TEXT,{'summary':'推論不得當事實','relations':[{'source':'MODEL-A','predicate':'supports','target':'802.11ax','quote':'MODEL-A supports 802.11ax'}]},[{'start':0,'end':len(TEXT),'kind':'pdf_page','page':3}])
    assert a['sections'][0]['title']=='RF 測試'
    kinds={x['kind'] for x in a['observations']}
    assert {'model','condition','measurement','test_result','issue','solution','limitation','standard'}<=kinds
    f=next(x for x in a['observations'] if x['label']=='Throughput')
    assert (f['value'],f['unit'],f['operator'])==('100','Mbps','>=')
    for x in a['observations']+a['relations']:
        e=x['evidence'];assert TEXT[e['start']:e['end']]==e['quote']
        assert e['section']=='RF 測試' and e['location']['page']==3
    assert a['inferences'][0]['status']=='model_generated_not_source_quote'
    graph=enrich_extraction(Extraction(text=TEXT),{'summary':'推論不得當事實'})
    assert all('推論' not in e.name for e in graph.entities)
    assert graph.metrics==[] # no invented measurement timestamp
    assert enrich_extraction(Extraction(text='')).entities==[]


def test_grounding_rejects_cross_line_values_wrong_units_and_invented_relations():
    text='Throughput: 100 Mbps\nFrequency: 500 MHz\nModel: 123\nDate: 2026-12-04\n'
    raw={'measurements':[{'metric':'Throughput','value':500,'unit':'Mbps'}, {'metric':'Throughput','value':100,'unit':'mbps'}, {'metric':'Throughput','value':100,'unit':'Mbps','context':'made up'}, {'metric':'Throughput','value':10,'unit':'Mbps'}],
         'specifications':[{'field':'Throughput','value':'500'}],'capabilitySummary':'invented','limitations':['invented'],
         'relations':[{'source':'Throughput','predicate':'uses','target':'Frequency','quote':text}], 'summary':'model inference'}
    value=clean_semantic(raw,text)
    assert value['measurements']==[{'metric':'Throughput','value':'100','unit':'Mbps','context':None}]
    assert value['specifications']==value['relations']==value['limitations']==[]
    assert value['capabilitySummary'] is None
    assert len(understand(text)['observations'])==3 # two actual measurements and model; no date/version facts
    assert evidence('Throughput 1000 Mbps',['Throughput','100']) is None
    assert evidence('Throughput 100\nMbps',['Throughput','100','Mbps']) is None


def test_ranges_and_unknown_positions_are_honest_and_normalized_locations_remap():
    a=understand('Voltage: -2 to 3 V\nFirmware: 2.4.1\nRatio: 2.4/5GHz\n')
    numeric=[f for f in a['observations'] if f['kind']=='measurement']
    assert [(f['value'],f['unit']) for f in numeric]==[('-2 to 3','V')]
    assert not a['coverage']['page_locations_available']
    before='  Heading\r\nVoltage: 2 V  ';after='Heading\nVoltage: 2 V'
    assert remap_locations(before,after,[{'start':0,'end':len(before),'page':2}])==[{'start':0,'end':len(after),'page':2}]
    assert remap_locations('same','same same',[{'start':0,'end':4,'page':2}])==[]


def test_compare_only_same_literal_units_and_conditions_and_trace_each_claim():
    def doc(key,text):return {'document':{'key':key},'analysis':understand(text)}
    a=doc('a',TEXT);b=doc('b',TEXT.replace('100 Mbps','90 Mbps'))
    c=comparison([a,b]);m=next(x for x in c['measurement_comparisons'] if x['metric']=='throughput')
    assert not m['agreement'] and m['comparison_status']=='matching_explicit_conditions'
    assert {x['document_key'] for x in m['claims']}=={'a','b'}
    assert c['inferences']==[] and c['shared_knowledge']
    assert not comparison([a,doc('b',TEXT.replace('Mbps','Gbps').replace('25 °C','30 °C'))])['measurement_comparisons']


def test_chunk_projection_tracks_original_offset_after_whitespace_only_chunks():
    text=' '*20+'Throughput: 10 Mbps\n';a=understand(text)
    assert chunk_understanding(a,0,20)['observations']==[] # line starts in first chunk; full evidence not duplicated
    # Use independent lines so observation offset is the actual second span.
    text=' '*19+'\nThroughput: 10 Mbps\n';a=understand(text)
    client=Mock();job={'document_file_id':'d','csit_job_id':'j','expected_sha256':'a'*64,'original_file_name':'x.txt','request_payload':{},'_document_intelligence':a}
    DocLibQdrantWriter(client,'existing',lambda t:[[1.] for _ in t],20).write(text,job)
    p=client.upsert.call_args.kwargs['points'][0].payload
    assert p['document_intelligence']['chunk_start']==20
    assert p['document_intelligence']['observations'][0]['evidence']['quote']=='Throughput: 10 Mbps'


def test_graph_retry_replaces_only_own_version_and_preserves_source_evidence():
    driver=MagicMock();session=driver.session.return_value.__enter__.return_value
    session.run.return_value=[{'name':'csit_entity_id_v1'},{'name':'csit_relation_id_v1'}]
    tx=Mock();session.execute_write.side_effect=lambda f:f(tx)
    e=enrich_extraction(Extraction(text=TEXT));lineage={'sourceSystem':'CSIT','documentId':'d','version':2}
    writer=Neo4jWriter(driver,'existing');writer.write((e.entities,e.relations),lineage,{})
    query=tx.run.call_args_list[0]
    assert 'sourceVersion=$source' in query.args[0] and 'CsitKnowledgeEntity OR n:CsitKnowledgeRelation' in query.args[0]
    assert query.kwargs['source']==stable_id('CSIT','d',2)
    assert any(json.loads(c.kwargs['evidence'])['quote']=='Throughput: >= 100 Mbps' for c in tx.run.call_args_list if c.kwargs.get('evidence'))
    session.run.return_value=Mock()
    writer.delete_source(lineage)
    assert session.run.call_args.kwargs['source']==stable_id('CSIT','d',2)


def test_parser_retains_excel_sheet_and_powerpoint_part_without_guessing_pages(tmp_path):
    from openpyxl import Workbook
    from src.csit_integration_v1.pipeline import Parser,normalize
    from src.csit_integration_v1.v2_pipeline import V2Parser
    import zipfile
    settings=SimpleNamespace(max_table_cells=1000,max_text_bytes=20000,max_text_chars=20000)
    book=Workbook();book.active.title='RF';book.active.append(['Metric','Value']);book.active.append(['Power','23 dBm'])
    path=tmp_path/'x.xlsx';book.save(path)
    parsed=normalize(Parser(settings).parse(path,'.xlsx'),{},())
    assert parsed.locations[0]['sheet']=='RF' and 'page' not in parsed.locations[0]
    slide=tmp_path/'x.pptx'
    with zipfile.ZipFile(slide,'w') as z:
        z.writestr('ppt/slides/slide1.xml','<a:root xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:t>Model: MODEL-A</a:t></a:root>')
    parsed=V2Parser(settings).parse(slide,'.pptx')
    assert parsed.locations[0]['part']=='ppt/slides/slide1.xml'


def test_doclib_writes_existing_artifact_graph_and_deletion_discards_exact_graph(tmp_path,monkeypatch):
    from src.csit_integration_v1.doclib_pipeline import DocLibPipeline
    from src.csit_integration_v1.errors import LeaseLost
    from src.csit_integration_v1.config import Settings
    from dataclasses import replace
    from src.csit_integration_v1 import access_policy
    checks=[];monkeypatch.setattr(access_policy,'require_processing_policy',lambda *a,**k:checks.append(k['enforce']))
    job={'document_file_id':'11111111-1111-4111-8111-111111111111','csit_job_id':'j','lease_token':'t','original_file_name':'x.txt','content_type':'text/plain','request_payload':{},'file_size_bytes':len(TEXT.encode()),'expected_sha256':'a'*64}
    def download(job,path):path.parent.mkdir(parents=True);path.write_text(TEXT);return 'a'*64
    graph=Mock();graph.write.return_value={'entityIds':['e'],'relationCount':1}
    q=Mock();q.write.return_value={'indexId':'existing/1','pointCount':1}
    repo=Mock();parser=SimpleNamespace(parse=lambda *args:Extraction(text=TEXT))
    pipeline=DocLibPipeline(replace(Settings(),storage_root=str(tmp_path)),repo,SimpleNamespace(download_file=download),q,parser=parser,knowledge_writer=graph)
    pipeline.run(job)
    result,refs=repo.finish.call_args.args[1:]
    assert set(refs)=={'Storage','Qdrant','Neo4j'} and graph.write.called
    assert json.loads(__import__('pathlib').Path(refs['Storage']['artifact']).read_text())['extraction']['intelligence']['observations']
    assert all(checks)
    repo.finish.side_effect=LeaseLost();repo.file_deleted.return_value=True
    pipeline.client.download_file=lambda j,p:p.write_text(TEXT) or 'a'*64
    try:pipeline.run(job)
    except LeaseLost:pass
    else:raise AssertionError('lease loss must not complete')
    graph.delete_source.assert_called_once_with({'sourceSystem':'CSIT','documentId':job['document_file_id'],'version':1})
