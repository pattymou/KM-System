/* 既有 Chromium／私有名稱映射；保留 TLS、登入與實例驗證，不輸出憑證或 Cookie。 */
const fs = require('fs'), path = require('path');
(async () => {
  const c = JSON.parse(fs.readFileSync(process.env.KM_DEV_READY_CONFIG));
  const cred = JSON.parse(fs.readFileSync(c.credentials_file));
  const expected = JSON.parse(process.env.KM_DEV_EXPECTED_COMMIT);
  const dir = process.env.KM_DEV_SMOKE_OUTPUT;
  fs.mkdirSync(path.join(dir, 'screenshots'), {recursive: true, mode: 0o700});
  fs.writeFileSync(path.join(dir, 'plan.md'), '# DEV Ready 登入驗收\n\n- 固定私有 HTTPS／匿名 401\n- 真實表單登入／固定網址 callback／DEV 身分／API Commit\n- Secure Cookie／登出後 401\n');
  const {chromium} = require(c.playwright_module);
  const host = new URL(c.public_url).hostname;
  const browser = await chromium.launch({headless: true, args: ['--disable-gpu', `--host-resolver-rules=MAP ${host} ${(c.bind_ip || c.tailscale_ip)}, MAP ${new URL(c.oidc_registration?.issuer || 'https://identity.invalid').hostname} ${c.approved_csit_egress?.[0]?.ip || '127.0.0.1'}`]});
  const ctx = await browser.newContext({ignoreHTTPSErrors: false, viewport: {width: 1280, height: 1800}});
  const page = await ctx.newPage(), errors = [], failed = [], consoleErrors = [], httpErrors = [], log = [];
  let phase = 'initial-load';
  const step = s => { log.push(s); fs.writeFileSync(path.join(dir, 'final_script_log.txt'), log.join('\n')); };
  page.on('pageerror', () => errors.push('PAGE_ERROR'));
  page.on('console', message => {
    if (message.type() !== 'error') return;
    let source = null;
    try { source = new URL(message.location().url).pathname; } catch (_) {}
    const status = message.text().match(/status\s+of\s+(\d{3})/i);
    consoleErrors.push({kind:'CONSOLE_ERROR',status:status ? Number(status[1]) : null,path:source,phase});
  });
  page.on('response', response => {
    if (response.status() >= 400) httpErrors.push({status:response.status(),path:new URL(response.url()).pathname,phase});
  });
  page.on('requestfailed', r => failed.push({path: new URL(r.url()).pathname, reason: r.failure()?.errorText, phase}));
  try {
    const r = await page.goto(c.public_url + '/control-login.html');
    const tls = await r.securityDetails(), addr = await r.serverAddr();
    if (!tls || addr?.ipAddress !== (c.bind_ip || c.tailscale_ip)) throw Error('STRICT_TLS_PRIVATE_TARGET');
    await page.getByRole('heading', {name: 'KM 帳號服務'}).waitFor();
    if (c.oidc_entry_routes) {
    const boundary = await page.evaluate(async () => Promise.all(['/signed-out','/oidc/binding.html','/_control/api/auth/oidc/binding'].map(async path => (await fetch(path)).status)));
    if (boundary.join(',') !== '200,200,401') throw Error('OIDC_PUBLIC_PAGE_OR_AUTH_BOUNDARY');
    }
    const anonymousAdmin = await page.evaluate(async () => (await fetch('/_control/api/auth/admin/oidc-bindings')).status);
    if (c.oidc_enabled && ![401,403].includes(anonymousAdmin)) throw Error('OIDC_ADMIN_ANONYMOUS_ACCESS');
    const anonymous = await page.evaluate(async () => (await fetch('/api/auth/me')).status);
    if (anonymous !== 401) throw Error('ANONYMOUS_ACCESS');
    if (c.integration_inbound_only) {
      const proof = await page.evaluate(async () => {
        const health = await fetch('/integration/health');
        const body = await health.json();
        const routes = ['v1/ingestion-jobs','v1/document-library/jobs','v1/document-deletions','v1/equipment-aggregate-analyses','v2/document-jobs','v2/document-metadata-changes','v2/document-deletions'];
        const denied = [];
        for (const route of routes) {
          for (const headers of [{'content-type':'application/json'}, {'content-type':'application/json','authorization':'Bearer malformed'}]) {
            const response = await fetch('/api/integrations/csit/'+route,{method:'POST',headers,body:'{}'});
            denied.push(response.status);
          }
        }
        const availability = await (await fetch('/oidc/availability')).json();
        return {health:health.status,integrationEnabled:body.integrationEnabled,testReportPilotEnabled:body.testReportPilotEnabled || false,denied,oidc:availability.enabled};
      });
      if (proof.health !== 200 || proof.integrationEnabled !== false || proof.oidc !== Boolean(c.oidc_enabled) || !proof.denied.every(s=>s===401)) throw Error('INBOUND_ONLY_AUTH_GATE');
      if (proof.testReportPilotEnabled !== Boolean(c.testreport_pilot_enabled)) throw Error('TESTREPORT_PILOT_GATE');
      fs.writeFileSync(path.join(dir,'integration-result.json'),JSON.stringify(proof));
      step('整合 API：獨立 metadata DB health 200，七個入口匿名／偽造 Token 皆 401，OIDC 狀態與本次 release 一致。');
    }
    await page.screenshot({path: path.join(dir, 'screenshots/1_login.png')});
    step('step 1 action: 私有 HTTPS 嚴格驗證，登入頁及匿名拒絕通過。');
    await page.locator('input[name=username]').fill(cred.username);
    await page.locator('input[name=password]').fill(cred.password);
    phase = 'login-transition';
    await page.getByRole('button', {name: '登入', exact: true}).click();
    await page.waitForURL(c.public_url + (c.ui_shell_required ? '/hub/' : '/chat-v2.html'), {timeout: 30000});
    await page.waitForLoadState('networkidle', {timeout: 10000}).catch(() => {});
    if (c.ui_shell_required) {
      await page.getByRole('heading', {name:'CSIT 知識管理系統', exact:true}).waitFor();
      const shell = await page.evaluate(async () => {const response=await fetch('/hub/');return {status:response.status,type:response.headers.get('content-type')};});
      if (shell.status !== 200 || !shell.type?.includes('text/html')) throw Error('FRONTEND_SHELL_UNAVAILABLE');
      step('step 2 action: 真實登入導向 /hub/，HTML 200 與知識中樞標題可見。');
    }
    phase = 'dashboard';
    const identity = await page.evaluate(async () => {const r = await fetch('/api/auth/me'); return {status: r.status, data: await r.json()};});
    const version = await page.evaluate(async () => {const r = await fetch('/api/v1/version'); return {status: r.status, data: await r.json()};});
    if (identity.status !== 200 || identity.data.instance_id !== 'dev') throw Error('DEV_IDENTITY');
    if (c.oidc_enabled) {
      const adminStatus = await page.evaluate(async () => (await fetch('/_control/api/auth/admin/oidc-bindings')).status);
      if (adminStatus !== 200) throw Error('EXISTING_DEV_ADMIN_BINDING_ACCESS');
    }

    if (version.status !== 200 || version.data.data.commit !== expected) throw Error('API_RUNTIME_COMMIT_MISMATCH');
    const cookies = await ctx.cookies();
    for (const name of ['km_control_session', 'km_entry_session']) {
      const cookie = cookies.find(c => c.name === name);
      if (!cookie?.secure || !cookie.httpOnly) throw Error('COOKIE_SECURITY');
    }
    await page.screenshot({path: path.join(dir, 'screenshots/2_ready.png')});
    fs.writeFileSync(path.join(dir,'console-summary.json'),JSON.stringify({consoleErrorCount:consoleErrors.length,consoleErrors,httpErrors}));
    step('step 2 action: 固定網址登入、DEV 身分、API Commit 與 Secure Cookie 通過。');
    phase = 'logout-transition';
    if (c.oidc_enabled) {
      await page.goto(c.public_url + '/oidc/logout');
      await page.waitForURL(c.public_url + '/signed-out');
      await page.getByRole('heading', {name:'KM 已登出'}).waitFor();
      const denied = await page.evaluate(async () => Promise.all(['/api/auth/me','/_control/api/auth/me'].map(async p => (await fetch(p)).status)));
      if (!denied.every(s=>s===401)) throw Error('OIDC_LOCAL_LOGOUT_SESSION_RETAINED');
      step('OIDC Local Logout：已回到 /signed-out，資料面與 Control 工作階段皆已失效。');
    } else {
      await page.evaluate(async () => {await fetch('/api/auth/logout', {method: 'POST'}); await fetch('/_control/api/auth/logout', {method: 'POST'});});
    }
    const logout = await page.goto(c.public_url + '/chat-v2.html');
    if (logout.status() !== 401) throw Error('LOGOUT_OR_CACHE');
    await page.screenshot({path: path.join(dir, 'screenshots/3_logout.png')});
    if (c.oidc_enabled) {
      phase = 'oidc-transition';
      await page.goto(c.public_url + '/oidc/login');
      await page.waitForURL(url => url.hostname === new URL(c.oidc_registration.issuer).hostname && url.pathname.toLowerCase() === '/account/login');
      if (await page.locator('input[type=password]').count() < 1) throw Error('OIDC_IDP_LOGIN_UI');
      await page.screenshot({path:path.join(dir,'screenshots/4_identity_login.png')});
      step('OIDC 已啟用，真實瀏覽器已轉往 Shared Identity 登入頁；未輸入帳密或自動核准。');
    }

    const canceled = failed.filter(r => r.reason === 'net::ERR_ABORTED' && ['login-transition', 'logout-transition', 'oidc-transition'].includes(r.phase));
    const unexpected = failed.filter(r => !canceled.includes(r));
    if (errors.length || unexpected.length) throw Error('BROWSER_ERRORS');
    step('step 3 action: 登出後拒絕、沒有頁面例外或非預期網路失敗；導頁取消另列。');
    fs.writeFileSync(path.join(dir, 'result.json'), JSON.stringify({passed: true, tls, actual_address: addr, api_commit: expected, page_errors: errors, failed_requests: unexpected, navigation_cancellations: canceled}, null, 2));
  } finally { await browser.close(); }
})().catch(() => { console.error('DEV 瀏覽器驗收失敗，請查受控紀錄。'); process.exit(1); });
