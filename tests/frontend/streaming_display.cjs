// Browser verification for progressive pure-general streaming, reset clearing, and enterprise non-streaming progress.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const assert = require('assert');

const root = path.resolve(__dirname, '../../frontend');
const controlled = process.env.KM_CONTROLLED_STATIC_ROOT || '/srv/knowledge-base-production-rebaseline-20260829-v3/.frontend-build-runtime-user8';
const out = process.env.KM_BROWSER_EVIDENCE_DIR || '/tmp/km-stream-browser-check';
fs.mkdirSync(out, { recursive: true, mode: 0o700 });

(async () => {
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = [];
  const zones = ['wifi', 'mobile', 'broadband', 'csit', 'cert', 'integrations', 'equipment', 'lab', 'admin'];
  page.on('pageerror', e => errors.push(e.message));

  let mode = 'general_stream';
  let eventStep = 0;
  let resultStep = 0;
  let eventsCalls = [];
  let currentTask = null;

  await context.route('**/*', async route => {
    const req = route.request();
    const u = new URL(req.url());
    if (u.hostname === 'fonts.googleapis.com' || u.hostname === 'fonts.gstatic.com') return route.fulfill({ body: '' });
    assert.equal(u.hostname, 'km-qa.example.test');
    if (u.pathname.startsWith('/api/')) {
      if (u.pathname === '/api/auth/me') {
        return route.fulfill({
          json: {
            user_id: 'synthetic-stream-ui',
            instance_id: 'da40',
            conversation_scope: 'synthetic-stream-scope',
            role: 'user',
            permissions: { zones, user_class: 'csit_internal', all_documents: true, equipment_mode: 'full' },
          },
        });
      }
      if (u.pathname === '/api/llm/profiles') return route.fulfill({ json: { profiles: [{ id: 'auto', label: '自動', available: true }], default: 'auto' } });
      if (u.pathname.endsWith('/files/config') || u.pathname === '/api/export/config') return route.fulfill({ json: { enabled: false } });
      if (u.pathname.endsWith('/config')) return route.fulfill({ json: {} });
      if (u.pathname.endsWith('/feed')) return route.fulfill({ json: { digest: null, updates: { events: [], recent: [] } } });
      if (req.method() === 'DELETE' && u.pathname.includes('/conversations/')) return route.fulfill({ json: { closed: true } });

      if (req.method() === 'POST' && u.pathname.endsWith('/agent')) {
        const body = req.postDataJSON();
        currentTask = { id: crypto.randomUUID(), question: body.question, conversation_id: body.conversation_id };
        eventStep = 0;
        resultStep = 0;
        eventsCalls = [];
        return route.fulfill({ status: 202, json: { task_id: currentTask.id, status: 'submitted', stream: true } });
      }

      if (u.pathname.endsWith('/events')) {
        eventsCalls.push(u.searchParams.get('after'));
        if (mode === 'general_stream') {
          eventStep += 1;
          if (eventStep === 1) {
            return route.fulfill({ json: { events: [{ type: 'delta', text: 'RSRP 是參考訊號接收功率，' }], next: 1, done: false } });
          }
          if (eventStep === 2) {
            return route.fulfill({ json: { events: [{ type: 'delta', text: 'RSRQ 反映訊號品質，SINR 反映訊雜比。' }], next: 2, done: false } });
          }
          return route.fulfill({ json: { events: [{ type: 'done', status: 'completed' }], next: 3, done: true } });
        }
        if (mode === 'general_reset') {
          eventStep += 1;
          if (eventStep === 1) {
            return route.fulfill({ json: { events: [{ type: 'delta', text: '不應保留的半成品內容' }], next: 1, done: false } });
          }
          return route.fulfill({ json: { events: [{ type: 'reset' }, { type: 'done', status: 'failed', reason: 'stream_interrupted' }], next: 3, done: true } });
        }
        throw Error('Enterprise mode must never call /events');
      }

      if (/\/agent\/[0-9a-f-]{36}$/.test(u.pathname)) {
        resultStep += 1;
        if (mode === 'general_stream') {
          if (eventStep < 3) {
            return route.fulfill({ json: { task_id: currentTask.id, status: 'pending', phase: '生成一般技術回答', stream_mode: 'pure_general_knowledge' } });
          }
          return route.fulfill({
            json: {
              task_id: currentTask.id,
              status: 'completed',
              question: currentTask.question,
              conversation_id: currentTask.conversation_id,
              answer_main: 'RSRP 是參考訊號接收功率，RSRQ 反映訊號品質，SINR 反映訊雜比。\n\n精確規範條文、版本、認證要求及數值限制仍需權威來源核對。',
              citations: [],
              evidence_summary: { answer_kind: 'general_knowledge', general_knowledge: true },
              extension: { related: '', followups: ['請說明頻寬與 MIMO 層數如何影響 5G 吞吐量', '請比較 LTE 與 5G NR 的 SINR 判讀差異'] },
              grounding: { status: 'model_general_knowledge', summary: { claims: 2, claims_cited: 0, claims_general_knowledge: 2 }, flagged: [{ kind: 'model_general_knowledge', text: '模型一般知識，未經KM文件驗證' }] },
            },
          });
        }
        if (mode === 'general_reset') {
          if (eventStep < 2) {
            return route.fulfill({ json: { task_id: currentTask.id, status: 'pending', phase: '生成一般技術回答', stream_mode: 'pure_general_knowledge' } });
          }
          return route.fulfill({ json: { task_id: currentTask.id, status: 'failed', error: '串流回應中途連線中斷，已清除未完整內容，請重新查詢。' } });
        }
        if (mode === 'enterprise') {
          if (resultStep === 1) return route.fulfill({ json: { task_id: currentTask.id, status: 'pending', phase: '搜尋專區文件' } });
          if (resultStep === 2) return route.fulfill({ json: { task_id: currentTask.id, status: 'pending', phase: 'AI 分析' } });
          if (resultStep === 3) return route.fulfill({ json: { task_id: currentTask.id, status: 'pending', phase: '修訂引用與驗證' } });
          return route.fulfill({
            json: {
              task_id: currentTask.id,
              status: 'completed',
              question: currentTask.question,
              conversation_id: currentTask.conversation_id,
              answer_main: '企業文件完整驗證後交付內容。[S1]',
              citations: [{ ref: 'S1', source: '合成技術指南', revision_id: 'rev-1', location_label: '第 1 頁' }],
              grounding: { status: 'source_referenced', summary: { claims: 1, claims_cited: 1 }, flagged: [] },
            },
          });
        }
      }
      throw Error('Unexpected API ' + req.method() + ' ' + u.pathname);
    }

    let f = path.resolve(root, '.' + (u.pathname.endsWith('/') ? u.pathname + 'index.html' : u.pathname));
    if (!fs.existsSync(f)) f = path.resolve(controlled, '.' + u.pathname);
    assert(fs.existsSync(f), 'Missing static file ' + u.pathname);
    const raw = fs.readFileSync(f);
    return route.fulfill({
      body: raw,
      contentType: { '.html': 'text/html', '.js': 'application/javascript', '.css': 'text/css', '.svg': 'image/svg+xml' }[path.extname(f)] || 'application/octet-stream',
    });
  });

  await page.goto('https://km-qa.example.test/zones/mobile/#/ai');
  await page.locator('#agent-question').waitFor();

  // 1. Pure general knowledge progressive streaming in real DOM
  mode = 'general_stream';
  await page.locator('#agent-question').fill('請以一般技術知識說明 RSRP、RSRQ、SINR 的差異，不需要查詢企業內部文件。');
  await page.locator('#agent-submit').click();
  await page.waitForFunction(() => {
    const el = document.querySelector('#agent-wait .live-text');
    return el && el.textContent.includes('RSRP 是參考訊號接收功率');
  });
  const liveMidText = await page.locator('#agent-wait .live-text').textContent();
  assert(liveMidText.includes('RSRP 是參考訊號接收功率'), 'Expected live progressive chunk in #agent-wait .live-text');
  assert(!liveMidText.includes('模型一般知識，未經KM文件驗證'), 'Body must not show legacy prefix during streaming');
  assert(await page.locator('#agent-wait .live-source').isVisible(), 'Expected subtle footer during streaming');
  assert.equal((await page.locator('#agent-wait .live-source').textContent()).trim(), '知識來源：AI 一般知識');
  await page.waitForFunction(() => !document.querySelector('#agent-wait'));
  const finalBodyText = await page.locator('.message.assistant.markdown').last().innerText();
  assert(finalBodyText.includes('SINR 反映訊雜比'), 'Expected final rendered answer');
  assert(!finalBodyText.includes('模型一般知識，未經KM文件驗證'), 'Final answer body must not show legacy prefix');
  const sourceNote = await page.locator('.qa-source-note').last().textContent();
  assert.equal(sourceNote.trim(), '知識來源：AI 一般知識');
  const followupBtns = await page.locator('.qa-extension .followup').allTextContents();
  assert.equal(followupBtns.length, 2, 'Expected general knowledge follow-up buttons');
  assert(eventsCalls.length >= 2, 'Expected incremental /events polling');

  // 2. Mid-stream reset clears partial text and renders error cleanly
  mode = 'general_reset';
  await page.locator('#agent-question').fill('測試串流中斷清除');
  await page.locator('#agent-submit').click();
  await page.waitForFunction(() => {
    const el = document.querySelector('#agent-wait .live-text');
    return el && el.textContent.includes('不應保留的半成品內容');
  });
  await page.getByText('串流回應中途連線中斷，已清除未完整內容').waitFor();
  const afterResetText = await page.locator('#conversation').innerText();
  assert(!afterResetText.includes('不應保留的半成品內容'), 'Partial text must be wiped after reset');

  // 3. Enterprise QA NEVER polls /events, NEVER renders early .live-text, shows truthful stages
  mode = 'enterprise';
  await page.locator('#agent-question').fill('查詢企業內部文件比較模擬數據');
  await page.locator('#agent-submit').click();
  await page.locator('#agent-wait').waitFor();
  const observedStatuses = new Set();
  for (let i = 0; i < 40; i++) {
    const waitExists = await page.locator('#agent-wait').count();
    if (!waitExists) break;
    const st = (await page.locator('#agent-wait .live-status').textContent()) || '';
    const liveBody = (await page.locator('#agent-wait .live-text').textContent()) || '';
    assert.equal(liveBody, '', 'Enterprise QA must never show early unverified text');
    assert(!st.includes('%') && !st.includes('預計'), 'No fake percentages or ETAs allowed');
    observedStatuses.add(st.replace(/\s*·.*$/, ''));
    await page.waitForTimeout(150);
  }
  await page.getByText('企業文件完整驗證後交付內容').waitFor();
  assert.equal(eventsCalls.length, 0, 'Enterprise QA must not open /events delta stream');
  assert(observedStatuses.has('正在修訂與驗證引用') || observedStatuses.has('正在 AI 分析'), 'Expected real enterprise waiting phases');

  assert.deepStrictEqual(errors, []);
  await browser.close();
  console.log('PASS: real browser streaming, reset wipe, and enterprise non-streaming progress verified');
})().catch(async e => {
  console.error(e.stack || e);
  process.exit(1);
});
