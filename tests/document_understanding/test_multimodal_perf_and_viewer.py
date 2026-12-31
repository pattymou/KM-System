"""Tests for multimodal completeness, strict zero-LLM citation alignment, visual evidence, page slicing, and ACL-protected page-image API."""
from __future__ import annotations

import asyncio
import hashlib
import os
import unittest
from contextlib import nullcontext
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import HTTPException

from src.knowledge_access import AccessDenied, knowledge_scope
from src.km_permissions import Permissions
from src.multimodal_evidence import STAGE3C_MULTIMODAL_VERSION
from src.web_api.zone_routes import (
    _format_viewer_chunk,
    _sanitize_viewer_text,
    _slice_chunk_to_page,
    _split_raw_and_ai_visual,
    zone_document_download,
    zone_document_page_image,
)
from src.zone_pages.agent import ZoneAgent, citation_check
from src.zone_pages.stage3d import (
    build_stage3d_bundle,
    build_verified_multimodal_locator_block,
    build_visual_evidence_items,
)
from tests.knowledge_access.test_authority import fixture_context, subject


def _compiled_mm_di(content: str, src_ref: dict, item: dict) -> dict:
    return {
        'compiled': {
            'processing_version': 'km-compile-1',
            'source': src_ref,
            'source_dependencies': [src_ref],
            'chunk_digest': hashlib.sha256(content.encode()).hexdigest(),
            'multimodal_schema': STAGE3C_MULTIMODAL_VERSION,
        },
        'observations': [],
        'multimodal': {
            'version': STAGE3C_MULTIMODAL_VERSION,
            'items': [{**item, 'source_version': dict(src_ref)}],
        },
    }


