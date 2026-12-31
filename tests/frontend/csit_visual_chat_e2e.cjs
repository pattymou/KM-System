// Real Chromium Playwright E2E test for the actual /zones/csit/#/ai (產品驗證助理) page:
// Loads the REAL zones/csit/index.html, zones-live.*.js, km-conversation.*.js,
// knowledge-browser.*.js, zone.*.js, and CSS from KM_TEST_STATIC_ROOT (default: frontend/).
// Verifies:
// 1) Live submit + poll delivers visual_evidence and eagerly renders Page 8 & 9 original image cards
// 2) Lightbox zoom ("放大檢視") and Original Viewer ("開啟原文（第 8 頁）") from chat visual cards
// 3) Multi-turn conversation restore renders visual cards eagerly (even below fold)
// 4) Image failure (403/500) hides broken img, shows explicit visible error notice + working retry button
// 5) checkForUpdate() detects changes to knowledge-browser.*.js even when zone.*.js is unchanged
const { chromium } = require('playwright');
const assert = require('assert');
const fs = require('fs');
const http = require('http');
const path = require('path');

const staticRoot = process.env.KM_TEST_STATIC_ROOT || path.resolve(__dirname, '../../frontend');
const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
};
const PNG_1X1 = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
  'base64'
);

const TASK_1 = {
  task_id: 'task-turn-1-text',
  status: 'completed',
  question: '請說明前次無圖分析重點。',
  answer_main: '前次回答為一般文字內容。'.repeat(25),
  query_plan: { strategy: 'enterprise_knowledge', tools: ['qdrant'] },
  evidence_summary: { answer_kind: 'ai_synthesis', document_facts: 1 },
  grounding: { status: 'source_referenced', summary: { claims: 1, claims_cited: 1 }, flagged: [] },
  citations: [],
};

const TASK_2 = {
  task_id: 'task-turn-2-visual',
  status: 'completed',
  question: '請說明測試報告第 8 頁測試架構圖與第 9 頁 DUT 外觀圖片，並指出原圖頁碼定位。',
  answer_main: '第 8 頁圖 1 與圖 2 展示測試架構 [S3]。\n\n第 9 頁展示 DUT 正背面外觀 [S2]。',
  query_plan: { strategy: 'enterprise_knowledge', tools: ['qdrant'] },
  evidence_summary: { answer_kind: 'ai_synthesis', document_facts: 2 },
  grounding: { status: 'source_referenced', summary: { claims: 2, claims_cited: 2 }, flagged: [] },
  extension: { followups: ['LTE 與 NR SA 架構差異為何？'] },
  citations: [
    {
      ref: 'S3', source: 'SYNTH-CAM-TEST.pdf', original_file_name: 'SYNTH-CAM-TEST.pdf',
      location_label: '第 8 頁', revision_id: 'doc-1:v1',
      source_reference: { document_id: 'doc-1', version: 1, source_type: 'TestReport' },
      multimodal_anchors: [{ page: 8 }],
    },
    {
      ref: 'S2', source: 'SYNTH-CAM-TEST.pdf', original_file_name: 'SYNTH-CAM-TEST.pdf',
      location_label: '第 9 頁', revision_id: 'doc-1:v1',
      source_reference: { document_id: 'doc-1', version: 1, source_type: 'TestReport' },
      multimodal_anchors: [{ page: 9 }],
    },
  ],
  visual_evidence: [
    {
      ref: 'S3', source: 'SYNTH-CAM-TEST.pdf', revision_id: 'doc-1:v1', page: 8,
      figure_label: '第 8 頁｜測試架構／方塊圖（Figure 1, Figure 2）',
      caption: 'SYNTH-CAM-TEST.pdf — 第 8 頁原始頁面預覽',
      thumb_url: '/api/zones/csit/documents/doc-1%3Av1/page-image?page=8&width=960',
      image_url: '/api/zones/csit/documents/doc-1%3Av1/page-image?page=8&width=1600',
      source_reference: { document_id: 'doc-1', version: 1, source_type: 'TestReport' },
    },
    {
      ref: 'S2', source: 'SYNTH-CAM-TEST.pdf', revision_id: 'doc-1:v1', page: 9,
      figure_label: '第 9 頁｜設備／DUT 外觀圖片',
      caption: 'SYNTH-CAM-TEST.pdf — 第 9 頁原始頁面預覽',
      thumb_url: '/api/zones/csit/documents/doc-1%3Av1/page-image?page=9&width=960',
      image_url: '/api/zones/csit/documents/doc-1%3Av1/page-image?page=9&width=1600',
      source_reference: { document_id: 'doc-1', version: 1, source_type: 'TestReport' },
    },
  ],
};

