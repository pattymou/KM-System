"""Isolated Stage 3B Structured RAG verification suite.

Covers:
  - Feature flag KM_STAGE3B_STRUCTURED_RAG default OFF parity
  - Merged cells, multi-row nested headers, and unit sub-header rows (real Excel via openpyxl)
  - Cross-page geometric header continuation without explicit continuation marker (and negative guards)
  - Non-parenthetical header units & table-external footnote units / condition binding
  - Wrong unit / missing unit / formula error / unlabelled table interception (unresolved)
  - Table-local condition isolation (same-document different tables never leak conditions)
  - 3-tier cross-document comparability & same-document distinct-condition trap
  - Compile-time projection, chunk read-back, source/version/digest/ACL tamper rejection
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.document_tables import (
    STRUCTURED_RAG_VERSION,
    assess_comparability,
    continue_header,
    extract_header_unit,
    render_tables,
    stage3b_structured_rag_enabled,
    structured_table_evidence,
)
from src.document_intelligence import (
    chunk_understanding,
    comparison,
    compile_document,
    compiled_structured_evidence,
    understand,
)
from src.zone_pages.facts import (
    compare_passage_evidence,
    structured_evidence_records,
)


class Stage3BStructuredRagTests(unittest.TestCase):
    def test_feature_flag_default_off_preserves_legacy_behavior(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('KM_STAGE3B_STRUCTURED_RAG', None)
            self.assertFalse(stage3b_structured_rag_enabled())
            # Non-parenthetical header units are ignored when flag is OFF
            self.assertEqual(extract_header_unit('Throughput (Mbps)'), 'Mbps')
            self.assertIsNone(extract_header_unit('Throughput [Mbps]'))
            self.assertIsNone(extract_header_unit('Power, dBm'))
            self.assertIsNone(extract_header_unit('Latency / ms'))
            # understand() / comparison() / facts helpers emit no Stage 3B fields when OFF
            doc_text = (
                'Table 1: RF Summary\n'
                'Metric | Throughput [Mbps] | Condition\n'
                'DL Rate | 850.5 | 5GHz 80MHz 25°C\n'
            )
            analysis = understand(doc_text)
            self.assertNotIn('structured_evidence', analysis['engineering_tables'])
            self.assertEqual(structured_table_evidence(doc_text), [])
            source = {'document_id': 'doc-off', 'version': 1, 'source_type': 'EquipmentAttachment', 'source_entity_id': 'ent-1'}
            analysis['compiled'] = compile_document(analysis, source, 'a' * 64)
            self.assertNotIn('structured_schema', analysis['compiled'])
            chunk_di = chunk_understanding(analysis, 0, len(doc_text), doc_text)
            self.assertIsNone(compiled_structured_evidence(chunk_di, doc_text, source))
            passages = [{'evidence_kind': 'document_fact', 'source_reference': source, 'content': doc_text, 'document_intelligence': chunk_di}]
            self.assertEqual(structured_evidence_records(passages), [])
            self.assertEqual(compare_passage_evidence(passages), [])

    def test_non_parenthetical_units_and_footnote_condition_binding_and_table_isolation(self):
        doc_text = (
            '## 1. RF Benchmark\n'
            'Table 1: Test Condition: DUT=Proto-Alpha, Firmware=v2.4.0, Band=5GHz, Channel=CH36, Bandwidth=80MHz, Temp=25°C, Protocol=802.11ax, Config=2x2 MIMO\n'
            'Metric | Throughput, Mbps | TX Power [dBm] | Latency / ms | Aux Metric\n'
            'DL Peak | 912.4 | 19.5 | 4.2 | 12.0\n'
            '* Note: Aux Metric values are in dBi.\n'
            '\n'
            '## 2. Thermal Stress\n'
            'Table 2: Test Condition: DUT=Proto-Alpha, Firmware=v2.4.0, Band=6GHz, Bandwidth=160MHz, Temp=55°C, Protocol=802.11be\n'
            'Metric | Throughput in Mbps | Mode\n'
            'DL Peak | 1420.0 | DL\n'
            '\n'
            '## 3. Unconditioned Table\n'
            'Metric | Throughput [Mbps] | Notes\n'
            'DL Peak | 600.0 | baseline\n'
        )
        with patch.dict(os.environ, {'KM_STAGE3B_STRUCTURED_RAG': '1'}):
            self.assertTrue(stage3b_structured_rag_enabled())
            items = structured_table_evidence(doc_text)
            resolved = [x for x in items if x['status'] == 'resolved']
            # Table 1 produces 4 resolved items (comma, bracket, slash, footnote unit)
            t1 = [x for x in resolved if x['source_cell']['table'] == 'table-1']
            self.assertEqual(len(t1), 4)
            by_col = {x['source_cell']['column']: x for x in t1}
            self.assertEqual((by_col[2]['value'], by_col[2]['unit'], by_col[2]['unit_source']), ('912.4', 'Mbps', 'header'))
            self.assertEqual((by_col[3]['value'], by_col[3]['unit'], by_col[3]['unit_source']), ('19.5', 'dBm', 'header'))
            self.assertEqual((by_col[4]['value'], by_col[4]['unit'], by_col[4]['unit_source']), ('4.2', 'ms', 'header'))
            self.assertEqual((by_col[5]['value'], by_col[5]['unit'], by_col[5]['unit_source']), ('12.0', 'dBi', 'footnote'))

            cond1 = by_col[2]['conditions']
            self.assertIn('Proto-Alpha', cond1['product_dut'])
            self.assertIn('v2.4.0', cond1['firmware_version'])
            self.assertIn('5GHz', cond1['band'])
            self.assertIn('CH36', cond1['channel'])
            self.assertIn('80MHz', cond1['bandwidth'])
            self.assertIn('25°C', cond1['temperature'])
            self.assertIn('802.11ax', cond1['protocol'])
            self.assertTrue(any('2x2 MIMO' in c for c in cond1['test_configuration']))
            self.assertTrue(cond1['evidence_quotes'])

            # Table 2 must have its OWN conditions (6GHz, 160MHz, 55°C, 802.11be) and NOT leak Table 1's 5GHz/25°C!
            t2 = [x for x in resolved if x['source_cell']['table'] == 'table-2']
            self.assertEqual(len(t2), 1)
            self.assertEqual((t2[0]['value'], t2[0]['unit']), ('1420.0', 'Mbps'))
            self.assertIn('6GHz', t2[0]['conditions']['band'])
            self.assertIn('55°C', t2[0]['conditions']['temperature'])
            self.assertNotIn('5GHz', t2[0]['conditions']['band'])
            self.assertNotIn('25°C', t2[0]['conditions']['temperature'])

            # Table 3 has NO conditions and MUST NOT inherit Table 2's conditions!
            t3 = [x for x in resolved if x['source_cell']['table'] == 'table-3']
            self.assertEqual(len(t3), 1)
            self.assertEqual(t3[0]['conditions']['band'], [])
            self.assertEqual(t3[0]['conditions']['temperature'], [])

    def test_merged_cells_nested_headers_and_unit_subheader_from_real_excel(self):
        from openpyxl import Workbook
        from src.csit_integration_v1.pipeline import Parser

        with tempfile.TemporaryDirectory() as td:
            xlsx = Path(td) / 'nested_rf.xlsx'
            wb = Workbook()
            ws = wb.active
            ws.title = 'RF_Matrix'
            # Row 1: merged group headers
            ws['A1'] = 'DUT'
            ws['B1'] = 'Firmware'
            ws['C1'] = '5GHz 80MHz'
            ws['E1'] = '6GHz 160MHz'
            ws.merge_cells('C1:D1')
            ws.merge_cells('E1:F1')
            # Row 2: metric sub-headers
            ws.append(['DUT', 'Firmware', 'DL Throughput', 'TX Power', 'DL Throughput', 'TX Power'])
            # Row 3: unit sub-header row
            ws.append(['', '', 'Mbps', 'dBm', 'Mbps', 'dBm'])
            # Row 4: valid measurement + formula error cell (#DIV/0!)
            ws.append(['Unit-X', 'FW-3.1', '880.2', '18.5', '1510.0', '#DIV/0!'])
            wb.save(xlsx)

            extracted = Parser().parse(xlsx, '.xlsx')
            with patch.dict(os.environ, {'KM_STAGE3B_STRUCTURED_RAG': '1'}):
                items = structured_table_evidence(extracted.text, extracted.tables)
                resolved = [x for x in items if x['status'] == 'resolved']
                unresolved = [x for x in items if x['status'] == 'unresolved']
                self.assertEqual(len(resolved), 3)
                self.assertEqual(len(unresolved), 1)
                self.assertEqual(unresolved[0]['unresolved_reason'], 'formula_error')
                self.assertEqual(unresolved[0]['raw_value'], '#DIV/0!')
                self.assertEqual(unresolved[0]['source_cell']['sheet'], 'RF_Matrix')
                self.assertEqual(unresolved[0]['source_cell']['cell']['cell'], 'F4')

                first = resolved[0]
                self.assertEqual((first['value'], first['unit'], first['unit_source']), ('880.2', 'Mbps', 'subheader_row'))
                self.assertEqual(first['source_cell']['sheet'], 'RF_Matrix')
                self.assertEqual(first['source_cell']['cell']['cell'], 'C4')
                self.assertIn('5GHz 80MHz', first['source_cell']['header_path'])
                self.assertIn('5GHz', first['conditions']['band'])
                self.assertIn('80MHz', first['conditions']['bandwidth'])
                self.assertIn('Unit-X', first['conditions']['product_dut'])
                self.assertIn('FW-3.1', first['conditions']['firmware_version'])

    def test_cross_page_geometric_continuation_without_explicit_marker_and_negative_guard(self):
        prev = {
            'name': 'pdf-p1-t1',
            'headers': ['Metric', 'Throughput [Mbps]', 'Condition'],
            'rows': [['CH36 DL', '840.0', '5GHz 80MHz']],
            'location': {'page': 1, 'bbox': (50.0, 620.0, 540.0, 760.0), 'page_height': 800.0, 'caption_key': 'table 1'},
            'cell_sources': [
                [{'bbox': (50.0, 620.0, 200.0, 640.0)}, {'bbox': (200.0, 620.0, 380.0, 640.0)}, {'bbox': (380.0, 620.0, 540.0, 640.0)}],
                [{'bbox': (50.0, 640.0, 200.0, 660.0)}, {'bbox': (200.0, 640.0, 380.0, 660.0)}, {'bbox': (380.0, 640.0, 540.0, 660.0)}],
            ],
        }
        def make_curr(caption_key=None):
            return {
                'name': 'pdf-p2-t1',
                'headers': ['CH149 DL', '865.5', '5GHz 80MHz'],
                'rows': [['CH161 DL', '855.0', '5GHz 80MHz']],
                'location': {'page': 2, 'bbox': (50.5, 60.0, 539.5, 180.0), 'page_height': 800.0, 'caption_key': caption_key},
                'cell_sources': [
                    [{'bbox': (50.5, 60.0, 200.5, 80.0)}, {'bbox': (200.5, 60.0, 380.5, 80.0)}, {'bbox': (380.5, 60.0, 539.5, 80.0)}],
                    [{'bbox': (50.5, 80.0, 200.5, 100.0)}, {'bbox': (200.5, 80.0, 380.5, 100.0)}, {'bbox': (380.5, 80.0, 539.5, 100.0)}],
                ],
            }

        # Flag OFF: refuses without explicit continuation marker
        with patch.dict(os.environ, {'KM_STAGE3B_STRUCTURED_RAG': '0'}):
            c_off = make_curr()
            continue_header(c_off, prev, '## PDF 頁面 2\nCH149 DL 865.5', 800.0)
            self.assertNotIn('header_origin', c_off)

        # Flag ON: allows strict geometric continuation with matching geometry & no intervening heading
        with patch.dict(os.environ, {'KM_STAGE3B_STRUCTURED_RAG': '1'}):
            c_on = make_curr()
            continue_header(c_on, prev, '## PDF 頁面 2\nCH149 DL 865.5', 800.0)
            self.assertEqual(c_on['headers'], ['Metric', 'Throughput [Mbps]', 'Condition'])
            self.assertEqual(len(c_on['rows']), 2)
            self.assertEqual(c_on['header_origin']['page'], 1)
            self.assertEqual(c_on['header_origin']['continuation_mode'], 'geometric')

            # Negative guard 1: new section heading at top of page 2 MUST block continuation
            c_heading = make_curr()
            continue_header(c_heading, prev, '## PDF 頁面 2\n## 3. New Thermal Section\nCH149 DL 865.5', 800.0)
            self.assertNotIn('header_origin', c_heading)

            # Negative guard 2: conflicting caption_key MUST block continuation
            c_cap = make_curr(caption_key='table 2')
            continue_header(c_cap, prev, '## PDF 頁面 2\nCH149 DL 865.5', 800.0)
            self.assertNotIn('header_origin', c_cap)

    def test_real_multipage_pdf_parser_geometric_continuation_and_adjacent_table_guard(self):
        from src.csit_integration_v1.pipeline import Parser

        def build_2page_pdf(path: Path, page2_heading: str | None = None, shift_x: int = 0):
            objects = [
                b'<< /Type /Catalog /Pages 2 0 R >>',
                b'<< /Type /Pages /Kids [4 0 R 6 0 R] /Count 2 >>',
                b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
            ]
            for page in range(2):
                content = []
                def text(x, y, value):
                    escaped = value.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
                    content.append(f'BT /F1 10 Tf {x} {y} Td ({escaped}) Tj ET')
                if page == 0:
                    text(40, 775, 'Table 1: Test Condition: Band=5GHz, BW=80MHz, Temp=25C, Protocol=802.11ax')
                    values = [['Metric', 'Throughput [Mbps]', 'Mode'], ['CH36 DL', '840.0', 'DL'], ['CH40 DL', '845.5', 'DL'], ['CH44 DL', '850.0', 'DL']]
                    ys = [740, 550, 350, 60]; lines = [760, 700, 500, 250, 40]; xs = [40, 250, 400, 520]
                else:
                    if page2_heading:
                        text(40, 775, page2_heading)
                    values = [['CH149 DL', '865.5', 'DL'], ['CH153 DL', '862.0', 'DL'], ['CH161 DL', '855.0', 'DL']]
                    ys = [740, 710, 680]; lines = [760, 730, 700, 670]; xs = [40 + shift_x, 250 + shift_x, 400 + shift_x, 520 + shift_x]
                for y, row in zip(ys, values):
                    for x, value in zip([xs[0] + 5, xs[1] + 5, xs[2] + 5], row):
                        text(x, y, value)
                for x in xs:
                    content.append(f'{x} {lines[-1]} m {x} {lines[0]} l S')
                for y in lines:
                    content.append(f'{xs[0]} {y} m {xs[-1]} {y} l S')
                stream = '\n'.join(content).encode()
                objects.extend([
                    f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 3 0 R >> >> /Contents {5 + page * 2} 0 R >>'.encode(),
                    b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream',
                ])
            raw = b'%PDF-1.4\n'; offsets = [0]
            for i, obj in enumerate(objects, 1):
                offsets.append(len(raw)); raw += f'{i} 0 obj\n'.encode() + obj + b'\nendobj\n'
            xref = len(raw)
            raw += f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode() + b''.join(f'{o:010d} 00000 n \n'.encode() for o in offsets[1:])
            raw += f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
            path.write_bytes(raw)

        with tempfile.TemporaryDirectory() as td:
            p_cont = Path(td) / 'geom_cont.pdf'
            p_newsec = Path(td) / 'new_section.pdf'
            p_shifted = Path(td) / 'shifted_cols.pdf'
            build_2page_pdf(p_cont, page2_heading=None, shift_x=0)
            build_2page_pdf(p_newsec, page2_heading='Table 2: Separate Thermal Table', shift_x=0)
            build_2page_pdf(p_shifted, page2_heading=None, shift_x=30)

            with patch.dict(os.environ, {'KM_STAGE3B_STRUCTURED_RAG': '0'}):
                ex_off = Parser().parse(p_cont, '.pdf')
                self.assertEqual([t.get('header_origin') for t in ex_off.tables], [None, None])

            with patch.dict(os.environ, {'KM_STAGE3B_STRUCTURED_RAG': '1'}):
                ex_on = Parser().parse(p_cont, '.pdf')
                self.assertEqual(ex_on.tables[1]['header_origin']['page'], 1)
                self.assertEqual(ex_on.tables[1]['header_origin']['continuation_mode'], 'geometric')
                se_on = understand(ex_on.text, locations=ex_on.locations, tables=ex_on.tables)['engineering_tables']['structured_evidence']
                p2_resolved = [x for x in se_on if x['source_cell'].get('page') == 2 and x['status'] == 'resolved']
                self.assertEqual([(x['metric'], x['value'], x['unit']) for x in p2_resolved], [
                    ('CH149 DL', '865.5', 'Mbps'),
                    ('CH153 DL', '862.0', 'Mbps'),
                    ('CH161 DL', '855.0', 'Mbps'),
                ])

                # Adjacent different table with new heading MUST NOT merge and stays unresolved
                ex_ns = Parser().parse(p_newsec, '.pdf')
                self.assertEqual([t.get('header_origin') for t in ex_ns.tables], [None, None])
                se_ns = understand(ex_ns.text, locations=ex_ns.locations, tables=ex_ns.tables)['engineering_tables']['structured_evidence']
                p2_ns = [x for x in se_ns if x['source_cell'].get('page') == 2]
                self.assertTrue(p2_ns and all(x['status'] == 'unresolved' for x in p2_ns))

                # Adjacent table with shifted column geometry MUST NOT merge and stays unresolved
                ex_sh = Parser().parse(p_shifted, '.pdf')
                self.assertEqual([t.get('header_origin') for t in ex_sh.tables], [None, None])
                se_sh = understand(ex_sh.text, locations=ex_sh.locations, tables=ex_sh.tables)['engineering_tables']['structured_evidence']
                p2_sh = [x for x in se_sh if x['source_cell'].get('page') == 2]
                self.assertTrue(p2_sh and all(x['status'] == 'unresolved' for x in p2_sh))

    def test_interception_of_wrong_unit_missing_unit_wrong_column_and_unresolved_tables(self):
        doc_text = (
            'Table A: Unit Conflict & Missing Unit\n'
            'Metric | Value | Unit | Condition\n'
            'TX Power | 15 mW | dBm | 5GHz 25°C\n'
            'Mystery Metric | 42.5 | | 5GHz 25°C\n'
            'Status Note | Pending calibration | dBm | 5GHz 25°C\n'
            '\n'
            'Table B: Unlabelled Prose Table\n'
            'Alpha | Beta | Gamma\n'
            'foo | bar | baz\n'
            'one | two | three\n'
        )
        with patch.dict(os.environ, {'KM_STAGE3B_STRUCTURED_RAG': '1'}):
            items = structured_table_evidence(doc_text)
            by_metric = {x['metric']: x for x in items}
            self.assertEqual(by_metric['TX Power']['status'], 'unresolved')
            self.assertEqual(by_metric['TX Power']['unresolved_reason'], 'unit_conflict')
            self.assertIsNone(by_metric['TX Power']['value'])

            self.assertEqual(by_metric['Mystery Metric']['status'], 'unresolved')
            self.assertEqual(by_metric['Mystery Metric']['unresolved_reason'], 'missing_unit')
            self.assertIsNone(by_metric['Mystery Metric']['unit'])

            self.assertEqual(by_metric['Status Note']['status'], 'unresolved')
            self.assertEqual(by_metric['Status Note']['unresolved_reason'], 'non_numeric_value')

            self.assertEqual(by_metric['table-2']['status'], 'unresolved')
            self.assertEqual(by_metric['table-2']['unresolved_reason'], 'unresolved_header')

    def test_three_tier_cross_document_comparability_and_same_document_trap(self):
        def item(doc_id, value, unit, *, band=(), bw=(), temp=(), proto=(), dut=(), fw=(), status='resolved'):
            return {
                'metric': 'DL Throughput',
                'value': value if status == 'resolved' else None,
                'raw_value': f'{value} {unit}' if unit else str(value),
                'unit': unit,
                'operator': None,
                'conditions': {
                    'product_dut': list(dut),
                    'firmware_version': list(fw),
                    'band': list(band),
                    'channel': [],
                    'bandwidth': list(bw),
                    'temperature': list(temp),
                    'protocol': list(proto),
                    'test_configuration': [],
                    'other': [],
                    'evidence_quotes': [],
                },
                'source_version': {'document_id': doc_id, 'version': 1, 'source_type': 'EquipmentAttachment'},
                'status': status,
            }

        # 1. Direct comparable (same metric, same unit, identical test conditions across two DUTs)
        c1 = assess_comparability([
            item('doc-1', '820.0', 'Mbps', band=['5GHz'], bw=['80MHz'], temp=['25°C'], proto=['802.11ax'], dut=['DUT-1'], fw=['1.0']),
            item('doc-2', '910.5', 'Mbps', band=['5GHz'], bw=['80MHz'], temp=['25°C'], proto=['802.11ax'], dut=['DUT-2'], fw=['2.0']),
        ])
        self.assertEqual(c1['comparability'], 'direct_comparable')
        self.assertEqual(c1['comparability_zh'], '可直接比較')
        self.assertEqual(c1['numeric_delta'], {'difference': '90.5', 'unit': 'Mbps'})
        self.assertEqual(c1['causal_conclusions'], [])

        # 2. Conditional comparable (same band/protocol, explicit temperature delta -> no blind numeric_delta!)
        c2 = assess_comparability([
            item('doc-1', '820.0', 'Mbps', band=['5GHz'], bw=['80MHz'], temp=['25°C'], proto=['802.11ax']),
            item('doc-2', '760.0', 'Mbps', band=['5GHz'], bw=['80MHz'], temp=['55°C'], proto=['802.11ax']),
        ])
        self.assertEqual(c2['comparability'], 'conditional_comparable')
        self.assertEqual(c2['comparability_zh'], '僅能條件式比較')
        self.assertIn('temperature', c2['differing_conditions'])
        self.assertIn('band', c2['shared_conditions'])
        self.assertIsNone(c2['numeric_delta'])

        # 3a. Unit mismatch (Mbps vs Gbps) -> not_comparable_or_insufficient (no silent conversion)
        c3a = assess_comparability([
            item('doc-1', '900.0', 'Mbps', band=['5GHz'], proto=['802.11ax']),
            item('doc-2', '0.95', 'Gbps', band=['5GHz'], proto=['802.11ax']),
        ])
        self.assertEqual(c3a['comparability'], 'not_comparable_or_insufficient')
        self.assertIn('unit_mismatch', c3a['reasons'])

        # 3b. Missing conditions -> not_comparable_or_insufficient
        c3b = assess_comparability([
            item('doc-1', '900.0', 'Mbps', band=['5GHz']),
            item('doc-2', '950.0', 'Mbps'),
        ])
        self.assertEqual(c3b['comparability'], 'not_comparable_or_insufficient')
        self.assertIn('conditions_insufficient', c3b['reasons'])

        # 3c. Incompatible domains (5GHz Wi-Fi 6 vs n78 5G NR) -> not_comparable_or_insufficient
        c3c = assess_comparability([
            item('doc-1', '900.0', 'Mbps', band=['5GHz'], proto=['802.11ax']),
            item('doc-2', '1200.0', 'Mbps', band=['n78'], proto=['5G NR']),
        ])
        self.assertEqual(c3c['comparability'], 'not_comparable_or_insufficient')
        self.assertIn('incompatible_domain_conditions', c3c['reasons'])

        # 3d. Same-document different conditions trap: NEVER assumes identical conditions!
        c3d = assess_comparability([
            item('doc-same', '850.0', 'Mbps', band=['5GHz'], temp=['25°C'], proto=['802.11ax']),
            item('doc-same', '720.0', 'Mbps', band=['5GHz'], temp=['55°C'], proto=['802.11ax']),
        ])
        self.assertTrue(c3d['same_document_distinct_conditions'])
        self.assertEqual(c3d['comparability'], 'conditional_comparable')
        self.assertIsNone(c3d['numeric_delta'])

    def test_compile_readback_acl_and_tamper_rejection(self):
        doc1 = (
            'Table 1: Test Condition: DUT=Model-M1, FW=v1.0, Band=5GHz, BW=80MHz, Temp=25°C, Protocol=802.11ax\n'
            'Metric | Throughput [Mbps] | Direction\n'
            'Peak DL | 800.0 | DL\n'
        )
        doc2 = (
            'Table 1: Test Condition: DUT=Model-M2, FW=v2.0, Band=5GHz, BW=80MHz, Temp=25°C, Protocol=802.11ax\n'
            'Metric | Throughput [Mbps] | Direction\n'
            'Peak DL | 925.0 | DL\n'
        )
        src1 = {'document_id': '11111111-1111-4111-8111-111111111101', 'version': 1, 'source_type': 'EquipmentAttachment', 'source_entity_id': 'e1'}
        src2 = {'document_id': '22222222-2222-4222-8222-222222222202', 'version': 1, 'source_type': 'EquipmentAttachment', 'source_entity_id': 'e2'}

        with patch.dict(os.environ, {'KM_STAGE3B_STRUCTURED_RAG': '1'}):
            a1 = understand(doc1)
            a1['compiled'] = compile_document(a1, src1, '1' * 64)
            c1 = chunk_understanding(a1, 0, len(doc1), doc1)

            a2 = understand(doc2)
            a2['compiled'] = compile_document(a2, src2, '2' * 64)
            c2 = chunk_understanding(a2, 0, len(doc2), doc2)

            # Valid read-back via compiled_structured_evidence & facts.compare_passage_evidence
            got1 = compiled_structured_evidence(c1, doc1, src1)
            self.assertIsNotNone(got1)
            self.assertEqual(len(got1), 1)
            self.assertEqual(got1[0]['source_version']['document_id'], src1['document_id'])

            # Tamper checks: wrong source, modified content, ineligible passage -> Fail-Closed!
            self.assertIsNone(compiled_structured_evidence(c1, doc1, src2))
            self.assertIsNone(compiled_structured_evidence(c1, doc1.replace('800.0', '999.9'), src1))

            passages = [
                {'evidence_kind': 'document_fact', 'source_reference': src1, 'content': doc1, 'document_intelligence': c1, 'location_label': '第 1 頁'},
                {'evidence_kind': 'document_fact', 'source_reference': src2, 'content': doc2, 'document_intelligence': c2, 'location_label': '第 1 頁'},
                {'evidence_kind': 'document_fact', 'source_reference': src1, 'content': doc1, 'document_intelligence': c1, 'analysis_eligible': False},
            ]
            recs = structured_evidence_records(passages)
            self.assertEqual(len(recs), 2)
            comps = compare_passage_evidence(passages)
            self.assertEqual(len(comps), 1)
            self.assertEqual(comps[0]['comparability'], 'direct_comparable')
            self.assertEqual(comps[0]['numeric_delta'], {'difference': '125.0', 'unit': 'Mbps'})

            # comparison() also includes structured_comparisons when flag ON
            full_comp = comparison([
                {'document': {'key': 'd1'}, 'analysis': a1},
                {'document': {'key': 'd2'}, 'analysis': a2},
            ])
            self.assertEqual(len(full_comp['structured_comparisons']), 1)
            self.assertEqual(full_comp['structured_comparisons'][0]['comparability'], 'direct_comparable')


if __name__ == '__main__':
    unittest.main()