def _synthetic_multimodal_passages():
    """Synthetic multi-page PDF passages with compiled multimodal evidence + unrelated noise chunks."""
    rev = 'aaaaaaaa-1111-4111-8111-aaaaaaaaaaaa:v1'
    src_ref = {'document_id': 'aaaaaaaa-1111-4111-8111-aaaaaaaaaaaa', 'version': 1, 'source_type': 'TestReport', 'source_entity_id': None}
    c_p8 = 'Test Architecture Diagram Figure 1 Host Controller RF Tester DUT-X900 Traffic Gen Figure 2 SA mode\nCONFIDENTIAL\nPage: 8/12'
    c_p9 = 'DUT-X900 Photos Front Rear\nCONFIDENTIAL\nPage: 9/12'
    mm_p8 = {
        'image_id': 'p8-abcd1234abcd1234', 'page': 8, 'image_category': 'architecture_diagram',
        'evidence_type': 'vision_description', 'verification_status': 'vision_unverified',
        'formal_measurement_eligible': False, 'pass_fail_eligible': False,
        'asset_locator': {'kind': 'pdf_page', 'page': 8, 'revision_id': rev},
        'visual_description': 'Two block diagrams: Figure 1 shows Host Controller, RF Tester, DUT-X900, and Traffic Gen connected by Ethernet and RF cable. Figure 2 shows SA mode instead of LTE.',
        'recognized_labels': ['Host Controller', 'RF Tester', 'DUT-X900', 'Traffic Gen', 'Ethernet', 'CONFIDENTIAL'],
        'ocr_text': 'Page: 8/12\nHost Controller RF Tester DUT-X900 Traffic Gen',
        'original_viewer_anchor': {'revision_id': rev, 'page': 8, 'viewer_url': '/api/knowledge/sources/TestReport/aaaaaaaa-1111-4111-8111-aaaaaaaaaaaa/1?page=8'},
    }
    mm_p9 = {
        'image_id': 'p9-ef567890ef567890', 'page': 9, 'image_category': 'dut_photo',
        'evidence_type': 'vision_description', 'verification_status': 'vision_unverified',
        'formal_measurement_eligible': False, 'pass_fail_eligible': False,
        'asset_locator': {'kind': 'pdf_page', 'page': 9, 'revision_id': rev},
        'visual_description': 'Two photos of DUT-X900 front and rear panels inside a shielded RF chamber with four external antennas.',
        'recognized_labels': ['Front', 'Rear', 'DUT-X900'],
        'ocr_text': 'Front Rear',
        'original_viewer_anchor': {'revision_id': rev, 'page': 9, 'viewer_url': '/api/knowledge/sources/TestReport/aaaaaaaa-1111-4111-8111-aaaaaaaaaaaa/1?page=9'},
    }
    noise = 'Noise table content ' + ('| col1 | col2 | col3 | 123.4 |\n' * 40)
    return [
        {
            'source': 'SYNTH-TR-X900-V1.pdf', 'original_file_name': 'SYNTH-TR-X900-V1.pdf',
            'revision_id': rev, 'location_label': '第 1 頁', 'publisher': '測試報告（CSIT）',
            'analysis_eligible': True, 'evidence_kind': 'document_fact', 'source_reference': src_ref,
            'content': noise, 'compiled': True, 'document_intelligence': {},
        },
        {
            'source': 'SYNTH-TR-X900-V1.pdf', 'original_file_name': 'SYNTH-TR-X900-V1.pdf',
            'revision_id': rev, 'location_label': '第 9 頁', 'publisher': '測試報告（CSIT）',
            'analysis_eligible': True, 'evidence_kind': 'document_fact', 'source_reference': src_ref,
            'content': c_p9, 'compiled': True, 'document_intelligence': _compiled_mm_di(c_p9, src_ref, mm_p9),
        },
        {
            'source': 'SYNTH-TR-X900-V1.pdf', 'original_file_name': 'SYNTH-TR-X900-V1.pdf',
            'revision_id': rev, 'location_label': '第 8 頁', 'publisher': '測試報告（CSIT）',
            'analysis_eligible': True, 'evidence_kind': 'document_fact', 'source_reference': src_ref,
            'content': c_p8, 'compiled': True, 'document_intelligence': _compiled_mm_di(c_p8, src_ref, mm_p8),
        },
        {
            'source': 'SYNTH-TR-X900-V1.pdf', 'original_file_name': 'SYNTH-TR-X900-V1.pdf',
            'revision_id': rev, 'location_label': '第 11 頁', 'publisher': '測試報告（CSIT）',
            'analysis_eligible': True, 'evidence_kind': 'document_fact', 'source_reference': src_ref,
            'content': noise, 'compiled': True, 'document_intelligence': {},
        },
    ]


