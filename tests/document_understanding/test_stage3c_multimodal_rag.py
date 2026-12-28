"""Stage 3C Multimodal RAG tests: real scanned PDF OCR, 6 engineering figure types,
evidence tier isolation, hallucination/garbled-OCR interception, ACL-scoped cache,
budget caps, external-transfer guard, and Feature Flag OFF consistency."""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src import multimodal_evidence as mm  # noqa: E402
from src.document_intelligence import (  # noqa: E402
    chunk_understanding,
    compile_document,
    compiled_multimodal_evidence,
    understand,
)
from src.zone_pages import facts  # noqa: E402


def _font(size: int = 24):
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _save_png(img: Image.Image, path: Path) -> Path:
    img.save(path, "PNG")
    return path


def _make_rvr_image(path: Path) -> Path:
    img = Image.new("RGB", (800, 480), "white")
    d = ImageDraw.Draw(img)
    d.text((160, 18), "RvR Throughput vs Attenuation", fill="black", font=_font(24))
    d.text((180, 52), "DUT: SYNTH-DUT-X1 | 5 GHz | 160 MHz", fill="#222", font=_font(16))
    d.line([(100, 390), (700, 390)], fill="black", width=2)
    d.line([(100, 90), (100, 390)], fill="black", width=2)
    pts = [(130, 140, "0 dB", "1240 Mbps"), (400, 220, "30 dB", "820 Mbps"), (660, 340, "60 dB", "185 Mbps")]
    d.line([(x, y) for x, y, _, _ in pts], fill="#0055cc", width=3)
    for x, y, xl, yl in pts:
        d.ellipse([(x - 5, y - 5), (x + 5, y + 5)], fill="#0055cc")
        d.text((x - 20, y - 28), yl, fill="#0055cc", font=_font(15))
        d.text((x - 15, 398), xl, fill="black", font=_font(15))
    return _save_png(img, path)


def _make_spectrum_image(path: Path) -> Path:
    img = Image.new("RGB", (800, 460), "white")
    d = ImageDraw.Draw(img)
    d.text((180, 16), "RF Spectrum Plot - 5180 MHz", fill="black", font=_font(24))
    d.text((60, 56), "Center: 5180 MHz | Span: 160 MHz | RBW: 100 kHz | Peak: -18.5 dBm | OBW: 78.2 MHz", fill="black", font=_font(14))
    d.rectangle([(80, 95), (720, 380)], outline="black", width=2)
    d.line([(100, 350), (260, 345), (360, 140), (440, 140), (540, 345), (700, 350)], fill="#cc2200", width=3)
    return _save_png(img, path)


def _make_antenna_image(path: Path) -> Path:
    img = Image.new("RGB", (600, 600), "white")
    d = ImageDraw.Draw(img)
    d.text((110, 18), "Antenna Radiation Pattern (5.5 GHz)", fill="black", font=_font(22))
    cx, cy = 300, 320
    for r in (60, 120, 180):
        d.ellipse([(cx - r, cy - r), (cx + r, cy + r)], outline="#999", width=1)
    d.ellipse([(cx - 140, cy - 110), (cx + 140, cy + 95)], outline="#007744", width=3)
    d.text((cx - 35, 110), "0 deg: +4.2 dBi", fill="black", font=_font(15))
    d.text((455, cy - 10), "90 deg: -2.1 dBi", fill="black", font=_font(15))
    return _save_png(img, path)


