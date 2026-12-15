"""Isolated source fixtures, not real engineering acceptance."""
import json
from pathlib import Path
from unittest.mock import Mock

from src.document_intelligence import understand, comparison, compile_document, chunk_understanding, compiled_properties
from src.document_tables import render_tables, assess_bounds, aliases
from src.csit_integration_v1.pipeline import Parser, normalize, enrich_extraction, Extraction
from src.csit_integration_v1.config import Settings
from src.csit_integration_v1.incremental_compile import prepare_revision


def table(value='1.250', condition='25 °C', label='群延遲 / Group delay'):
    tables=[{'name':'RF','headers':['測項','實測值','單位','下限','上限','判定','DUT','版本','測試條件'],
             'rows':[[label,value,'ns','1.000','1.500','PASS','SYNTH-Q','v2',condition]],
             'location':{'page':4}}]
    text,locations=render_tables(tables)
    return text,understand(text,locations=locations,tables=tables)


def test_arbitrary_bilingual_property_precision_conditions_bounds_and_verdict():
    assert aliases('吞吐量 (Mbps)')==['吞吐量 (Mbps)']
    text,analysis=table();row=analysis['engineering_tables']['records'][0]
    assert (row['value'],row['unit'],row['models'],row['versions'])==('1.250','ns',['SYNTH-Q'],['v2'])
    assert 'Group delay' in row['aliases'] and '群延遲' in row['aliases']
    assert row['conditions']==['DUT: SYNTH-Q','版本: v2','測試條件: 25 °C']
    assert row['bounds']=={'lower':['1.000'],'upper':['1.500']}
    assert assess_bounds(row)['calculated_verdict']=='PASS'
    assert assess_bounds(row)['reported_verdict_consistent'] is True
    assert row['evidence']['location']['page']==4
    e=row['evidence'];assert text[e['start']:e['end']]==e['quote']
    bad=table('2.000')[1]['engineering_tables']['records'][0]
    assert assess_bounds(bad)['reported_verdict_consistent'] is False
    assert assess_bounds(bad)['root_cause']=='unknown'


def test_matrix_columns_explicit_units_and_different_conditions_never_join():
    tables=[{'name':'arbitrary','headers':['Metric','case-A (ns)','case-B (µs)'],
             'rows':[['Settling envelope','0.0120','0.0020'],['Guard span','1.0000','0.0030']]}]
    text,_=render_tables(tables);a=understand(text,tables=tables)
    records=a['engineering_tables']['records']
    assert [(r['attribute'],r['value'],r['unit']) for r in records]==[
        ('Settling envelope','0.0120','ns'),('Settling envelope','0.0020','µs'),('Guard span','1.0000','ns'),('Guard span','0.0030','µs')]
    assert records[0]['conditions']!=records[1]['conditions']
    assert not any(r['entity'] for r in records) # no fabricated product identity


def test_unlabelled_malformed_and_formula_errors_remain_unresolved_cells():
    text='A | B | C\nfoo | 1 | 2\n'
    a=understand(text)
    assert not a['engineering_tables']['records']
    assert a['engineering_tables']['issues'][0]['reason']=='unresolved_header'
    assert a['engineering_tables']['cells'][3]['status']=='source_cell_not_measurement'
    text='Metric | Value | Unit\nA | #REF! | V\nB | 2 | V | extra\n'
    assert not understand(text)['engineering_tables']['records']


def test_multilevel_declared_merges_and_repeated_header_keep_exact_excel_cells(tmp_path):
    from openpyxl import Workbook
    book=Workbook();s=book.active;s.title='Controlled'
    s.append(['Metric','Results',None,'DUT','Condition']);s.merge_cells('A1:A2');s.merge_cells('B1:C1');s.merge_cells('D1:D2');s.merge_cells('E1:E2')
    s.append([None,'Value','Unit',None,None]);s.append(['Novel property',1.2,'mV','Q','cold']);s['B3'].number_format='0.000'
    s.append(['Metric','Value','Unit','DUT','Condition']);s.append(['Novel property',1.4,'mV','Q','hot']);s['B5'].number_format='0.000'
    p=tmp_path/'fixture.xlsx';book.save(p)
    e=normalize(Parser(Settings()).parse(p,'.xlsx'),{},());a=enrich_extraction(e).intelligence
    rows=a['engineering_tables']['records'];assert len(rows)==2
    assert [(r['value'],r['unit']) for r in rows]==[('1.200','mV'),('1.400','mV')]
    assert rows[0]['evidence']['location']['cell']['cell']=='B3'
    assert rows[0]['conditions']!=rows[1]['conditions']
    assert e.tables[0]['cell_sources'][1][0]['anchor']=='A1'
    assert e.tables[0]['cell_sources'][2][1]['stored_value']=='1.2'
    assert all(e.text[r['evidence']['start']:r['evidence']['end']]==r['evidence']['quote'] for r in rows)


