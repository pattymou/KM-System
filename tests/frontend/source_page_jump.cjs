// Real Chromium Playwright verification for Original Document Auto-Page-Jump UX (multi-page, full-text, missing-page, ACL revocation).
const { chromium } = require('playwright');
const assert = require('assert');
const fs = require('fs');
const http = require('http');
const path = require('path');

const root = path.resolve(__dirname, '../../frontend');
const kbSrc = fs.readFileSync(path.join(root, 'zones/src/knowledge-browser.js'), 'utf8');

(async () => {
  const requests = [];
  let revokeAccess = false;
  const server = http.createServer((req, res) => {
    const u = new URL(req.url, 'http://127.0.0.1');
    requests.push(u.pathname + u.search);
    if (u.pathname === '/') {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(`<!doctype html><html><head><meta charset="utf-8"><title>Page Jump Test</title></head><body><main id="app"></main><script src="/kb.js"></script></body></html>`);
      return;
    }
    if (u.pathname === '/kb.js') {
      res.writeHead(200, { 'Content-Type': 'application/javascript; charset=utf-8' });
      res.end(kbSrc);
      return;
    }
    if (revokeAccess && u.pathname.startsWith('/api/')) {
      res.writeHead(403, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ detail: '來源權限已撤銷（403）' }));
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
        ...(pg ? { viewer_page: Number(pg) } : {}),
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
        res.end(JSON.stringify({ page: 8, page_matched: true, chunks: [{ location_label: '第 8 頁', content: 'PAGE_8_TEST_ARCHITECTURE_CONTENT' }] }));
        return;
      }
      if (pg === '9') {
        res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
        res.end(JSON.stringify({ page: 9, page_matched: true, chunks: [{ location_label: '第 9 頁', content: 'PAGE_9_DUT_PHOTO_CONTENT' }] }));
        return;
      }
      if (pg === '99') {
        res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
        res.end(JSON.stringify({ page: 99, page_matched: false, chunks: [] }));
        return;
      }
      res.writeHead(200, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ chunks: [
        { location_label: '第 1 頁', content: 'FULL_DOC_PAGE_1' },
        { location_label: '第 8 頁', content: 'PAGE_8_TEST_ARCHITECTURE_CONTENT' },
        { location_label: '第 9 頁', content: 'PAGE_9_DUT_PHOTO_CONTENT' },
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
    // Render answer with multi-page citations (page 8 [S3] and page 9 [S2])
    await page.evaluate(() => {
      const val = {
        task_id: 't-page-jump',
        status: 'completed',
        answer_main: '架構圖在第 8 頁 [S3]。外觀照片在第 9 頁 [S2]。',
        query_plan: { strategy: 'enterprise_knowledge', tools: ['qdrant'] },
        evidence_summary: { answer_kind: 'analysis', document_facts: 2 },
        grounding: { status: 'source_referenced', summary: { claims: 2, claims_cited: 2 }, flagged: [] },
        citations: [
          { ref: 'S3', source: 'SYNTH-CAM-TEST.pdf', original_file_name: 'SYNTH-CAM-TEST.pdf', location_label: '第 8 頁', revision_id: 'doc-1:v1', source_reference: { document_id: 'doc-1', version: 1, source_type: 'TestReport' }, multimodal_anchors: [{ page: 8 }] },
          { ref: 'S2', source: 'SYNTH-CAM-TEST.pdf', original_file_name: 'SYNTH-CAM-TEST.pdf', location_label: '第 9 頁', revision_id: 'doc-1:v1', source_reference: { document_id: 'doc-1', version: 1, source_type: 'TestReport' }, multimodal_anchors: [{ page: 9 }] },
        ],
      };
      const kb = window.KMKnowledgeBrowser;
      document.getElementById('app').innerHTML = kb.answerBody(val, s => s) + kb.answerPanels(val);
    });

    // 1. Click inline citation [S3] -> click 「開啟原文（第 8 頁）」 -> verify auto-jump to ?page=8
    await page.click('.qa-citation:has-text("[S3]")');
    await page.waitForSelector('dialog#document-dialog[open] button[data-km-source]');
    await page.click('dialog#document-dialog button[data-km-source]');
    await page.waitForSelector('[data-kb-page-status]:has-text("已定位至第 8 頁")');
    const body8 = await page.textContent('#document-dialog-body');
    assert(body8.includes('PAGE_8_TEST_ARCHITECTURE_CONTENT'), 'Page 8 content must be visible');
    assert(!body8.includes('FULL_DOC_PAGE_1'), 'Should show page 8 filtered content');
    const pdfHref8 = await page.getAttribute('[data-kb-pdf-page]', 'href');
    assert.strictEqual(pdfHref8, '/api/zones/csit/documents/doc-1:v1/download?inline=1#page=8');
    assert(requests.includes('/api/knowledge/sources/TestReport/doc-1/1?page=8'), 'Must request ?page=8');

    // 2. Switch to page 9 via quick multi-page button -> verify ?page=9 & PDF link update
    await page.click('.qa-citation:has-text("[S2]")').catch(() => {}); // dialog is modal, use dialog's page button
    await page.click('dialog#document-dialog button[data-kb-jump-page="9"]');
    await page.waitForSelector('[data-kb-page-status]:has-text("已定位至第 9 頁")');
    const body9 = await page.textContent('#document-dialog-body');
    assert(body9.includes('PAGE_9_DUT_PHOTO_CONTENT'), 'Page 9 content must be visible');
    const pdfHref9 = await page.getAttribute('[data-kb-pdf-page]', 'href');
    assert.strictEqual(pdfHref9, '/api/zones/csit/documents/doc-1:v1/download?inline=1#page=9');

    // 3. Switch to Full Text (檢視全文) -> verify all pages + original download preserved
    await page.click('dialog#document-dialog button[data-kb-jump-full]');
    await page.waitForSelector('[data-kb-page-status]:has-text("檢視全文")');
    const bodyFull = await page.textContent('#document-dialog-body');
    assert(bodyFull.includes('FULL_DOC_PAGE_1') && bodyFull.includes('PAGE_8_TEST_ARCHITECTURE_CONTENT') && bodyFull.includes('PAGE_9_DUT_PHOTO_CONTENT'));
    assert(await page.locator('dialog#document-dialog a:has-text("取得原始文件")').count() === 1);

    // 4. Jump to nonexistent page 99 -> verify honest missing-page notice
    await page.fill('dialog#document-dialog form[data-kb-jump-form] input[name="page"]', '99');
    await page.click('dialog#document-dialog form[data-kb-jump-form] button[type="submit"]');
    await page.waitForSelector('[data-kb-page-missing]');
    const body99 = await page.textContent('#document-dialog-body');
    assert(body99.includes('找不到第 99 頁的對應內容'), 'Must honestly report missing page 99');

    // 5. Revoke access mid-session -> clicking page 8 MUST fail closed (403) with ZERO content leak!
    revokeAccess = true;
    await page.click('dialog#document-dialog button[data-kb-jump-page="8"]');
    await page.waitForFunction(() => document.getElementById('document-dialog-body').textContent.includes('403'));
    const bodyRevoked = await page.textContent('#document-dialog-body');
    assert(!bodyRevoked.includes('PAGE_8_TEST_ARCHITECTURE_CONTENT'), 'Revoked user must not see page 8 content');

    assert.strictEqual(errors.length, 0, 'Zero pageerrors expected: ' + errors.join('; '));
    console.log('PASS: Chromium source viewer auto-page-jump (?page=8, multi-page switch ?page=9, full-text, PDF #page=N, missing page 99, and 403 revocation) verified');
  } finally {
    await browser.close();
    server.close();
  }
})();
