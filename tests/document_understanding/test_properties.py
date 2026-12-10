"""Producer/consumer compatibility on isolated document artifacts."""
from unittest.mock import Mock
from src.document_intelligence import compiled_properties,compiled_chunk
from src.csit_integration_v1.pipeline import Extraction,enrich_extraction
from src.csit_integration_v1.doclib_pipeline import DocLibQdrantWriter


def test_ingestion_persists_reusable_text_property_with_original_source_and_page():
    text='Equipment: SYNTH-NOVA\nCoding family: custom-Q\nGuard interval: 15 µs\n'
    job={'document_file_id':'isolated-doc','csit_job_id':'isolated-job','expected_sha256':'a'*64,'original_file_name':'isolated.txt','request_payload':{}}
    e=enrich_extraction(Extraction(text=text,locations=[{'start':0,'end':len(text),'kind':'pdf_page','page':2}]),job=job)
    assert e.metrics==[] # technical properties do not invent measurement timestamps
    client=Mock();writer=DocLibQdrantWriter(client,'isolated',lambda texts:[[1.] for _ in texts],1000)
    writer.write(text,{**job,'_document_intelligence':e.intelligence})
    ann=client.upsert.call_args.kwargs['points'][0].payload['document_intelligence']
    source=e.intelligence['compiled']['source'];rows=compiled_properties(ann,text,source)
    fact=next(r for r in rows if r['attribute']=='Coding family')
    assert fact['entity']=='SYNTH-NOVA' and fact['raw_value']=='custom-Q'
    assert fact['evidence']['location']['page']==2
    assert text[fact['evidence']['start']:fact['evidence']['end']]==fact['evidence']['quote']
    assert source['document_id']=='isolated-doc' and source['version']==1
    assert compiled_chunk(ann,text,source) # existing compile-1 observation consumers still work
    assert compiled_properties(ann,text,{**source,'version':2}) is None
