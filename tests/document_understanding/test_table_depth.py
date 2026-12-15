"""Isolated evidence fixtures for the previously reported table gaps."""
from copy import deepcopy
from src.document_tables import components,render_tables,table_properties,continue_header,assess_bounds


def test_named_quantities_keep_direction_condition_raw_scale_and_compound_unit():
    tables=[{'name':'synthetic','headers':['Mode','Station','Spectrum envelope (bit/s/Hz)'],
             'rows':[['cold','Q','Ingress 2.500M, Egress 3.125M @ 40MHz'],['hot','Q','Ingress 1.500M, Egress 2.125M @ 80MHz']]}]
    text,_=render_tables(tables);rows,issues=table_properties(text,tables)
    assert not issues and len(rows)==4
    assert [r['value'] for r in rows]==['2.500M','3.125M','1.500M','2.125M']
    assert all(r['unit']=='bit/s/Hz' and r['numeric_status']=='scaled_notation_not_normalized' for r in rows)
    assert len({tuple(r['conditions']) for r in rows})==4
    assert all(assess_bounds(r)['status']=='unresolved' for r in rows)
    assert components('A 5 ns; B unknown','ns')==[]


def test_bound_operators_are_strict_and_wrong_dimensions_not_computed():
    base={'value':'1.500','unit':'V/√Hz','bounds':{'upper':['<1.500 V/√Hz']},'evidence':{'quote':'controlled source'}}
    assert assess_bounds(base)['calculated_verdict']=='FAIL'
    assert assess_bounds({**base,'bounds':{'upper':['<=1.500 V/√Hz']}})['calculated_verdict']=='PASS'
    assert assess_bounds({**base,'bounds':{'upper':['1.500 A']}})['status']=='unresolved'


def pages():
    def cells(top):return [[{'bbox':[x,top,y,top+20]} for x,y in [(40,250),(250,400),(400,500)]] for _ in range(2)]
    a={'name':'T1','headers':['Metric','Value','Unit'],'rows':[['Arbitrary metric','1.000','ns']],
       'location':{'page':1,'bbox':[40,500,500,760],'page_height':800,'caption_key':'7'},'cell_sources':cells(500)}
    b={'name':'T2','headers':['Arbitrary metric','2.000','ns'],'rows':[['Other metric','3.000','ns']],
       'location':{'page':2,'bbox':[40,60,500,120],'page_height':800,'caption_key':'7'},'cell_sources':cells(60)}
    return a,b


def test_headerless_continuation_requires_caption_edges_grid_and_marker():
    a,b=pages();continue_header(b,a,'Table 7 (continued)',800)
    assert b['headers']==a['headers'] and b['rows'][0]==['Arbitrary metric','2.000','ns']
    assert b['header_origin']=={'page':1,'table':'T1','row':1}
    for mutation in ['caption','geometry','page','marker']:
        a,b=pages()
        if mutation=='caption':b['location']['caption_key']='8'
        if mutation=='geometry':b['location']['bbox'][0]=80
        if mutation=='page':b['location']['page']=3
        continue_header(b,a,'Table 7' if mutation=='marker' else 'Table 7 (continued)',800)
        assert 'header_origin' not in b


def pdf_fixture(path, ruled):
    """Two ASCII PDF pages with real coordinates; no document-specific data."""
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [4 0 R 6 0 R] /Count 2 >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    for page in range(2):
        content=[]
        def text(x,y,value):
            escaped=value.replace('\\','\\\\').replace('(','\\(').replace(')','\\)')
            content.append(f'BT /F1 10 Tf {x} {y} Td ({escaped}) Tj ET')
        if page==0:
            text(40,775,'Table 7')
            values=[['Metric','Value','Unit'],['Novel Alpha','1.000','ns'],['Novel Beta','2.000','ns'],['Novel Gamma','3.000','ns']]
            ys=[740,550,350,60];lines=[760,700,500,250,40]
        else:
            text(40,775,'Table 7 (continued)')
            values=[['Novel Delta','4.000','ns'],['Novel Theta','5.000','ns'],['Novel Omega','6.000','ns']]
            ys=[740,710,680];lines=[760,730,700,670]
        for y,row in zip(ys,values):
            for x,value in zip([45,255,405],row):text(x,y,value)
        if ruled:
            for x in [40,250,400,500]:content.append(f'{x} {lines[-1]} m {x} {lines[0]} l S')
            for y in lines:content.append(f'40 {y} m 500 {y} l S')
        stream='\n'.join(content).encode()
        objects.extend([f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 3 0 R >> >> /Contents {5+page*2} 0 R >>'.encode(),b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream'])
    raw=b'%PDF-1.4\n';offsets=[0]
    for i,obj in enumerate(objects,1):
        offsets.append(len(raw));raw+=f'{i} 0 obj\n'.encode()+obj+b'\nendobj\n'
    start=len(raw);raw+=f'xref\n0 {len(objects)+1}\n0000000000 65535 f \n'.encode()
    raw+=b''.join(f'{o:010d} 00000 n \n'.encode() for o in offsets[1:])
    raw+=f'trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF'.encode();path.write_bytes(raw)


def test_real_pdf_geometry_ruled_continuation_and_borderless_grid(tmp_path):
    from src.csit_integration_v1.pipeline import Parser,enrich_extraction
    for ruled in [True,False]:
        path=tmp_path/('ruled.pdf' if ruled else 'borderless.pdf');pdf_fixture(path,ruled)
        extraction=Parser().parse(path,'.pdf')
        analysis=enrich_extraction(extraction).intelligence
        records=analysis['engineering_tables']['records']
        assert records and records[0]['value']=='1.000'
        assert all(r['evidence']['location']['page'] in [1,2] for r in records)
        if ruled:
            continued=[r for r in records if r['evidence']['location']['page']==2]
            assert [r['value'] for r in continued]==['4.000','5.000','6.000']
            assert all(r['evidence']['location']['header_origin']['page']==1 for r in continued)
        else:assert any(t['location']['strategy']=='aligned_text' for t in extraction.tables)


def test_literal_mixed_directions_separators_and_unknown_values():
    assert [x['qualifier'] for x in components('DL 1.250 ns / UL 2.500 ns')]==['DL','UL']
    assert len(components('DL 1.250 ns\nUL 2.500 ns'))==2
    assert components('DL 1.250 ns, UL unknown','ns')==[]
    tables=[{'name':'Synthetic','headers':['Metric','Value','Unit'],
             'rows':[['Novel property','DL 1.250 ns\nUL 2.500 ns','ns']]}]
    text,_=render_tables(tables);records,issues=table_properties(text,tables)
    assert not issues and [r['qualifier'] for r in records]==['DL','UL']
    assert all(r['raw_value'] in r['evidence']['quote'] for r in records)
    a,b=pages();b['cell_sources']=[];continue_header(b,a,'Table 7 (continued)',800)
    assert 'header_origin' not in b
