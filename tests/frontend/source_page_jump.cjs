// Real Chromium Playwright verification for:
// 1) Inline original visual evidence in AI multimodal answers + click-to-zoom lightbox
// 2) Original Document Auto-Page-Jump (?page=N) with top original page image preview, separated raw text vs AI Vision box, zero asset:// leaks
// 3) Multi-page switching (?page=9), full-text, PDF #page=N, original download, missing-page notice
// 4) Non-visual / general-knowledge answers do NOT inject images
// 5) Mid-session 403 revocation blocks both viewer API and /page-image with zero content/image leak
const { chromium } = require('playwright');
const assert = require('assert');
const fs = require('fs');
const http = require('http');
const path = require('path');

const staticRoot = process.env.KM_TEST_STATIC_ROOT || path.resolve(__dirname, '../../frontend');
// Load deployed hashed knowledge-browser JS from staticRoot if present, else source
let kbSrc;
const csitHtml = path.join(staticRoot, 'zones/csit/index.html');
if (fs.existsSync(csitHtml)) {
  const m = fs.readFileSync(csitHtml, 'utf8').match(/knowledge-browser\.[0-9a-f]{12}\.js/);
  if (m && fs.existsSync(path.join(staticRoot, m[0]))) {
    kbSrc = fs.readFileSync(path.join(staticRoot, m[0]), 'utf8');
  }
}
if (!kbSrc) {
  kbSrc = fs.readFileSync(path.resolve(__dirname, '../../frontend/zones/src/knowledge-browser.js'), 'utf8');
}

// Minimal valid 1x1 PNG bytes for synthetic ACL-protected page-image responses
const PNG_1X1 = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
  'base64'
);

