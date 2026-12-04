/* Existing-zone document browsing, driven by the server's readable metadata. */
(() => {
  'use strict';
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const safeApi = (v) => typeof v === 'string' && v.startsWith('/api/') && !v.includes('\\') && !v.startsWith('//');
  const originLink = (v) => { try { const u = new URL(v); return u.protocol === 'https:' && !u.username && !u.password ? u.href : ''; } catch (_) { return ''; } };
  async function api(url, options = {}) {
    const r = await fetch(url, {credentials:'same-origin',cache:'no-store',...options,headers:{Accept:'application/json',...(options.headers || {})}});
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `目前無法讀取資料 (${r.status})`);
    return data;
  }
  function style() {
    if (document.getElementById('knowledge-browser-style')) return;
    const el = document.createElement('style'); el.id = 'knowledge-browser-style';
    el.textContent = `.kb-browser{font-size:16px;line-height:1.7}.kb-browser label{display:grid;gap:4px;color:var(--ink-soft,#cfe5e9)}.kb-browser input,.kb-browser select{min-height:42px;font:inherit;max-width:100%;width:100%;box-sizing:border-box}.kb-browser .kb-filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;border:0;padding:0;margin:14px 0}.kb-browser .kb-query{display:grid;grid-template-columns:minmax(100px,1fr) auto;gap:12px;align-items:end}.kb-browser .kb-actions{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0}.kb-browser .kb-sources{display:flex;flex-wrap:wrap;gap:10px;margin:12px 0}.kb-browser .kb-sources span{padding:8px 12px;border:1px solid var(--line,#345);border-radius:8px}.kb-browser .kb-note{color:var(--muted,#aabfc7);font-size:14px}.kb-browser .kb-hit{padding:18px 0;border-top:1px solid var(--line,#345)}.kb-browser .kb-hit p{white-space:pre-wrap;overflow-wrap:anywhere}.kb-browser .kb-hit h3{font-size:18px;margin:0 0 6px}.kb-browser table{width:100%}.kb-browser td{overflow-wrap:anywhere}.kb-browser button,.kb-browser a{font-size:16px}.kb-browser .kb-scroll{overflow:auto}.kb-browser [role=status]{min-height:24px}@media(max-width:600px){.kb-browser .kb-query{grid-template-columns:1fr}.kb-browser .kb-filters{grid-template-columns:1fr 1fr}.kb-browser .kb-sources{display:grid}.kb-browser .kb-filters label{min-width:0}}`;
    document.head.appendChild(el);
  }
  async function details(doc) {
    const dialog = document.getElementById('document-dialog');
    const body = document.getElementById('document-dialog-body');
    if (!dialog || !body || !safeApi(doc.detail_url)) return;
    document.getElementById('document-dialog-title').textContent = doc.title;
    body.innerHTML = '<p role="status">正在讀取來源…</p>'; if (!dialog.open) dialog.showModal();
    try {
      const [detail, chunks] = await Promise.all([api(doc.detail_url), safeApi(doc.chunks_url) ? api(doc.chunks_url) : Promise.resolve({})]);
      const fields = Object.entries(doc.classification_values || {}).map(([key, vals]) => `<span class="topic">${esc((vals || []).join('、'))}</span>`).join('');
      const original = originLink(doc.origin_url);
      body.innerHTML = `<p>${esc(doc.source_label)} · ${esc(doc.publisher)} · ${esc(doc.revision_id)}</p><p class="kb-note">${esc(doc.source_note)}</p><div class="topic-list">${fields}</div><div class="kb-actions">${safeApi(doc.download_url) ? `<a class="secondary-button" href="${esc(doc.download_url)}">取得原始文件</a>` : ''}${original ? `<a href="${esc(original)}" target="_blank" rel="noopener noreferrer">開啟原始來源</a>` : ''}</div><h3>版本關係</h3><div class="topic-list">${(detail.versions || []).map(v => `<span class="topic">${esc(v.version_label || v.revision_id)}${v.analysis_eligible ? ' · 目前版本' : ''}</span>`).join('') || '無其他可讀版本'}</div><h3>來源段落</h3>${(chunks.chunks || []).map(c => `<article class="chunk"><small>${esc(c.location_label)}</small><p style="white-space:pre-wrap">${esc(c.content || c.text)}</p></article>`).join('') || '此來源沒有可顯示段落'}`;
    } catch (error) { body.textContent = error.message; }
  }
  function graphText(content) {
    try { const data = JSON.parse(content); return [data.entity,...(data.connections || []).map(c => `${data.entity} → ${c.relation} → ${c.neighbor}`),data.summary].filter(Boolean).join('\n'); }
    catch (_) { return content; }
  }
  async function mount(root, {zone = 'all'} = {}) {
    style(); root.innerHTML = `<section class="panel kb-browser"><h2>文件與知識分類</h2><p class="kb-note">只顯示目前資料區可讀的資料；分類標籤不會增加權限。</p><div class="kb-sources" aria-label="知識來源統計"></div><form class="kb-form"><div class="kb-query"><label>關鍵字<input name="query" maxlength="200" autocomplete="off" placeholder="搜尋標題、技術主題、型號或測試項目"></label><button class="primary-button" type="submit">套用篩選</button></div><div class="kb-filters"><label>知識來源<select name="source_group"><option value="">全部可讀來源</option></select></label><label>段落搜尋方式<select name="mode"><option value="keyword">關鍵字</option><option value="semantic">語意</option><option value="hybrid" selected>混合搜尋</option><option value="graph">圖譜關聯（GraphRAG）</option></select></label></div><div class="kb-dimensions kb-filters"></div><div class="kb-actions"><label><span><input name="include_history" type="checkbox" style="width:auto;min-height:0"> 包含可讀歷史版本</span></label><button class="secondary-button kb-search" type="button">搜尋來源段落</button><button class="secondary-button kb-clear" type="button">清除篩選</button></div></form><p class="kb-status" role="status" aria-live="polite"></p><div class="kb-results"></div></section>`;
    if (!document.getElementById('document-dialog')) {
      const dialog = document.createElement('dialog'); dialog.id = 'document-dialog'; dialog.className = 'document-dialog';
      dialog.innerHTML = '<div class="dialog-head"><h2 id="document-dialog-title">文件詳情</h2><button type="button" aria-label="關閉文件詳情">×</button></div><div id="document-dialog-body"></div>';
      dialog.querySelector('button').addEventListener('click', () => dialog.close()); document.body.appendChild(dialog);
    }
    const box = root.querySelector('.kb-browser'), form = box.querySelector('form'), output = box.querySelector('.kb-results'), status = box.querySelector('.kb-status');
    let seq = 0, documents = [];
    const incoming = new URLSearchParams(location.search); if (['csit_report','csit_document','external'].includes(incoming.get('source_group'))) { form.source_group.add(new Option('指定來源',incoming.get('source_group'))); form.source_group.value = incoming.get('source_group'); }
    try { const handed = sessionStorage.getItem('km.docQuery'); if (handed) { form.query.value = handed.slice(0,200); sessionStorage.removeItem('km.docQuery'); } } catch (_) { /* private mode */ }

    const read = () => Object.fromEntries(new FormData(form));
    const alive = (n) => box.isConnected && n === seq;
    function clearUnavailable() {
      documents = [];
      box.querySelector('.kb-sources').textContent = '來源狀態尚未可確認';
      box.querySelector('.kb-dimensions').innerHTML = '';
      const dialog = document.getElementById('document-dialog');
      if (dialog?.open) dialog.close();
      const body = document.getElementById('document-dialog-body'); if (body) body.textContent = '';
      const title = document.getElementById('document-dialog-title'); if (title) title.textContent = '文件詳情';
    }
    function sourceSummary(data) {
      const sources = data.overview?.sources || [];
      box.querySelector('.kb-sources').innerHTML = sources.map(s => `<span>${esc(s.label)}：${['ok','partial'].includes(s.status) ? `${s.count} 筆可讀資料${s.status === 'partial' ? '（部分來源）' : ''}` : '目前無法讀取或未選取'}</span>`).join('');
      const selected = form.source_group.value;
      form.source_group.innerHTML = '<option value="">全部可讀來源</option>' + sources.map(s => `<option value="${esc(s.id)}">${esc(s.label)}</option>`).join(''); form.source_group.value = selected;
    }
    function classification(data, saved) {
      box.querySelector('.kb-dimensions').innerHTML = (data.facets || []).filter(f => f.key !== 'knowledge_source').map(f => `<label>${esc(f.label)}<select name="${esc(f.key)}"><option value="">全部${esc(f.label)}</option>${f.values.map(([v,n]) => `<option value="${esc(v)}">${esc(v)} (${n})</option>`).join('')}${saved[f.key] && !f.values.some(([v]) => v === saved[f.key]) ? `<option value="${esc(saved[f.key])}">${esc(saved[f.key])}（目前無符合資料）</option>` : ''}</select></label>`).join('');
      (data.facets || []).forEach(f => { if (form.elements[f.key]) form.elements[f.key].value = saved[f.key] || ''; });
    }
    function action(doc, i) {
      const original = originLink(doc.origin_url);
      return safeApi(doc.detail_url) ? `<button class="table-button" type="button" data-detail="${i}">文件詳情與來源</button>` : original ? `<a href="${esc(original)}" target="_blank" rel="noopener noreferrer">開啟原始來源</a>` : '<span>來源尚未提供</span>';
    }
    async function load(page = 1) {
      const n = ++seq, saved = read(); status.textContent = '正在讀取可讀文件與分類…';
      const params = new URLSearchParams({...saved,zone,page:String(page),page_size:'20'}); params.delete('mode');
      try {
        const data = await api('/api/knowledge/catalog?' + params); if (!alive(n)) return;
        sourceSummary(data); classification(data,saved); documents = data.documents || [];
        if (zone !== 'all' && data.zone?.label) {
          const heading = document.getElementById('page-title'); if (heading) heading.textContent = data.zone.label;
          document.title = data.zone.label;
        }
        status.textContent = `${data.instance_id.toUpperCase()} 資料區 · ${data.total} 筆符合條件的可讀資料`;
        output.innerHTML = `<div class="kb-scroll" tabindex="0" role="region" aria-label="文件列表，可橫向捲動檢視完整欄位"><table><thead><tr><th>文件／資訊</th><th>來源</th><th>類型／日期</th><th>追溯來源</th></tr></thead><tbody>${documents.map((d,i) => `<tr><td><strong>${esc(d.title)}</strong><p class="kb-note">${esc(d.source_note)}</p></td><td>${esc(d.source_label)}<br>${esc(d.publisher)}</td><td>${esc(d.document_role)}<br>${esc(d.document_date || '未提供')}</td><td>${action(d,i)}</td></tr>`).join('') || '<tr><td colspan="4">目前沒有符合條件的可讀資料</td></tr>'}</tbody></table></div><div class="kb-actions"><button type="button" class="secondary-button" data-page="${page-1}" ${page <= 1 ? 'disabled' : ''}>上一頁</button><span>第 ${page} / ${Math.max(1,Math.ceil(data.total/data.page_size))} 頁</span><button type="button" class="secondary-button" data-page="${page+1}" ${page*data.page_size >= data.total ? 'disabled' : ''}>下一頁</button></div>`;
      } catch (error) { if (alive(n)) { clearUnavailable(); status.textContent = error.message; output.textContent = '資料來源暫時無法使用，請重新讀取或稍後再試。'; } }
    }
    async function search() {
      const saved = read(); if (!saved.query.trim()) { status.textContent = '請先輸入關鍵字'; form.query.focus(); return; }
      const n = ++seq; status.textContent = '正在檢索已授權來源…';
      const filters = {}; [...box.querySelectorAll('.kb-dimensions select')].forEach(el => { if (el.value) filters[el.name] = el.value; });
      try {
        const data = await api('/api/knowledge/search',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:saved.query,zone,source_group:saved.source_group,mode:saved.mode,filters,include_history:!!saved.include_history})});
        if (!alive(n)) return; documents = data.results || []; status.textContent = `${documents.length} 筆檢索結果。${data.note || ''}`;
        const method = {fulltext:'關鍵字',vector:'語意',graph:'來源圖譜'};
        output.innerHTML = documents.map((d,i) => `<article class="kb-hit"><h3>${esc(d.title)}</h3><small>${esc(d.source_label)} · ${esc(d.location_label || '')} · ${esc((d.matched_by || []).map(v => method[v] || v).join('＋'))}</small><p>${esc((d.matched_by || []).includes('graph') ? graphText(d.content) : d.content)}</p>${action(d,i)}</article>`).join('') || '<p>沒有符合條件的可讀來源段落</p>';
      } catch (error) { if (alive(n)) { clearUnavailable(); status.textContent = error.message; output.textContent = ''; } }
    }
    form.addEventListener('submit', e => { e.preventDefault(); load(); });
    form.addEventListener('change', e => { if (e.target.name !== 'mode') load(); });
    box.querySelector('.kb-search').addEventListener('click',search);
    box.querySelector('.kb-clear').addEventListener('click',() => { form.reset(); load(); });
    output.addEventListener('click', e => { const page = e.target.closest('[data-page]'), detail = e.target.closest('[data-detail]'); if (page && !page.disabled) load(Number(page.dataset.page)); if (detail) details(documents[Number(detail.dataset.detail)]); });
    await load();
  }
  window.KMKnowledgeBrowser = {mount};
})();