class MultimodalPerfAndViewerTests(unittest.TestCase):
    def setUp(self):
        c, client = fixture_context(subject(), {})
        self.addCleanup(client.close)
        self.context = replace(c, permissions=Permissions(False, 'admin'))
        cm = knowledge_scope(self.context)
        cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)

    def test_multimodal_context_compaction_drops_unrelated_noise_and_keeps_exact_refs(self):
        passages = _synthetic_multimodal_passages()
        q = '請說明 SYNTH-TR-X900 報告第 8 頁的測試架構圖與第 9 頁的 DUT 外觀圖片，並指出原圖頁碼定位。'
        bundle = build_stage3d_bundle(
            question=q, passages=passages,
            activation={'active': True, 'use_compiled': True, 'use_structured': False, 'use_multimodal': True},
            mode_label='global', compiled_chunks_reused=4,
        )
        self.assertEqual(bundle['mm_passage_indices'], [1, 2])
        agent = ZoneAgent(SimpleNamespace(search=Mock(return_value=[])), Mock())

        with patch.dict(os.environ, {'KM_LOCAL_MULTIMODAL_OPTIMIZE': '1'}):
            msgs_opt = agent._messages('產品驗證專區', q, [], passages, stage3d_context=bundle['context_block'], compact_local=True, stage3d_bundle=bundle)
        with patch.dict(os.environ, {'KM_LOCAL_MULTIMODAL_OPTIMIZE': '0'}):
            msgs_off = agent._messages('產品驗證專區', q, [], passages, stage3d_context=bundle['context_block'], compact_local=True, stage3d_bundle=bundle)

        user_opt = msgs_opt[-1]['content']
        user_off = msgs_off[-1]['content']
        sys_opt = msgs_opt[0]['content']
        sys_off = msgs_off[0]['content']
        self.assertIn('[S2]', user_opt)
        self.assertIn('[S3]', user_opt)
        self.assertNotIn('[S1]', user_opt)
        self.assertNotIn('[S4]', user_opt)
        self.assertLess(len(user_opt), len(user_off) * 0.65)
        self.assertLess(len(sys_opt), len(sys_off) * 0.65)
        self.assertIn('[S1]', user_off)

        loc_blk = build_verified_multimodal_locator_block(bundle['mm_records'])
        self.assertIn('原圖頁碼定位：', loc_blk)
        self.assertIn('第 8 頁', loc_blk)
        self.assertIn('[S3]', loc_blk)
        self.assertIn('第 9 頁', loc_blk)
        self.assertIn('[S2]', loc_blk)

        # Visual evidence items strictly match cited multimodal pages only, zero asset:// leak
        cited = [
            {'ref': 'S3', 'source': 'SYNTH-TR-X900-V1.pdf', 'revision_id': passages[2]['revision_id']},
            {'ref': 'S2', 'source': 'SYNTH-TR-X900-V1.pdf', 'revision_id': passages[1]['revision_id']},
        ]
        vis = build_visual_evidence_items(bundle['mm_records'], passages, cited, 'csit')
        self.assertEqual([v['page'] for v in vis], [8, 9])
        self.assertEqual([v['ref'] for v in vis], ['S3', 'S2'])
        self.assertIn('Figure 1', vis[0]['figure_label'])
        self.assertIn('Figure 2', vis[0]['figure_label'])
        self.assertIn('/api/zones/csit/documents/', vis[0]['thumb_url'])
        self.assertNotIn('asset://', str(vis))
        # Uncited pages are excluded
        vis_only_p9 = build_visual_evidence_items(bundle['mm_records'], passages, [cited[1]], 'csit')
        self.assertEqual([v['page'] for v in vis_only_p9], [9])

    def test_single_paragraph_multi_figure_preserves_figure1_never_silently_pruned(self):
        """Regression test reproducing Owner 2026-12-31 task 93b3caf5 where prune() deleted Figure 1."""
        passages = _synthetic_multimodal_passages()
        agent = ZoneAgent(SimpleNamespace(search=Mock(return_value=[])), Mock())
        budget = SimpleNamespace(
            check=lambda: None,
            completion_window=nullcontext,
            calls=1, output_reserved=0, input_bytes=0, deadline=9999999999.0, clock=lambda: 0.0,
        )
        repair_llm = Mock(side_effect=AssertionError('Zero-LLM alignment must preserve Figure 1 without 2nd LLM call'))
        # Single paragraph mixing [S3] and [S2], with sentences 1 & 2 (Figure 1) uncited before Figure 2 [S3]
        draft_owner_uat = (
            "第 8 頁顯示測試架構圖，包含兩個方塊圖。"
            "圖 1 展示包含 Host Controller、RF Tester、DUT-X900 和 Traffic Gen 的連接設置。"
            "圖 2 顯示類似的設置，但使用 SA 模式代替 LTE [S3]。"
            "第 9 頁的圖片展示了 DUT-X900 的正面和背面，配有多支外接天線 [S2]。\n"
            "追問：DUT-X900 的主要吞吐量數據為何？"
        )
        with patch.dict(os.environ, {'KM_LOCAL_MULTIMODAL_OPTIMIZE': '1'}):
            repaired, diag = agent._repair_citations(draft_owner_uat, passages, [], budget, complete_fn=repair_llm)
        self.assertEqual(diag['status'], 'aligned_deterministic')
        self.assertIn('圖 1 展示包含 Host Controller', repaired)
        self.assertIn('圖 2 顯示類似的設置', repaired)
        self.assertIn('第 9 頁的圖片', repaired)
        repair_llm.assert_not_called()
        final_check = citation_check(repaired, passages)
        self.assertEqual(final_check['status'], 'source_referenced')
        self.assertEqual(final_check['summary']['values_not_found'], 0)

    def test_deterministic_citation_alignment_avoids_second_llm_call_without_relaxing_values(self):
        passages = _synthetic_multimodal_passages()
        agent = ZoneAgent(SimpleNamespace(search=Mock(return_value=[])), Mock())
        budget = SimpleNamespace(
            check=lambda: None,
            completion_window=nullcontext,
            calls=1, output_reserved=0, input_bytes=0, deadline=9999999999.0, clock=lambda: 0.0,
        )
        repair_llm = Mock(side_effect=AssertionError('Second LLM repair call must NOT fire when deterministic alignment verifies cleanly'))

        draft_ok = (
            "### 測試架構與 DUT 外觀\n"
            "第 8 頁展示了測試架構圖。架構圖包含 Host Controller 與 RF Tester。\n"
            "DUT-X900 與 Traffic Gen 透過 Ethernet 與 RF 連接。[S3]\n\n"
            "第 9 頁包含 DUT-X900 的正面與背面照片。設備是一個配有外接天線的測試機台。照片背景顯示了屏蔽暗室環境。[S2]\n"
            "追問：DUT-X900 的主要吞吐量數據為何？"
        )
        with patch.dict(os.environ, {'KM_LOCAL_MULTIMODAL_OPTIMIZE': '1'}):
            repaired, diag = agent._repair_citations(draft_ok, passages, [], budget, complete_fn=repair_llm)
        self.assertEqual(diag['status'], 'aligned_deterministic')
        self.assertFalse(diag['attempted'])
        repair_llm.assert_not_called()
        final_check = citation_check(repaired, passages)
        self.assertEqual(final_check['status'], 'source_referenced')
        self.assertEqual(final_check['summary']['values_not_found'], 0)

        # Negative 1 (SAFETY): uncited sentence with FABRICATED number (999 Mbps) MUST NOT be aligned!
        draft_fabricated = (
            "第 8 頁測試架構達到 999 Mbps 吞吐量。圖中包含 Host Controller 與 DUT-X900 [S3]。"
        )
        repair_llm_neg = Mock(return_value="第 8 頁包含 Host Controller 與 DUT-X900 [S3]。")
        with patch.dict(os.environ, {'KM_LOCAL_MULTIMODAL_OPTIMIZE': '1'}):
            repaired_neg, diag_neg = agent._repair_citations(draft_fabricated, passages, [], budget, complete_fn=repair_llm_neg)
        self.assertNotEqual(diag_neg['status'], 'aligned_deterministic')
        self.assertNotIn('999 Mbps', repaired_neg)

        # Negative 2 (SAFETY): uncited prose with ZERO grounding in passage MUST NOT be aligned!
        draft_ungrounded = (
            "### 無關段落\n"
            "完全憑空捏造的採購合約條款。另一個毫無依據的財務預測。\n"
            "還有一句沒有根據的市場聲明。圖中包含 Host Controller 與 DUT-X900 [S3]。"
        )
        repair_llm_neg2 = Mock(return_value="圖中包含 Host Controller 與 DUT-X900 [S3]。")
        with patch.dict(os.environ, {'KM_LOCAL_MULTIMODAL_OPTIMIZE': '1'}):
            repaired_neg2, diag_neg2 = agent._repair_citations(draft_ungrounded, passages, [], budget, complete_fn=repair_llm_neg2)
        self.assertNotEqual(diag_neg2['status'], 'aligned_deterministic')
        self.assertNotIn('採購合約條款', repaired_neg2)

    def test_viewer_chunk_slicing_sanitizes_asset_uris_and_separates_raw_vs_ai_visual(self):
        # Multi-page chunk [7, 8] where page 8 is only asset:// links -> must drop cleanly for page 8!
        c78 = {
            'chunk_index': 11,
            'location': {'kind': 'pdf_page', 'pages': [7, 8]},
            'location_label': '第 7、8 頁',
            'content': (
                'Base Station Amarisoft\nSIM Card XLB Test Card\nPage : 7 / 18\n\n'
                '## PDF 頁面 8\n- 頁面快照引用：asset://pdf/source-123/pages/page-008.png\n'
                '- 內嵌圖片：\n  - 圖片 1：asset://pdf/source-123/embedded/page-008/img-01.jpg'
            ),
        }
        self.assertIsNone(_format_viewer_chunk(c78, target_page=8))

        # Multi-page chunk [8, 9, 11] queried for page 9 -> keeps ONLY page 9, separates Vision block, strips Page 8 & 11
        c8911 = {
            'chunk_index': 46,
            'location': {'kind': 'pdf_page', 'pages': [8, 9, 11]},
            'location_label': '第 8、9、11 頁',
            'content': (
                'Page: 8/18\n\n'
                '### PDF 第 9 頁圖片（p9-abc｜generic_figure）\n'
                '【Vision 視覺描述（非原文實測值，請回連原圖核對）】\n'
                '- 視覺說明：Two photos of DUT Front and Back.\n\n'
                '### PDF 第 11 頁圖片（p11-def｜generic_figure）\n'
                '【Vision 視覺描述（非原文實測值）】\n'
                '- 視覺說明：Unrelated page 11 summary.'
            ),
        }
        f9 = _format_viewer_chunk(c8911, target_page=9)
        self.assertIsNotNone(f9)
        self.assertEqual(f9['location_label'], '第 9 頁')
        self.assertFalse(f9['cross_page'])
        self.assertEqual(len(f9['ai_visual_descriptions']), 1)
        self.assertIn('Two photos of DUT', f9['ai_visual_descriptions'][0])
        self.assertNotIn('Unrelated page 11', f9['content'])
        self.assertNotIn('asset://', _sanitize_viewer_text(c78['content']))

    def test_download_inline_and_acl_protected_page_image_security(self):
        import io
        from PIL import Image

        rev = 'aaaaaaaa-1111-4111-8111-aaaaaaaaaaaa:v1'
        doc = {'_source_key': 'sk1', 'revision_id': rev}
        ref = SimpleNamespace(source_type='TestReport', document_id='aaaaaaaa-1111-4111-8111-aaaaaaaaaaaa', version=1)
        self.context.references[('sk1', rev)] = ref
        req = SimpleNamespace(state=SimpleNamespace(km_identity={'sub': 'u1', 'instance_id': 'i1'}))

        # Create real 1-page raster PNG and real 2-page PDF in memory for testing
        buf_png = io.BytesIO()
        Image.new('RGB', (120, 80), color=(20, 120, 200)).save(buf_png, format='PNG')
        png_payload = buf_png.getvalue()

        buf_pdf = io.BytesIO()
        Image.new('RGB', (200, 140), color=(240, 240, 240)).save(
            buf_pdf, format='PDF', save_all=True, append_images=[Image.new('RGB', (200, 140), color=(220, 230, 240))]
        )
        pdf_payload = buf_pdf.getvalue()

        def _fake_stream(payload: bytes, status: int = 200):
            class _Resp:
                status_code = status
                def __enter__(self): return self
                def __exit__(self, *a): return False
                def iter_bytes(self): yield payload
            return SimpleNamespace(
                base='https://csit.example.test',
                auth=SimpleNamespace(headers=lambda scopes: {'Authorization': 'Bearer tok'}),
                http=SimpleNamespace(stream=lambda method, url, headers: _Resp()),
            )

        with patch('src.web_api.zone_routes._doc', return_value=doc), \
             patch.object(type(self.context), 'require', return_value=None), \
             patch('src.csit_access.authority_client', return_value=_fake_stream(pdf_payload)):
            r_inline = asyncio.run(zone_document_download('hub', rev, req, inline=True))
            self.assertEqual(r_inline.media_type, 'application/pdf')
            self.assertIn('inline', r_inline.headers['Content-Disposition'])
            self.assertEqual(r_inline.headers['Cache-Control'], 'no-store')

            r_default = asyncio.run(zone_document_download('hub', rev, req, inline=False))
            self.assertEqual(r_default.media_type, 'application/octet-stream')
            self.assertIn('attachment', r_default.headers['Content-Disposition'])

            # Page-image endpoint renders page 2 of real PDF if pypdfium2 is installed (or tests raster PNG below)
            try:
                import pypdfium2  # noqa: F401
                has_pdfium = True
            except ImportError:
                has_pdfium = False
            if has_pdfium:
                r_img = asyncio.run(zone_document_page_image('hub', rev, req, page=2, width=400))
                self.assertEqual(r_img.media_type, 'image/png')
                self.assertTrue(r_img.body.startswith(b'\x89PNG\r\n\x1a\n'))
                self.assertEqual(r_img.headers['Cache-Control'], 'no-store, private')
                self.assertEqual(r_img.headers['X-Content-Type-Options'], 'nosniff')
                # Out-of-range page 99 -> 404
                with self.assertRaises(HTTPException) as ctx_404:
                    asyncio.run(zone_document_page_image('hub', rev, req, page=99, width=400))
                self.assertEqual(ctx_404.exception.status_code, 404)

        # Direct raster PNG page 1 -> 200 image/png + no-store; page 2 -> 404
        with patch('src.web_api.zone_routes._doc', return_value=doc), \
             patch.object(type(self.context), 'require', return_value=None), \
             patch('src.csit_access.authority_client', return_value=_fake_stream(png_payload)):
            r_png = asyncio.run(zone_document_page_image('hub', rev, req, page=1, width=300))
            self.assertEqual(r_png.media_type, 'image/png')
            self.assertTrue(r_png.body.startswith(b'\x89PNG\r\n\x1a\n'))
            self.assertEqual(r_png.headers['Cache-Control'], 'no-store, private')
            with self.assertRaises(HTTPException) as ctx_p2:
                asyncio.run(zone_document_page_image('hub', rev, req, page=2, width=300))
            self.assertEqual(ctx_p2.exception.status_code, 404)

        # Non-PDF/non-image bytes -> download stays attachment (no HTML/XSS), page-image returns 404
        with patch('src.web_api.zone_routes._doc', return_value=doc), \
             patch.object(type(self.context), 'require', return_value=None), \
             patch('src.csit_access.authority_client', return_value=_fake_stream(b'<html><script>alert(1)</script></html>')):
            r_nonpdf = asyncio.run(zone_document_download('hub', rev, req, inline=True))
            self.assertEqual(r_nonpdf.media_type, 'application/octet-stream')
            self.assertIn('attachment', r_nonpdf.headers['Content-Disposition'])
            with self.assertRaises(HTTPException) as ctx_fmt:
                asyncio.run(zone_document_page_image('hub', rev, req, page=1, width=400))
            self.assertEqual(ctx_fmt.exception.status_code, 404)

        # Revoked / unauthorized ACL MUST block page-image (Fail-Closed!)
        with patch('src.web_api.zone_routes._doc', return_value=doc), \
             patch.object(type(self.context), 'require', side_effect=AccessDenied('KM_SOURCE_ACL_DENIED')):
            with self.assertRaises(AccessDenied):
                asyncio.run(zone_document_page_image('hub', rev, req, page=1, width=400))


if __name__ == '__main__':
    unittest.main()