(async () => {
  let failPageImage = false;
  let serveUpdatedKbHtml = false;
  const pageImageReqs = [];

  const server = http.createServer((req, res) => {
    const u = new URL(req.url, 'http://127.0.0.1');
    if (u.pathname === '/api/auth/me') {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify({
        user_id: 'u-csit-e2e',
        instance_id: 'da40',
        conversation_scope: 'u-csit-e2e:da40',
        permissions: {
          zones: ['csit', 'wifi', 'mobile', 'broadband', 'cert', 'equipment', 'lab', 'admin', 'integrations'],
          user_class: 'csit_internal',
          all_documents: true,
          equipment_mode: 'full',
        },
      }));
    }
    if (u.pathname === '/api/zones/csit/files/config') { res.writeHead(200, { 'Content-Type': 'application/json' }); return res.end('{"enabled":false}'); }
    if (u.pathname === '/api/zones/csit/files') { res.writeHead(200, { 'Content-Type': 'application/json' }); return res.end('{"files":[]}'); }
    if (u.pathname === '/api/zones/csit/feed') { res.writeHead(200, { 'Content-Type': 'application/json' }); return res.end('{"digest":null,"updates":{}}'); }
    if (u.pathname === '/api/llm/profiles') { res.writeHead(200, { 'Content-Type': 'application/json' }); return res.end('{"profiles":[]}'); }
    if (u.pathname === '/api/export/config') { res.writeHead(403, { 'Content-Type': 'application/json' }); return res.end('{}'); }
    if (u.pathname === '/api/zones/csit/agent' && req.method === 'POST') {
      res.writeHead(202, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify({ task_id: TASK_2.task_id, status: 'pending' }));
    }
    if (u.pathname === `/api/zones/csit/agent/${TASK_1.task_id}`) {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify(TASK_1));
    }
    if (u.pathname === `/api/zones/csit/agent/${TASK_2.task_id}`) {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify(TASK_2));
    }
    if (u.pathname === '/api/zones/csit/documents/doc-1%3Av1/page-image' || u.pathname === '/api/zones/csit/documents/doc-1:v1/page-image') {
      pageImageReqs.push(u.pathname + u.search);
      if (failPageImage) {
        res.writeHead(403, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store, private' });
        return res.end(JSON.stringify({ detail: 'KM_SOURCE_ACCESS_DENIED' }));
      }
      res.writeHead(200, { 'Content-Type': 'image/png', 'Cache-Control': 'no-store, private', 'X-Content-Type-Options': 'nosniff' });
      return res.end(PNG_1X1);
    }
    if (u.pathname === '/api/knowledge/sources/TestReport/doc-1/1') {
      const pg = Number(u.searchParams.get('page') || 0) || null;
      res.writeHead(200, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify({
        document: {
          revision_id: 'doc-1:v1',
          title: 'SYNTH-CAM-TEST.pdf',
          original_file_name: 'SYNTH-CAM-TEST.pdf',
          publisher: 'CSIT 測試報告',
          source_label: 'CSIT 測試報告',
          source_note: '即時來源 ACL 核對。',
          detail_url: '/api/zones/csit/documents/doc-1%3Av1',
          chunks_url: `/api/zones/csit/documents/doc-1%3Av1/chunks?count=12${pg ? `&page=${pg}` : ''}`,
          full_chunks_url: '/api/zones/csit/documents/doc-1%3Av1/chunks?count=60',
          download_url: '/api/zones/csit/documents/doc-1%3Av1/download',
          ...(pg ? { viewer_page: pg, page_image_url: `/api/zones/csit/documents/doc-1%3Av1/page-image?page=${pg}&width=1200` } : {}),
        },
      }));
    }
    if (u.pathname === '/api/zones/csit/documents/doc-1%3Av1' || u.pathname === '/api/zones/csit/documents/doc-1:v1') {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify({ document: { revision_id: 'doc-1:v1' }, versions: [{ revision_id: 'doc-1:v1', version_label: 'v1', analysis_eligible: true }] }));
    }
    if (u.pathname === '/api/zones/csit/documents/doc-1%3Av1/chunks' || u.pathname === '/api/zones/csit/documents/doc-1:v1/chunks') {
      const pg = Number(u.searchParams.get('page') || 8);
      res.writeHead(200, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify({
        page: pg,
        page_matched: true,
        page_preview: {
          page: pg,
          image_url: `/api/zones/csit/documents/doc-1%3Av1/page-image?page=${pg}&width=1200`,
          full_url: `/api/zones/csit/documents/doc-1%3Av1/page-image?page=${pg}&width=1600`,
          label: `第 ${pg} 頁原始頁面預覽`,
        },
        chunks: [{ location_label: `第 ${pg} 頁`, raw_text: `PAGE_${pg}_RAW`, ai_visual_descriptions: [`PAGE_${pg}_AI_DESC`] }],
      }));
    }
    if (u.pathname === '/zones/csit/' || u.pathname === '/zones/csit/index.html') {
      let html = fs.readFileSync(path.join(staticRoot, 'zones/csit/index.html'), 'utf8');
      if (serveUpdatedKbHtml) {
        html = html.replace(/knowledge-browser\.[0-9a-f]{12}\.js/, 'knowledge-browser.deadbeef1234.js');
      }
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'private, no-store' });
      return res.end(html);
    }
    const rel = u.pathname.replace(/^\/+/, '');
    const fp = path.join(staticRoot, rel);
    if (fs.existsSync(fp) && fs.statSync(fp).isFile()) {
      res.writeHead(200, { 'Content-Type': MIME[path.extname(fp)] || 'application/octet-stream' });
      return fs.createReadStream(fp).pipe(res);
    }
    // Repo-only fallback when optional runtime-built theme/zones-live assets are absent from frontend/
    if (/^zones\/zones-live\.[0-9a-f]{12}\.js$/.test(rel)) {
      res.writeHead(200, { 'Content-Type': 'application/javascript; charset=utf-8' });
      return res.end(`(() => {
        window.KM_ZONE_CONFIG = { id: 'csit', label: '產品驗證專區', assistant: '產品驗證助理', short: '產品驗證', example: '測試問題', feedKicker: 'CSIT', feedTitle: '產品驗證動態', timelineLabel: '測試進度' };
        const realFetch = window.fetch.bind(window);
        window.fetch = (input, init) => {
          const raw = typeof input === 'string' ? input : input.url;
          const url = new URL(raw, location.origin);
          if (!url.pathname.startsWith('/api/wifi8/')) return realFetch(input, init);
          const target = '/api/zones/csit/' + url.pathname.slice('/api/wifi8/'.length) + url.search;
          return realFetch(typeof input === 'string' ? target : new Request(target, input), init);
        };
      })();`);
    }
    if (/\.(?:js|css)$/.test(rel)) {
      res.writeHead(200, { 'Content-Type': MIME[path.extname(rel)] || 'text/plain' });
      return res.end('');
    }
    res.writeHead(404);
    res.end('not found');
  });

  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const origin = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
  const errors = [];

  try {
    // 1. Live submit & poll on real /zones/csit/#/ai
    const ctx = await browser.newContext({ viewport: { width: 1366, height: 820 } });
    await ctx.route(/fonts\.google|fonts\.gstatic/, route => route.abort());
    const page = await ctx.newPage();
    page.on('pageerror', e => errors.push(String(e)));

    await page.goto(`${origin}/zones/csit/#/ai`, { waitUntil: 'networkidle' });
    await page.fill('#agent-question', TASK_2.question);
    await page.click('#agent-submit');

    await page.waitForSelector('#conversation .qa-visual-card[data-qa-visual-page="8"] img', { timeout: 10000 });
    await page.waitForSelector('#conversation .qa-visual-card[data-qa-visual-page="9"] img', { timeout: 10000 });
    await page.waitForFunction(() => {
      const imgs = [...document.querySelectorAll('#conversation .qa-visual-card img')];
      return imgs.length === 2 && imgs.every(i => i.complete && i.naturalWidth > 0 && i.getAttribute('loading') === 'eager');
    }, { timeout: 10000 });

    const statusesHidden = await page.evaluate(() =>
      [...document.querySelectorAll('#conversation .qa-visual-card [data-kb-img-status]')].every(el => el.hidden)
    );
    assert(statusesHidden, 'Loading status must hide once original images finish loading');

    // Click lightbox zoom on page 8 card
    await page.click('#conversation .qa-visual-card[data-qa-visual-page="8"] button:has-text("放大檢視")');
    await page.waitForSelector('dialog#km-image-lightbox[open] img', { timeout: 8000 });
    await page.click('dialog#km-image-lightbox button[aria-label="關閉放大圖片"]');
    await page.waitForFunction(() => !document.getElementById('km-image-lightbox').open);

    // Click open original (page 8) on page 8 card
    await page.click('#conversation .qa-visual-card[data-qa-visual-page="8"] button[data-km-source]');
    await page.waitForSelector('[data-kb-page-preview="8"] img', { timeout: 8000 });
    await page.waitForFunction(() => {
      const img = document.querySelector('[data-kb-page-preview="8"] img');
      return Boolean(img && img.complete && img.naturalWidth > 0);
    }, { timeout: 8000 });
    await page.click('#close-dialog');

    // 2. Verify checkForUpdate() detects knowledge-browser.*.js update even if zone.*.js is unchanged
    serveUpdatedKbHtml = true;
    await page.evaluate(() => {
      Object.defineProperty(document, 'visibilityState', { value: 'visible', configurable: true });
      document.dispatchEvent(new Event('visibilitychange'));
    });
    await page.waitForSelector('#update-banner', { timeout: 8000 });
    const bannerText = await page.textContent('#update-banner');
    assert(bannerText.includes('已更新'), 'Update banner must appear when knowledge-browser hash changes');
    serveUpdatedKbHtml = false;
    await ctx.close();

    // 3. Multi-turn restore + image load failure explicit error UI + working retry button
    failPageImage = true;
    const ctx2 = await browser.newContext({ viewport: { width: 1280, height: 720 } });
    await ctx2.route(/fonts\.google|fonts\.gstatic/, route => route.abort());
    const page2 = await ctx2.newPage();
    page2.on('pageerror', e => errors.push(String(e)));
    await page2.addInitScript(({ origin, t1, t2 }) => {
      const owner = `${origin}:u-csit-e2e:da40`;
      sessionStorage.setItem('km.chat.owner', JSON.stringify(owner));
      sessionStorage.setItem('km.chat.v2:' + owner + ':csit', JSON.stringify({
        id: 'conv-e2e-restore', updated: Date.now(), files: [], draft: '',
        turns: [
          { request_id: 'req-1', question: t1.question, task_id: t1.task_id, status: 'completed' },
          { request_id: 'req-2', question: t2.question, task_id: t2.task_id, status: 'completed' },
        ],
      }));
    }, { origin, t1: TASK_1, t2: TASK_2 });

    await page2.goto(`${origin}/zones/csit/#/ai`, { waitUntil: 'networkidle' });
    await page2.waitForSelector('#conversation .qa-visual-card', { timeout: 10000 });
    await page2.waitForFunction(() => {
      const cards = [...document.querySelectorAll('#conversation .qa-visual-card')];
      return cards.length === 2 && cards.every(c => {
        const img = c.querySelector('img');
        const err = c.querySelector('.kb-img-error');
        return img.hidden && getComputedStyle(img).display === 'none' && !err.hidden && getComputedStyle(err).display !== 'none';
      });
    }, { timeout: 10000 });

    // Now restore image access and click retry button -> image must appear!
    failPageImage = false;
    await page2.click('#conversation .qa-visual-card[data-qa-visual-page="8"] [data-kb-img-retry]');
    await page2.waitForFunction(() => {
      const card = document.querySelector('#conversation .qa-visual-card[data-qa-visual-page="8"]');
      const img = card.querySelector('img');
      const err = card.querySelector('.kb-img-error');
      return !img.hidden && img.complete && img.naturalWidth > 0 && err.hidden;
    }, { timeout: 10000 });
    await ctx2.close();

    assert.strictEqual(errors.length, 0, 'Unexpected pageerror(s): ' + errors.join('; '));
    assert(pageImageReqs.some(r => r.includes('page=8')), 'Must request page=8 image');
    assert(pageImageReqs.some(r => r.includes('page=9')), 'Must request page=9 image');
    console.log('PASS: csit_visual_chat_e2e.cjs (live submit + eager restore + lightbox + viewer + error/retry + asset update banner)', {
      pageImageRequests: pageImageReqs.length,
    });
  } finally {
    await browser.close();
    server.close();
  }
})();