def test_compile_reader_versions_acl_dependencies_and_chunk_boundaries():
    text,a=table();source={'document_id':'synthetic','version':2}
    a['compiled']=compile_document(a,source,'a'*64)
    ann=chunk_understanding(a,0,len(text),text)
    records=compiled_properties(ann,text,source)
    assert any(r['unit']=='ns' for r in records)
    assert compiled_properties(ann,text,{**source,'version':3}) is None
    assert not chunk_understanding(a,len(text)//2,len(text),text[len(text)//2:])['engineering_tables']['records']
    assert not compiled_properties(ann,text+'changed',source)
    import copy
    tampered=copy.deepcopy(ann)
    next(r for r in tampered['properties'] if r.get('aliases'))['aliases']=['unrelated property']
    assert compiled_properties(tampered,text,source) is None


def test_compare_different_conditions_versions_and_unsupported_causes_are_explicit():
    def doc(k,condition):return {'document':{'key':k},'analysis':table(condition=condition)[1]}
    a,b=doc('a','cold'),doc('b','hot')
    rows=comparison([a,b])['engineering_comparisons']
    assert rows[0]['comparison_status']=='descriptive_only_scope_differs_or_incomplete'
    assert {c['document_key'] for c in rows[0]['claims']}=={'a','b'}
    assert rows[0]['causal_conclusions']==[]
    assert comparison([a,doc('b','cold')])['engineering_comparisons'][0]['comparison_status']=='matching_explicit_scope'


def artifact(tmp_path):
    text,_=table();e=enrich_extraction(Extraction(text=text),job=job())
    path=tmp_path/'normalized.json';path.write_text(json.dumps({'extraction':e.model_dump(mode='json')}))
    return path


def job():return {'document_id':'isolated','source_type':'EquipmentAttachment','source_entity_id':'isolated','version':2,'expected_sha256':'a'*64}


def test_incremental_idempotent_retries_version_digest_and_original_preservation(tmp_path):
    path=artifact(tmp_path);before=path.read_bytes();auth=Mock()
    one=prepare_revision(path,tmp_path/'revisions',job(),auth)
    two=prepare_revision(path,tmp_path/'revisions',job(),auth)
    assert one['revision']==two['revision'] and not one['reused'] and two['reused']
    assert not one['published'] and path.read_bytes()==before
    assert auth.call_count==4
    saved=json.loads(Path(one['artifact']).read_bytes());entities=saved['extraction']['entities']
    assert len({x['key'] for x in entities})==len(entities)
    for changed in ({**job(),'version':3},{**job(),'expected_sha256':'b'*64}):
        try:prepare_revision(path,tmp_path/'revisions',changed,auth)
        except ValueError as e:assert str(e)=='COMPILE_SOURCE_VERSION_MISMATCH'
        else:raise AssertionError('stale version/digest accepted')
    assert path.read_bytes()==before


def test_incremental_revocation_failure_crash_and_resume_keep_old_artifact(tmp_path,monkeypatch):
    import src.csit_integration_v1.incremental_compile as module
    path=artifact(tmp_path);before=path.read_bytes();calls=[]
    def revoke(_):
        calls.append(1)
        if len(calls)==2:raise PermissionError('revoked')
    try:prepare_revision(path,tmp_path/'revisions',job(),revoke)
    except PermissionError:pass
    else:raise AssertionError('revoked compile committed')
    assert not list((tmp_path/'revisions').glob('*.json')) and path.read_bytes()==before
    original=module._atomic
    def crash(*a):raise OSError('interrupted')
    monkeypatch.setattr(module,'_atomic',crash)
    try:prepare_revision(path,tmp_path/'revisions',job(),lambda _:None)
    except OSError:pass
    else:raise AssertionError('interruption ignored')
    assert path.read_bytes()==before
    monkeypatch.setattr(module,'_atomic',original)
    result=prepare_revision(path,tmp_path/'revisions',job(),lambda _:None)
    assert result['status']=='PREPARED' and path.read_bytes()==before


def test_incremental_optional_reparse_verifies_original_bytes_and_retains_csv_rows(tmp_path):
    import hashlib
    source=tmp_path/'source.csv';source.write_text('Metric,Value,Unit,DUT,Condition\nNovel gate,0.01200,µs,Q,cold\n')
    j={**job(),'expected_sha256':hashlib.sha256(source.read_bytes()).hexdigest()}
    old=enrich_extraction(Extraction(text='legacy unstructured copy'),job=j)
    artifact=tmp_path/'normalized.json';artifact.write_text(json.dumps({'extraction':old.model_dump(mode='json')}))
    before=artifact.read_bytes()
    result=prepare_revision(artifact,tmp_path/'revisions',j,lambda _:None,source)
    payload=json.loads(Path(result['artifact']).read_text())
    row=payload['extraction']['intelligence']['engineering_tables']['records'][0]
    assert (row['value'],row['unit'])==('0.01200','µs')
    assert row['evidence']['location']['cell']=={'row':2,'column':2}
    assert payload['identity']['reparsed'] and not payload['published']
    source.write_text(source.read_text()+'changed')
    try:prepare_revision(artifact,tmp_path/'revisions',j,lambda _:None,source)
    except ValueError as e:assert str(e)=='COMPILE_SOURCE_DIGEST_MISMATCH'
    else:raise AssertionError('modified source accepted')
    assert artifact.read_bytes()==before