(async () => {
  const requests = [];
  let revokeAccess = false;
  const server = http.createServer((req, res) => {
    const u = new URL(req.url, 'http://127.0.0.1');
    requests.push(u.pathname + u.search);
    if (u.pathname === '/') {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(`<!doctype html><html><head><meta charset="utf-8"><title>Multimodal Visual & Page Jump Test</title></head><body><main id="app"></main><section id="general-app"></section><script src="/kb.js"></script></body></html>`);
      return;
    }
    if (u.pathname === '/kb.js') {
      res.writeHead(200, { 'Content-Type': 'application/javascript; charset=utf-8' });
      res.end(kbSrc);
      return;
    }
    if (revokeAccess && u.pathname.startsWith('/api/')) {
      res.writeHead(403, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store, private' });
      res.end(JSON.stringify({ detail: '來源權限已撤銷（403）' }));
      return;
    }
    if (u.pathname === '/api/zones/csit/documents/doc-1:v1/page-image') {
      const pg = u.searchParams.get('page');
      if (pg === '8' || pg === '9') {
        res.writeHead(200, {
          'Content-Type': 'image/png',
          'Cache-Control': 'no-store, private',
          'X-Content-Type-Options': 'nosniff',
        });
        res.end(PNG_1X1);
        return;
      }
      res.writeHead(404, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ detail: 'page not found' }));
      return;
    }
    if (u.pathname === '/api/knowledge/sources/TestReport/doc-1/1') {
      const pg = u.searchParams.get('page');
      const doc = {
        revision_id: 'doc-1:v1',
        title: 'SYNTH-CAM-TEST.pdf',
        original_file_name: 'SYNTH-CAM-TEST.pdf',
        publisher: '測試報告（CSIT）',
        source_label: 'CSIT 測試報告',
        source_note: '來源權限由 CSIT 即時判定。',
        detail_url: '/api/zones/csit/documents/doc-1:v1',
        chunks_url: pg ? `/api/zones/csit/documents/doc-1:v1/chunks?count=12&page=${pg}` : '/api/zones/csit/documents/doc-1:v1/chunks?count=60',
        full_chunks_url: '/api/zones/csit/documents/doc-1:v1/chunks?count=60',
        download_url: '/api/zones/csit/documents/doc-1:v1/download',
        page_image_template: '/api/zones/csit/documents/doc-1:v1/page-image',
        ...(pg ? { viewer_page: Number(pg), page_image_url: `/api/zones/csit/documents/doc-1:v1/page-image?page=${pg}&width=1200` } : {}),
      };
      res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ document: doc }));
      return;
    }
    if (u.pathname === '/api/zones/csit/documents/doc-1:v1') {
      res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ document: { revision_id: 'doc-1:v1' }, versions: [{ revision_id: 'doc-1:v1', version_label: 'v1', analysis_eligible: true }] }));
      return;
    }
    if (u.pathname === '/api/zones/csit/documents/doc-1:v1/chunks') {
      const pg = u.searchParams.get('page');
      if (pg === '8') {
        res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
        res.end(JSON.stringify({
          page: 8,
          page_matched: true,
          page_preview: {
            page: 8,
            image_url: '/api/zones/csit/documents/doc-1:v1/page-image?page=8&width=1200',
            full_url: '/api/zones/csit/documents/doc-1:v1/page-image?page=8&width=1600',
            label: '第 8 頁原始頁面預覽',
          },
          chunks: [{
            location_label: '第 8 頁',
            raw_text: 'PAGE_8_TEST_ARCHITECTURE_CONTENT\n- 頁面快照引用：asset://pdf/leaked-test/page-008.png',
            ai_visual_descriptions: ['Figure 1 shows Control PC, Base Station, DUT, and Client PC. Figure 2 shows SA mode.'],
            content: 'PAGE_8_TEST_ARCHITECTURE_CONTENT',
          }],
        }));
        return;
      }
      if (pg === '9') {
        res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
        res.end(JSON.stringify({
          page: 9,
          page_matched: true,
          page_preview: {
            page: 9,
            image_url: '/api/zones/csit/documents/doc-1:v1/page-image?page=9&width=1200',
            full_url: '/api/zones/csit/documents/doc-1:v1/page-image?page=9&width=1600',
            label: '第 9 頁原始頁面預覽',
          },
          chunks: [{
            location_label: '第 9 頁',
            raw_text: 'PAGE_9_DUT_PHOTO_CONTENT',
            ai_visual_descriptions: ['Front and Back photos of DUT inside test chamber.'],
            content: 'PAGE_9_DUT_PHOTO_CONTENT',
          }],
        }));
        return;
      }
      if (pg === '99') {
        res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
        res.end(JSON.stringify({ page: 99, page_matched: false, page_preview: null, chunks: [] }));
        return;
      }
      res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ chunks: [
        { location_label: '第 1 頁', raw_text: 'FULL_DOC_PAGE_1', content: 'FULL_DOC_PAGE_1' },
        { location_label: '第 8 頁', raw_text: 'PAGE_8_TEST_ARCHITECTURE_CONTENT', content: 'PAGE_8_TEST_ARCHITECTURE_CONTENT' },
        { location_label: '第 9 頁', raw_text: 'PAGE_9_DUT_PHOTO_CONTENT', content: 'PAGE_9_DUT_PHOTO_CONTENT' },
      ] }));
      return;
    }
    res.writeHead(404); res.end();
  });

  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const port = server.address().port;
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));

  try {
    await page.goto(`http://127.0.0.1:${port}/`);
    // Render multimodal answer WITH visual_evidence + general knowledge answer WITHOUT visual_evidence
    await page.evaluate(() => {
      const val = {
        task_id: 't-page-jump',
        status: 'completed',
        answer_main: '第 8 頁圖 1 與圖 2 展示測試架構 [S3]。第 9 頁展示 DUT 正面與背面外觀 [S2]。',
        query_plan: { strategy: 'enterprise_knowledge', tools: ['qdrant'] },
        evidence_summary: { answer_kind: 'ai_synthesis', document_facts: 2 },
        grounding: { status: 'source_referenced', summary: { claims: 2, claims_cited: 2 }, flagged: [] },
        citations: [
          { ref: 'S3', source: 'SYNTH-CAM-TEST.pdf', original_file_name: 'SYNTH-CAM-TEST.pdf', location_label: '第 8 頁', revision_id: 'doc-1:v1', source_reference: { document_id: 'doc-1', version: 1, source_type: 'TestReport' }, multimodal_anchors: [{ page: 8 }] },
          { ref: 'S2', source: 'SYNTH-CAM-TEST.pdf', original_file_name: 'SYNTH-CAM-TEST.pdf', location_label: '第 9 頁', revision_id: 'doc-1:v1', source_reference: { document_id: 'doc-1', version: 1, source_type: 'TestReport' }, multimodal_anchors: [{ page: 9 }] },
        ],
        visual_evidence: [
          {
            ref: 'S3', source: 'SYNTH-CAM-TEST.pdf', revision_id: 'doc-1:v1', page: 8,
            figure_label: '第 8 頁｜測試架構／方塊圖（Figure 1, Figure 2）',
            caption: 'SYNTH-CAM-TEST.pdf — 第 8 頁原始頁面預覽',
            thumb_url: '/api/zones/csit/documents/doc-1:v1/page-image?page=8&width=960',
            image_url: '/api/zones/csit/documents/doc-1:v1/page-image?page=8&width=1600',
            source_reference: { document_id: 'doc-1', version: 1, source_type: 'TestReport' },
          },
          {
            ref: 'S2', source: 'SYNTH-CAM-TEST.pdf', revision_id: 'doc-1:v1', page: 9,
            figure_label: '第 9 頁｜設備／DUT 外觀圖片',
            caption: 'SYNTH-CAM-TEST.pdf — 第 9 頁原始頁面預覽',
            thumb_url: '/api/zones/csit/documents/doc-1:v1/page-image?page=9&width=960',
            image_url: '/api/zones/csit/documents/doc-1:v1/page-image?page=9&width=1600',
            source_reference: { document_id: 'doc-1', version: 1, source_type: 'TestReport' },
          },
        ],
      };
      const generalVal = {
        task_id: 't-gen',
        status: 'completed',
        answer_main: 'EN-DC 是 4G LTE 與 5G NR 雙連線技術。',
        query_plan: { strategy: 'public_technical', tools: ['general_knowledge'] },
        evidence_summary: { answer_kind: 'general_knowledge' },
        grounding: { status: 'model_general_knowledge', summary: { claims: 1, claims_general_knowledge: 1 }, flagged: [] },
        citations: [],
      };
      const kb = window.KMKnowledgeBrowser;
      document.getElementById('app').innerHTML = kb.answerBody(val, s => s) + kb.answerPanels(val);
      document.getElementById('general-app').innerHTML = kb.answerBody(generalVal, s => s) + kb.answerPanels(generalVal);
    });

    // 1. Verify inline visual evidence gallery rendered in AI answer (2 images loaded) & NOT in general knowledge
    await page.waitForSelector('#app .qa-visual-card img');
    const visLoaded = await page.evaluate(() => {
      const imgs = [...document.querySelectorAll('#app .qa-visual-card img')];
      return imgs.length === 2 && imgs.every(img => img.complete && img.naturalWidth > 0);
    });
    assert(visLoaded, 'Both inline original visual evidence images in AI answer must load cleanly');
    assert.strictEqual(await page.locator('#general-app .qa-visuals').count(), 0, 'General knowledge must NOT render visual gallery');

    // 2. Click 「放大檢視」 on page 8 visual card -> verify lightbox modal opens & loads width=1600 image -> close
    await page.click('#app .qa-visual-card[data-qa-visual-page="8"] button:has-text("放大檢視")');
    await page.waitForSelector('dialog#km-image-lightbox[open] img');
    const lbOk = await page.evaluate(() => {
      const img = document.querySelector('dialog#km-image-lightbox img');
      return Boolean(img && img.complete && img.naturalWidth > 0 && (img.dataset.kbSourceUrl || '').includes('width=1600'));
    });
    assert(lbOk, 'Lightbox must load high-resolution original page image');
    await page.click('dialog#km-image-lightbox button[aria-label="關閉放大圖片"]');
    await page.waitForFunction(() => !document.getElementById('km-image-lightbox').open);

    // 3. Click 「開啟原文（第 8 頁）」 directly from visual card -> verify auto-jump to ?page=8, top preview img, separated raw vs AI Vision, zero asset://
    await page.click('#app .qa-visual-card[data-qa-visual-page="8"] button[data-km-source]');
    await page.waitForSelector('[data-kb-page-status]:has-text("已定位至第 8 頁")');
    await page.waitForSelector('[data-kb-page-preview="8"] img');
    const preview8Ok = await page.evaluate(() => {
      const img = document.querySelector('[data-kb-page-preview="8"] img');
      return Boolean(img && img.complete && img.naturalWidth > 0);
    });
    assert(preview8Ok, 'Original viewer page 8 image preview must load');
    const body8 = await page.textContent('#document-dialog-body');
    assert(body8.includes('PAGE_8_TEST_ARCHITECTURE_CONTENT'), 'Page 8 raw text must be visible');
    assert(body8.includes('AI 視覺描述（非原文實測值'), 'AI visual description must be clearly separated');
    assert(!body8.includes('asset://'), 'Internal asset:// URI MUST NEVER be displayed to users');
    assert(!body8.includes('FULL_DOC_PAGE_1'), 'Should show page 8 filtered content');
    const pdfHref8 = await page.getAttribute('[data-kb-pdf-page]', 'href');
    assert.strictEqual(pdfHref8, '/api/zones/csit/documents/doc-1:v1/download?inline=1#page=8');
    assert(requests.includes('/api/knowledge/sources/TestReport/doc-1/1?page=8'), 'Must request ?page=8');

    // 4. Switch to page 9 via quick multi-page button -> verify ?page=9 preview image & content & PDF link update
    await page.click('dialog#document-dialog button[data-kb-jump-page="9"]');
    await page.waitForSelector('[data-kb-page-status]:has-text("已定位至第 9 頁")');
    await page.waitForSelector('[data-kb-page-preview="9"] img');
    const body9 = await page.textContent('#document-dialog-body');
    assert(body9.includes('PAGE_9_DUT_PHOTO_CONTENT'), 'Page 9 content must be visible');
    const pdfHref9 = await page.getAttribute('[data-kb-pdf-page]', 'href');
    assert.strictEqual(pdfHref9, '/api/zones/csit/documents/doc-1:v1/download?inline=1#page=9');

    // 5. Switch to Full Text (檢視全文) -> verify all pages + original download preserved
    await page.click('dialog#document-dialog button[data-kb-jump-full]');
    await page.waitForSelector('[data-kb-page-status]:has-text("檢視全文")');
    const bodyFull = await page.textContent('#document-dialog-body');
    assert(bodyFull.includes('FULL_DOC_PAGE_1') && bodyFull.includes('PAGE_8_TEST_ARCHITECTURE_CONTENT') && bodyFull.includes('PAGE_9_DUT_PHOTO_CONTENT'));
    assert(await page.locator('dialog#document-dialog a:has-text("取得原始文件")').count() === 1);

    // 6. Jump to nonexistent page 99 -> verify honest missing-page notice (no preview image)
    await page.fill('dialog#document-dialog form[data-kb-jump-form] input[name="page"]', '99');
    await page.click('dialog#document-dialog form[data-kb-jump-form] button[type="submit"]');
    await page.waitForSelector('[data-kb-page-missing]');
    assert.strictEqual(await page.locator('[data-kb-page-preview]').count(), 0, 'Missing page 99 must not show broken preview');

    // 7. Revoke access mid-session -> clicking page 8 AND lightbox image MUST fail closed (403) with ZERO leak!
    revokeAccess = true;
    await page.click('dialog#document-dialog button[data-kb-jump-page="8"]');
    await page.waitForFunction(() => document.getElementById('document-dialog-body').textContent.includes('403'));
    const bodyRevoked = await page.textContent('#document-dialog-body');
    assert(!bodyRevoked.includes('PAGE_8_TEST_ARCHITECTURE_CONTENT'), 'Revoked user must not see page 8 content');
    // Also verify revoked lightbox image shows honest error notice (not broken/leaked image)
    await page.click('dialog#document-dialog button[aria-label="關閉文件詳情"]');
    await page.click('#app .qa-visual-card[data-qa-visual-page="8"] button:has-text("放大檢視")');
    await page.waitForSelector('dialog#km-image-lightbox[open] .kb-img-error');

    assert.strictEqual(errors.length, 0, 'Zero pageerrors expected: ' + errors.join('; '));
    console.log('PASS: Chromium inline visual evidence, lightbox zoom, viewer page preview (?page=8/9), raw-vs-AI separation, zero asset:// leak, missing page 99, and 403 revocation verified');
  } finally {
    await browser.close();
    server.close();
  }
})();