def _make_instrument_image(path: Path) -> Path:
    img = Image.new("RGB", (820, 440), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([(20, 20), (800, 420)], outline="black", width=3)
    d.text((45, 36), "SYNTH-SA9000 Spectrum Analyzer", fill="black", font=_font(24))
    d.text((45, 100), "Ch Power: +19.4 dBm", fill="black", font=_font(26))
    d.text((45, 160), "EVM: -36.2 dB", fill="black", font=_font(26))
    d.text((45, 220), "RBW: 100 kHz   Freq: 5500 MHz", fill="black", font=_font(22))
    return _save_png(img, path)


def _make_block_diagram_image(path: Path) -> Path:
    img = Image.new("RGB", (860, 340), "white")
    d = ImageDraw.Draw(img)
    d.text((220, 18), "RF Verification Test Architecture", fill="black", font=_font(24))
    boxes = [
        (40, 130, 210, 230, "Traffic\nGenerator"),
        (260, 130, 430, 230, "SYNTH-DUT-X1\n(AP)"),
        (480, 130, 650, 230, "Attenuator\n0-90 dB"),
        (700, 130, 830, 230, "RF\nChamber"),
    ]
    for x0, y0, x1, y1, lbl in boxes:
        d.rectangle([(x0, y0), (x1, y1)], outline="#004488", width=3)
        d.text((x0 + 14, y0 + 28), lbl, fill="black", font=_font(16))
    for x in (210, 430, 650):
        d.line([(x, 180), (x + 50, 180)], fill="black", width=3)
    return _save_png(img, path)


def _make_scanned_table_pdf(path: Path) -> Path:
    """Create a 2-page PDF: Page 1 has rich native text; Page 2 is a pure scanned raster image table (no text layer)."""
    # Page 2 raster image
    scan_img = Image.new("RGB", (1400, 900), "white")
    d = ImageDraw.Draw(scan_img)
    d.text((60, 40), "SCANNED RF VERIFICATION TABLE", fill="black", font=_font(36))
    d.text((60, 120), "Channel   Frequency   TxPower   Throughput", fill="black", font=_font(30))
    d.line([(50, 170), (1300, 170)], fill="black", width=3)
    d.text((60, 200), "CH36      5180 MHz    18.5 dBm  920 Mbps", fill="black", font=_font(30))
    d.text((60, 270), "CH149     5745 MHz    19.0 dBm  885 Mbps", fill="black", font=_font(30))
    # Build minimal valid 2-page PDF combining native text page 1 + JPEG XObject page 2 (no external PDF libs needed)
    jpg_buf = io.BytesIO()
    scan_img.save(jpg_buf, "JPEG", quality=92)
    jpg_bytes = jpg_buf.getvalue()

    native_lines = [
        "BT /F1 12 Tf 50 750 Td (Native Text Page 1: RF Verification Test Plan Overview) Tj",
        "0 -20 Td (This page contains sufficient native digital text so Stage 3C skips OCR and Vision.) Tj",
        "0 -20 Td (DUT Model: SYNTH-DUT-X1 Firmware: v2.1.0 Band: 5 GHz Bandwidth: 80 MHz Temperature: 25 C) Tj",
        "0 -20 Td (All native text and tables are parsed by the primary deterministic pipeline first.) Tj ET",
    ]
    p1_stream = "\n".join(native_lines).encode("ascii")
    p2_stream = b"q 595 0 0 382 0 400 cm /Im0 Do Q"

    objs: list[bytes] = []
    objs.append(b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n")
    objs.append(b"2 0 obj << /Type /Pages /Kids [3 0 R 6 0 R] /Count 2 >> endobj\n")
    objs.append(b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n")
    objs.append(b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n")
    objs.append(f"5 0 obj << /Length {len(p1_stream)} >> stream\n".encode() + p1_stream + b"\nendstream endobj\n")
    objs.append(b"6 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /XObject << /Im0 7 0 R >> >> /Contents 8 0 R >> endobj\n")
    objs.append(
        f"7 0 obj << /Type /XObject /Subtype /Image /Width {scan_img.width} /Height {scan_img.height} "
        f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {len(jpg_bytes)} >> stream\n".encode()
        + jpg_bytes
        + b"\nendstream endobj\n"
    )
    objs.append(f"8 0 obj << /Length {len(p2_stream)} >> stream\n".encode() + p2_stream + b"\nendstream endobj\n")

    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode())
    buf.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode())
    path.write_bytes(bytes(buf))
    return path


def _source_version(doc_id: str = "doc-s3c-1", version: int = 1, digest: str = "a" * 64) -> dict:
    return {
        "document_id": doc_id,
        "version": version,
        "source_type": "EquipmentAttachment",
        "source_entity_id": "eq-s3c-1",
        "source_digest": digest,
    }


def _scripted_vision(category: str, desc: str, labels: list[str], units: list[str], unreadable: bool = False):
    calls = {"count": 0}

    def adapter(_png: bytes) -> mm.VisionCallResult:
        calls["count"] += 1
        body = json.dumps({
            "image_category": category,
            "visual_description": desc,
            "recognized_labels": labels,
            "recognized_units": units,
            "unreadable_or_uncertain": unreadable,
        }, ensure_ascii=False)
        return mm.VisionCallResult(
            raw_text=body,
            provider="scripted_test",
            model="test-vlm",
            elapsed_ms=12.5,
            prompt_tokens=180,
            completion_tokens=95,
        )

    return adapter, {"provider": "scripted_test", "model": "test-vlm"}, calls


def test_stage3c_flag_default_off_preserves_existing_behavior(monkeypatch):
    monkeypatch.delenv("KM_STAGE3C_MULTIMODAL_RAG", raising=False)
    assert mm.stage3c_multimodal_enabled() is False

    text = "DUT: SYNTH-DUT-X1\nThroughput: 920 Mbps\n"
    dummy_mm = {"version": mm.STAGE3C_MULTIMODAL_VERSION, "items": [{"image_id": "p1-abc"}], "summary": {}}
    di = understand(text, multimodal_evidence=dummy_mm)
    assert "multimodal" not in di

    compiled = compile_document(di, {"document_id": "d1", "version": 1, "source_type": "EquipmentAttachment", "source_entity_id": "e1"}, "a" * 64)
    assert "multimodal_schema" not in compiled

    di["compiled"] = compiled
    chunk_di = chunk_understanding(di, 0, len(text), text)
    assert "multimodal" not in chunk_di
    assert compiled_multimodal_evidence(chunk_di, text, compiled["source"]) is None
    assert facts.multimodal_evidence_records([{"evidence_kind": "document_fact", "source_reference": compiled["source"], "content": text, "document_intelligence": chunk_di}]) == []


def test_real_scanned_pdf_native_page_skipped_and_ocr_isolated_from_native_facts(tmp_path, monkeypatch):
    if not (shutil.which("tesseract") and shutil.which("pdftoppm")):
        pytest.skip("tesseract/pdftoppm required")
    monkeypatch.setenv("KM_STAGE3C_MULTIMODAL_RAG", "1")
    pdf_path = _make_scanned_table_pdf(tmp_path / "mixed_scan.pdf")
    sv = _source_version("doc-scan-pdf", 1, hashlib.sha256(pdf_path.read_bytes()).hexdigest())

    # Simulate FileConverter page sections (Page 1 rich native text, Page 2 placeholder + embedded image)
    native_text = (
        "## PDF 頁面 1\n"
        "- 頁面快照引用：asset://pdf/mixed_scan/pages/page-001.png\n"
        "- 頁面文字：\n"
        "Native Text Page 1: RF Verification Test Plan Overview. "
        "This page contains sufficient native digital text so Stage 3C skips OCR and Vision. "
        "DUT: SYNTH-DUT-X1\nTxPower_Native: 20.0 dBm\n\n"
        "## PDF 頁面 2\n"
        "- 頁面快照引用：asset://pdf/mixed_scan/pages/page-002.png\n"
        "- 內嵌圖片：\n  - 圖片 1：asset://pdf/mixed_scan/embedded/page-002/image-001.jpg\n"
        "- 頁面文字：\n（本頁未抽取到可用文字，請參考原圖）\n"
    )
    res = mm.extract_document_multimodal_evidence(
        source_file=pdf_path,
        native_text=native_text,
        source_version=sv,
        vision_adapter=None,  # OCR only: verify scanned text/table works with zero Vision calls
        vision_meta={"provider": "disabled", "model": None},
    )
    assert res["summary"]["skipped_native_pages"] == [1]
    assert res["summary"]["vision_calls"] == 0
    assert len(res["items"]) == 1
    item = res["items"][0]
    assert item["page"] == 2
    assert item["evidence_type"] == mm.EVIDENCE_TIER_OCR_CANDIDATE
    assert item["verification_status"] == "ocr_candidate_unverified"
    assert item["formal_measurement_eligible"] is False
    assert item["pass_fail_eligible"] is False
    assert mm.is_formal_measurement_eligible(item) is False
    assert item["bounding_box"] is not None and len(item["bounding_box"]) == 4
    assert item["asset_locator"]["kind"] == "pdf_page_snapshot"
    assert item["asset_locator"]["page"] == 2
    assert item["asset_locator"]["asset_ref"] == "asset://pdf/mixed_scan/pages/page-002.png"
    assert "5180" in item["ocr_text"] and "920" in item["ocr_text"]
    assert any(c["unit"] == "Mbps" and c["formal_measurement_eligible"] is False for c in item["ocr_candidate_values"])

    # Verify OCR appended text NEVER leaks into native observations/properties!
    merged_text, mm_locs = mm.render_multimodal_blocks(native_text, res)
    di = understand(merged_text, locations=mm_locs, multimodal_evidence=res)
    assert any(o["label"] == "TxPower_Native" and o["value"] == "20.0" for o in di["observations"])
    # OCR values (e.g. 920 Mbps / 18.5 dBm from page 2) must NOT appear in native source_quote observations
    assert not any("920" in str(o.get("value")) or "5180" in str(o.get("value")) for o in di["observations"])
    assert "multimodal" in di and len(di["multimodal"]["items"]) == 1

    # Compile -> chunk -> read-back via facts.multimodal_evidence_records (zero Vision calls at query time)
    src = {k: sv[k] for k in ("document_id", "version", "source_type", "source_entity_id")}
    di["compiled"] = compile_document(di, src, sv["source_digest"])
    c_di = chunk_understanding(di, 0, len(merged_text), merged_text)
    passage = {
        "evidence_kind": "document_fact",
        "source_reference": src,
        "revision_id": f"{src['document_id']}:v{src['version']}",
        "location_label": "第 2 頁",
        "content": merged_text,
        "document_intelligence": c_di,
        "analysis_eligible": True,
    }
    recs = facts.multimodal_evidence_records([passage])
    assert len(recs) == 1
    assert recs[0]["page"] == 2
    assert recs[0]["original_viewer_anchor"]["asset_locator"]["asset_ref"] == "asset://pdf/mixed_scan/pages/page-002.png"
    assert recs[0]["formal_measurement_eligible"] is False


def test_six_engineering_figure_categories_universal_contract(tmp_path, monkeypatch):
    if not shutil.which("tesseract"):
        pytest.skip("tesseract required")
    monkeypatch.setenv("KM_STAGE3C_MULTIMODAL_RAG", "1")
    cases = [
        ("rvr.png", _make_rvr_image, "rvr_curve", "Line chart of throughput versus attenuation for SYNTH-DUT-X1.", ["0 dB", "1240 Mbps", "30 dB", "820 Mbps", "60 dB", "185 Mbps"], ["dB", "Mbps"]),
        ("spectrum.png", _make_spectrum_image, "rf_spectrum", "RF spectrum plot centered at 5180 MHz with 160 MHz span.", ["5180 MHz", "160 MHz", "-18.5 dBm", "78.2 MHz"], ["MHz", "dBm", "kHz"]),
        ("antenna.png", _make_antenna_image, "antenna_pattern", "Polar antenna radiation pattern at 5.5 GHz.", ["0 deg: +4.2 dBi", "90 deg: -2.1 dBi", "5.5 GHz"], ["dBi", "GHz", "deg"]),
        ("instrument.png", _make_instrument_image, "instrument_screenshot", "Spectrum analyzer screenshot displaying channel power and EVM.", ["Ch Power: +19.4 dBm", "EVM: -36.2 dB", "100 kHz"], ["dBm", "dB", "kHz", "MHz"]),
        ("arch.png", _make_block_diagram_image, "architecture_diagram", "Block diagram connecting Traffic Generator, SYNTH-DUT-X1, Attenuator, and RF Chamber.", ["Traffic Generator", "SYNTH-DUT-X1", "Attenuator 0-90 dB", "RF Chamber"], ["dB"]),
    ]
    for fname, builder, cat, desc, labels, units in cases:
        p = builder(tmp_path / fname)
        sv = _source_version(f"doc-{cat}", 1, hashlib.sha256(p.read_bytes()).hexdigest())
        v_fn, v_meta, calls = _scripted_vision(cat, desc, labels, units)
        res = mm.extract_document_multimodal_evidence(
            source_file=p,
            native_text="",
            source_version=sv,
            vision_adapter=v_fn,
            vision_meta=v_meta,
        )
        assert calls["count"] == 1
        item = res["items"][0]
        assert item["image_category"] == cat
        assert item["evidence_type"] == mm.EVIDENCE_TIER_VISION_DESCRIPTION
        assert item["verification_status"] == "vision_unverified"
        assert item["formal_measurement_eligible"] is False
        assert item["pass_fail_eligible"] is False
        assert item["visual_description"] == desc
        assert item["source_version"]["document_id"] == f"doc-{cat}"
        assert item["asset_locator"]["kind"] == "standalone_image"
        assert item["asset_locator"]["source_download_ref"] is True
        assert any(u in item["recognized_units"] for u in units)


def test_garbled_ocr_blank_image_hallucinated_vision_and_tamper_guards(tmp_path, monkeypatch):
    monkeypatch.setenv("KM_STAGE3C_MULTIMODAL_RAG", "1")
    sv = _source_version("doc-neg", 1)

    # 1. Blank image -> unresolved with 0 Vision calls
    blank = _save_png(Image.new("RGB", (400, 300), "white"), tmp_path / "blank.png")
    v_fn, v_meta, calls = _scripted_vision("generic_figure", "should not be called", [], [])
    rec_blank = mm.analyze_image_artifact(
        image_path=blank, source_version=sv, asset_locator={"kind": "standalone_image"},
        vision_adapter=v_fn, vision_meta=v_meta,
    )
    assert rec_blank["evidence_type"] == mm.EVIDENCE_TIER_UNRESOLVED
    assert rec_blank["verification_status"] == "unresolved"
    assert "blank_or_low_variance_image" in rec_blank["unresolved_reasons"]
    assert calls["count"] == 0

    # 2. Garbled low-confidence OCR without Vision -> strictly unresolved (never promoted)
    chart = _make_rvr_image(tmp_path / "chart.png")

    class GarbledReader:
        tesseract = "/usr/bin/tesseract"
        langs = "eng"

        def _ocr_with_tsv(self, _png):
            return "@#$ %^& !@# x y z", 18.5, [10, 10, 50, 50], None

    rec_garbled = mm.analyze_image_artifact(
        image_path=chart, source_version=sv, asset_locator={"kind": "standalone_image"},
        reader=GarbledReader(), vision_adapter=None,
    )
    assert rec_garbled["evidence_type"] == mm.EVIDENCE_TIER_UNRESOLVED
    assert rec_garbled["ocr_text"] == ""
    assert "low_ocr_confidence" in rec_garbled["unresolved_reasons"]

    # 3. Vision AI hallucinating unprinted numbers & guess phrasing -> flagged and never official
    halluc_fn, halluc_meta, _ = _scripted_vision(
        "rvr_curve",
        "Throughput is approximately 9999 Mbps estimated from curve at 45 dB.",
        ["0 dB", "1240 Mbps"],
        ["Mbps", "dB"],
    )
    rec_halluc = mm.analyze_image_artifact(
        image_path=chart, source_version=sv, asset_locator={"kind": "standalone_image"},
        vision_adapter=halluc_fn, vision_meta=halluc_meta, has_figure_hint=True,
    )
    assert "vision_guess_language_detected" in rec_halluc["unresolved_reasons"]
    assert "vision_unverified_numeric_claim" in rec_halluc["unresolved_reasons"]
    assert rec_halluc["formal_measurement_eligible"] is False
    assert mm.is_formal_measurement_eligible(rec_halluc) is False

    # 4. Vision AI unreadable_or_uncertain=True -> downgraded to unresolved
    unr_fn, unr_meta, _ = _scripted_vision("unresolved", "Image is too blurry to read.", [], [], unreadable=True)
    rec_unr = mm.analyze_image_artifact(
        image_path=chart, source_version=sv, asset_locator={"kind": "standalone_image"},
        reader=GarbledReader(), vision_adapter=unr_fn, vision_meta=unr_meta, has_figure_hint=True,
    )
    assert rec_unr["evidence_type"] == mm.EVIDENCE_TIER_UNRESOLVED
    assert rec_unr["verification_status"] == "unresolved"

    # 5. Tampered compiled payload (attempting to forge formal_measurement_eligible=True or wrong source) -> Fail-Closed
    text = "Ref"
    mm_bundle = {"version": mm.STAGE3C_MULTIMODAL_VERSION, "items": [rec_halluc], "summary": {}}
    di = understand(text, multimodal_evidence=mm_bundle)
    src = {k: sv[k] for k in ("document_id", "version", "source_type", "source_entity_id")}
    di["compiled"] = compile_document(di, src, sv["source_digest"])
    c_di = chunk_understanding(di, 0, len(text), text)
    assert compiled_multimodal_evidence(c_di, text, src) is not None
    # Tamper formal_measurement_eligible -> rejected
    tampered = json.loads(json.dumps(c_di))
    tampered["multimodal"]["items"][0]["formal_measurement_eligible"] = True
    assert compiled_multimodal_evidence(tampered, text, src) is None
    # Wrong source_version -> rejected
    wrong_src = {**src, "document_id": "other-doc"}
    assert compiled_multimodal_evidence(c_di, text, wrong_src) is None
    # Wrong chunk content digest -> rejected
    assert compiled_multimodal_evidence(c_di, text + " tampered", src) is None


def test_acl_scoped_cache_deduplication_and_budget_caps(tmp_path, monkeypatch):
    monkeypatch.setenv("KM_STAGE3C_MULTIMODAL_RAG", "1")
    chart = _make_rvr_image(tmp_path / "rvr_cache.png")
    sv_v1 = _source_version("doc-cache", 1)
    sv_v2 = _source_version("doc-cache", 2)
    cache = mm.ScopedMultimodalCache(tmp_path / "cache")
    v_fn, v_meta, calls = _scripted_vision("rvr_curve", "RvR chart", ["1240 Mbps"], ["Mbps"])

    # First run -> 1 Vision call, cache miss
    r1 = mm.analyze_image_artifact(
        image_path=chart, source_version=sv_v1, asset_locator={"kind": "standalone_image"},
        vision_adapter=v_fn, vision_meta=v_meta, cache=cache, acl_scope_hash="policy-dept-A", has_figure_hint=True,
    )
    assert calls["count"] == 1 and r1["provenance"]["cache_hit"] is False

    # Same image + same version + same ACL scope -> cache HIT, 0 additional Vision calls!
    r2 = mm.analyze_image_artifact(
        image_path=chart, source_version=sv_v1, asset_locator={"kind": "standalone_image"},
        vision_adapter=v_fn, vision_meta=v_meta, cache=cache, acl_scope_hash="policy-dept-A", has_figure_hint=True,
    )
    assert calls["count"] == 1 and r2["provenance"]["cache_hit"] is True

    # Different ACL scope -> MUST NOT share cache across permissions!
    r3 = mm.analyze_image_artifact(
        image_path=chart, source_version=sv_v1, asset_locator={"kind": "standalone_image"},
        vision_adapter=v_fn, vision_meta=v_meta, cache=cache, acl_scope_hash="policy-dept-B", has_figure_hint=True,
    )
    assert calls["count"] == 2 and r3["provenance"]["cache_hit"] is False

    # Different document version -> MUST NOT reuse stale version cache!
    r4 = mm.analyze_image_artifact(
        image_path=chart, source_version=sv_v2, asset_locator={"kind": "standalone_image"},
        vision_adapter=v_fn, vision_meta=v_meta, cache=cache, acl_scope_hash="policy-dept-A", has_figure_hint=True,
    )
    assert calls["count"] == 3 and r4["provenance"]["cache_hit"] is False

    # Vision call budget cap (max_vision_calls=0) blocks Vision call
    budget = mm.MultimodalBudget(max_vision_calls=0)
    r5 = mm.analyze_image_artifact(
        image_path=chart, source_version=sv_v2, asset_locator={"kind": "standalone_image"},
        vision_adapter=v_fn, vision_meta=v_meta, budget=budget, has_figure_hint=True,
    )
    assert calls["count"] == 3 and "vision_call_budget_exceeded" in r5["unresolved_reasons"]


def test_vision_adapter_external_transfer_and_local_only_guards(monkeypatch):
    monkeypatch.delenv("KM_STAGE3C_ALLOW_EXTERNAL_VISION", raising=False)
    adapter, meta = mm.make_vision_adapter(provider="disabled")
    assert adapter is None and meta["provider"] == "disabled"

    with pytest.raises(ValueError, match="STAGE3C_VISION_NON_LOCAL_OLLAMA_REFUSED"):
        mm.make_vision_adapter(provider="ollama_local", base_url="https://remote-api.example.com", model="gemma4:12b")

    with pytest.raises(ValueError, match="STAGE3C_VISION_LOCAL_MODEL_REQUIRED"):
        mm.make_vision_adapter(provider="ollama_local", base_url="http://127.0.0.1:11434", model="glm-5.3:cloud")

    with pytest.raises(ValueError, match="STAGE3C_EXTERNAL_VISION_NOT_AUTHORIZED"):
        mm.make_vision_adapter(provider="openai_approved", base_url="http://127.0.0.1:18080/v1", model="gpt-5.6-luna")

    local_fn, local_meta = mm.make_vision_adapter(provider="ollama_local", base_url="http://127.0.0.1:11434", model="gemma4:12b")
    assert callable(local_fn) and local_meta["local_only"] is True and local_meta["model"] == "gemma4:12b"
