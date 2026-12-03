"""Synthetic labeled text tests; real upstream PDFs are evidence outside Git."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from src.csit_integration_v1.pipeline import Extraction
from src.csit_integration_v1.pdf_report import labeled_pdf_report
from src.csit_integration_v1.errors import IntegrationError


class PdfMeasurementsTests(unittest.TestCase):
    text=('Report Code: GENERIC-REPORT | Owning Department: Untrusted\n'
          'Equipment: EQUIPMENT-9 (Model) | DUT: DUT-9\n'
          'Test Item 1: DL Throughput | Measured: 123.4 Mbps | Limit: >= 100.0 Mbps | Result: PASS\n'
          'Test Item 2: TX EVM | Measured: -32.1 dB | Limit: <= -35.0 dB | Result: FAIL\n'
          'Root Cause Analysis: GENERIC_THERMAL_EVENT\n'
          'Overall Verdict: FAIL | Failure Count: 1 | Benchmark Tag: GENERIC_TAG')
    job={'document_id':'synthetic-document','request_payload':{'committedAt':'2026-12-03T00:00:00Z'}}

    def parse(self,text):return labeled_pdf_report(Extraction(text=text),self.job)

    def test_values_and_source_commit_time_come_only_from_content(self):
        data=self.parse(self.text)
        self.assertEqual([(m.metric,m.value,m.unit) for m in data.metrics],[('throughput',123.4,'Mbps'),('evm',-32.1,'dB'),('fail_count',1.,'count')])
        self.assertTrue(all(m.timestamp.isoformat()=='2026-12-03T00:00:00+00:00' for m in data.metrics))
        self.assertEqual(data.text,self.text)
        self.assertTrue(any(e.kind=='RootCause' and e.name=='GENERIC_THERMAL_EVENT' for e in data.entities))
        self.assertFalse(any(e.kind=='Department' for e in data.entities))

    def test_unknown_layout_cannot_silently_finish_without_numbers(self):
        with self.assertRaisesRegex(IntegrationError,'PDF_REPORT_TEMPLATE_UNSUPPORTED'):
            self.parse('a document with 991.2 Mbps')

    def test_inconsistent_or_ambiguous_values_are_rejected(self):
        for text in [self.text.replace('Failure Count: 1','Failure Count: 0'),self.text.replace('123.4 Mbps','123.4 dB'),
                     self.text.replace('123.4 Mbps','1.0 Mbps'),self.text.replace('Test Item 2','Test Item 1'),
                     self.text.replace('TX EVM','Unregistered Measurement'),self.text.replace('-32.1 dB','nan dB')]:
            with self.assertRaises(IntegrationError):self.parse(text)

    def test_mixed_signed_decimals_and_aclr_units(self):
        text=self.text.replace('TX EVM | Measured: -32.1 dB | Limit: <= -35.0 dB | Result: FAIL',
                               'n78 ACLR | Measured: +49.8 dBc | Limit: >= 45.0 dBc | Result: PASS')
        text=text.replace('Overall Verdict: FAIL | Failure Count: 1','Overall Verdict: PASS | Failure Count: 0')
        self.assertEqual(self.parse(text).metrics[1].value,49.8)

    def test_missing_pdf_validators_does_not_skip_security_check(self):
        from src.csit_integration_v1.config import Settings
        from src.csit_integration_v1.v2_pipeline import validate_v2_file
        with TemporaryDirectory() as root:
            path=Path(root)/'broken.pdf';path.write_bytes(b'%PDF-1.4 invalid')
            with patch.dict('sys.modules',{'pypdf':None,'pdfplumber':None}):
                with self.assertRaisesRegex(IntegrationError,'PDF_VALIDATOR_UNAVAILABLE'):
                    validate_v2_file(path,'.pdf',path.name,Settings())
